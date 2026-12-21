"""Control de stock en dos ubicaciones: el deposito y el camion de cada repartidor.

- Solo los productos con `controla_stock` participan; el resto se entrega como siempre.
- Entrar mercaderia (compra) suma al deposito; cargar el camion la pasa del deposito al camion del
  repartidor; al volver, lo que sobro se descarga al deposito.
- Cada entrega descuenta del camion del conductor del dia (o del repartidor que la registra); si la
  registra el admin sin turno, del deposito. La entrega NUNCA se bloquea por falta de stock: el saldo
  puede quedar negativo y eso se muestra como alerta para recontar.
- Todo cambio queda en `stock_movimientos` (quien, cuando, por que).
"""
import uuid
from typing import List, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.timezone import hoy_local
from app.models.logistica import RolTurno, Turno, TurnoRepartidor
from app.models.producto import Producto
from app.models.stock import CAMION, DEPOSITO, SIN_CAMION, StockMovimiento, StockSaldo
from app.models.user import User, UserRole
from app.services.errores import NoEncontrado


# ─── Saldos ───────────────────────────────────────────────────────────────────
def _saldo(db: Session, tenant_id: int, producto_id: int, ubicacion: str, camion_de: int) -> StockSaldo:
  """El saldo de una ubicacion, bloqueado para que dos operaciones simultaneas no se pisen."""
  def buscar():
    return (
        db.query(StockSaldo)
        .filter(
            StockSaldo.tenant_id == tenant_id, StockSaldo.producto_id == producto_id,
            StockSaldo.ubicacion == ubicacion, StockSaldo.camion_de == camion_de,
        )
        .with_for_update()
        .first()
    )

  saldo = buscar()
  if saldo:
    return saldo
  try:
    with db.begin_nested():
      db.add(StockSaldo(tenant_id=tenant_id, producto_id=producto_id, ubicacion=ubicacion, camion_de=camion_de, cantidad=0))
  except IntegrityError:
    pass  # otra operacion lo creo justo antes: se lo busca de nuevo
  return buscar()


def _mover(
    db: Session, tenant_id: int, producto_id: int, ubicacion: str, camion_de: int, delta: int,
    tipo: str, usuario_id: Optional[int], nota: Optional[str] = None,
    movimiento_id: Optional[int] = None, referencia: Optional[str] = None,
) -> StockSaldo:
  saldo = _saldo(db, tenant_id, producto_id, ubicacion, camion_de)
  saldo.cantidad += delta
  db.add(StockMovimiento(
      tenant_id=tenant_id, producto_id=producto_id, ubicacion=ubicacion, camion_de=camion_de,
      cantidad=delta, saldo_resultante=saldo.cantidad, tipo=tipo, nota=nota,
      usuario_id=usuario_id, movimiento_id=movimiento_id, referencia=referencia,
  ))
  return saldo


def _producto_controlado(db: Session, tenant_id: int, producto_id: int) -> Producto:
  producto = db.query(Producto).filter(Producto.id == producto_id, Producto.tenant_id == tenant_id).first()
  if not producto:
    raise NoEncontrado("Producto no encontrado")
  if not producto.controla_stock:
    raise ValueError(f"{producto.nombre} no tiene activado el control de stock")
  return producto


def _repartidor(db: Session, tenant_id: int, repartidor_id: Optional[int]) -> User:
  usuario = None
  if repartidor_id:
    usuario = db.query(User).filter(
        User.id == repartidor_id, User.tenant_id == tenant_id, User.role == UserRole.REPARTIDOR,
    ).first()
  if not usuario:
    raise NoEncontrado("Repartidor no encontrado")
  return usuario


def _cantidad(db: Session, tenant_id: int, producto_id: int, ubicacion: str, camion_de: int) -> int:
  saldo = (
      db.query(StockSaldo.cantidad)
      .filter(
          StockSaldo.tenant_id == tenant_id, StockSaldo.producto_id == producto_id,
          StockSaldo.ubicacion == ubicacion, StockSaldo.camion_de == camion_de,
      )
      .scalar()
  )
  return saldo or 0


# ─── Operaciones del admin ────────────────────────────────────────────────────
def ingresar(db: Session, tenant_id: int, usuario: User, producto_id: int, cantidad: int, nota: Optional[str]) -> None:
  _producto_controlado(db, tenant_id, producto_id)
  _mover(db, tenant_id, producto_id, DEPOSITO, SIN_CAMION, cantidad, "ingreso", usuario.id, nota)
  db.commit()


def traspasar(
    db: Session, tenant_id: int, usuario: User, producto_id: int, repartidor_id: int,
    cantidad: int, sentido: str, nota: Optional[str],
) -> None:
  producto = _producto_controlado(db, tenant_id, producto_id)
  repartidor = _repartidor(db, tenant_id, repartidor_id)
  origen = (DEPOSITO, SIN_CAMION) if sentido == "carga" else (CAMION, repartidor.id)
  destino = (CAMION, repartidor.id) if sentido == "carga" else (DEPOSITO, SIN_CAMION)

  # Carga y descarga simultaneas bloquean los mismos dos saldos: siempre en el mismo orden
  # (no en el sentido del traspaso), o se esperan mutuamente (deadlock).
  for ubicacion in sorted([origen, destino]):
    _saldo(db, tenant_id, producto_id, *ubicacion)

  # Aca SI se controla el faltante: un traspaso es una decision del admin, no una entrega en la calle.
  hay = _saldo(db, tenant_id, producto_id, *origen).cantidad
  if cantidad > hay:
    donde = "el depósito" if sentido == "carga" else f"el camión de {repartidor.full_name or repartidor.username}"
    raise ValueError(f"No hay suficiente {producto.nombre} en {donde}: hay {hay}")

  ref = str(uuid.uuid4())
  tipo = "carga_camion" if sentido == "carga" else "descarga_camion"
  _mover(db, tenant_id, producto_id, *origen, -cantidad, tipo, usuario.id, nota, referencia=ref)
  _mover(db, tenant_id, producto_id, *destino, cantidad, tipo, usuario.id, nota, referencia=ref)
  db.commit()


def ajustar(
    db: Session, tenant_id: int, usuario: User, producto_id: int, ubicacion: str,
    repartidor_id: Optional[int], cantidad_real: int, motivo: str,
) -> None:
  _producto_controlado(db, tenant_id, producto_id)
  if ubicacion == CAMION:
    camion_de = _repartidor(db, tenant_id, repartidor_id).id
  else:
    camion_de = SIN_CAMION
  actual = _saldo(db, tenant_id, producto_id, ubicacion, camion_de).cantidad
  if cantidad_real == actual:
    raise ValueError("La cantidad es la misma que ya figura: no hay nada que ajustar")
  _mover(db, tenant_id, producto_id, ubicacion, camion_de, cantidad_real - actual, "ajuste", usuario.id, motivo)
  db.commit()


# ─── Descuento automatico al entregar ─────────────────────────────────────────
def _duenio_del_stock(db: Session, tenant_id: int, usuario: User, recorrido_id: Optional[int]) -> tuple:
  """De donde sale la mercaderia: camion del conductor del turno de hoy, camion de quien entrega, o deposito."""
  if recorrido_id:
    conductor = (
        db.query(TurnoRepartidor.user_id)
        .join(Turno, Turno.id == TurnoRepartidor.turno_id)
        .filter(
            Turno.tenant_id == tenant_id, Turno.recorrido_id == recorrido_id, Turno.fecha == hoy_local(),
            TurnoRepartidor.rol == RolTurno.CONDUCTOR,
        )
        .scalar()
    )
    if conductor:
      return CAMION, conductor
  if usuario.role == UserRole.REPARTIDOR:
    return CAMION, usuario.id
  return DEPOSITO, SIN_CAMION


def descontar_entrega(db: Session, tenant_id: int, movimiento, usuario: User, recorrido_id: Optional[int]) -> None:
  """Resta lo entregado de los productos con stock controlado. Sin commit: va en la misma transaccion que la entrega."""
  entregado = {}
  for clave, valor in (movimiento.detalles or {}).items():
    if not str(clave).isdigit():
      continue  # claves internas como _devoluciones_envases
    cantidad = int(valor.get("entregado", 0)) if isinstance(valor, dict) else int(valor or 0)
    if cantidad > 0:
      entregado[int(clave)] = cantidad
  if not entregado:
    return
  controlados = {
      p.id: p for p in db.query(Producto).filter(
          Producto.tenant_id == tenant_id, Producto.id.in_(entregado), Producto.controla_stock.is_(True)
      )
  }
  if not controlados:
    return
  ubicacion, camion_de = _duenio_del_stock(db, tenant_id, usuario, recorrido_id)
  for producto_id in sorted(controlados):
    _mover(
        db, tenant_id, producto_id, ubicacion, camion_de, -entregado[producto_id], "entrega",
        usuario.id, movimiento_id=movimiento.id,
    )


# ─── Consultas ────────────────────────────────────────────────────────────────
def resumen(db: Session, tenant_id: int) -> List[dict]:
  from app.services.imagenes import miniatura

  productos = (
      db.query(Producto).filter(Producto.tenant_id == tenant_id, Producto.controla_stock.is_(True))
      .order_by(Producto.nombre).all()
  )
  saldos = db.query(StockSaldo).filter(StockSaldo.tenant_id == tenant_id).all()
  nombres = {
      u.id: (u.full_name or u.username)
      for u in db.query(User).filter(User.tenant_id == tenant_id, User.role == UserRole.REPARTIDOR)
  }
  salida = []
  for p in productos:
    propios = [s for s in saldos if s.producto_id == p.id]
    deposito = sum(s.cantidad for s in propios if s.ubicacion == DEPOSITO)
    camiones = [
        {"user_id": s.camion_de, "nombre": nombres.get(s.camion_de, "Repartidor"), "cantidad": s.cantidad}
        for s in propios if s.ubicacion == CAMION and (s.cantidad != 0 or s.camion_de in nombres)
    ]
    camiones.sort(key=lambda c: c["nombre"])
    alerta = None
    if deposito < 0 or any(c["cantidad"] < 0 for c in camiones):
      alerta = "negativo"
    elif p.stock_minimo > 0 and deposito < p.stock_minimo:
      alerta = "bajo"
    salida.append({
        "producto_id": p.id, "nombre": p.nombre, "activo": bool(p.activo),
        "imagen_miniatura": miniatura(p.imagen_url), "stock_minimo": p.stock_minimo,
        "deposito": deposito, "camiones": camiones,
        "total": deposito + sum(c["cantidad"] for c in camiones), "alerta": alerta,
    })
  return salida


def mi_camion(db: Session, tenant_id: int, usuario: User) -> List[dict]:
  """El stock del camion con el que trabaja el usuario hoy: el suyo y, si es ayudante de un turno, el del conductor."""
  duenios = {usuario.id}
  conductores = (
      db.query(TurnoRepartidor.user_id)
      .join(Turno, Turno.id == TurnoRepartidor.turno_id)
      .filter(
          Turno.tenant_id == tenant_id, Turno.fecha == hoy_local(), TurnoRepartidor.rol == RolTurno.CONDUCTOR,
          Turno.repartidores.any(TurnoRepartidor.user_id == usuario.id),
      )
      .all()
  )
  duenios.update(c for (c,) in conductores)
  filas = (
      db.query(StockSaldo.producto_id, StockSaldo.cantidad)
      .join(Producto, Producto.id == StockSaldo.producto_id)
      .filter(
          StockSaldo.tenant_id == tenant_id, StockSaldo.ubicacion == CAMION,
          StockSaldo.camion_de.in_(duenios), Producto.controla_stock.is_(True),
      )
      .all()
  )
  totales: dict = {}
  for pid, cant in filas:
    totales[pid] = totales.get(pid, 0) + cant
  return [{"producto_id": pid, "cantidad": cant} for pid, cant in totales.items()]


def movimientos(db: Session, tenant_id: int, producto_id: Optional[int], skip: int, limit: int) -> List[dict]:
  q = (
      db.query(StockMovimiento, Producto.nombre)
      .join(Producto, Producto.id == StockMovimiento.producto_id)
      .filter(StockMovimiento.tenant_id == tenant_id)
  )
  if producto_id:
    q = q.filter(StockMovimiento.producto_id == producto_id)
  filas = q.order_by(StockMovimiento.fecha.desc(), StockMovimiento.id.desc()).offset(skip).limit(limit).all()
  usuarios = {
      u.id: (u.full_name or u.username)
      for u in db.query(User).filter(User.tenant_id == tenant_id)
  }
  return [
      {
          "id": m.id, "fecha": m.fecha, "producto_id": m.producto_id, "producto": nombre,
          "ubicacion": m.ubicacion,
          "camion_de": usuarios.get(m.camion_de) if m.ubicacion == CAMION else None,
          "cantidad": m.cantidad, "saldo_resultante": m.saldo_resultante, "tipo": m.tipo,
          "nota": m.nota, "usuario": usuarios.get(m.usuario_id),
      }
      for m, nombre in filas
  ]
