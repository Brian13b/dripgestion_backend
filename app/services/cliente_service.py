from app.core import intentos_login, security, validadores
from app.crud import crud_cliente, crud_logistica
from app.models.cliente import Cliente
from app.models.equipo import Cargo, Equipo
from app.models.equipo import Cargo, Equipo
from app.models.logistica import Movimiento
from app.models.pedido import Pedido
from app.models.producto import TipoEnvase
from app.models.user import User, UserRole
from app.schemas.cliente import ClienteCreate
from app.services.historial_cliente_service import anotar_ultima_visita
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

class ClienteConHistorialError(ValueError):
  """El cliente tiene movimientos: borrarlo rompería el historial contable."""


def _enriquecer_envases_cliente(
    cliente: Cliente, mapa_envases: dict[str, TipoEnvase]
):
  detalle = []
  if isinstance(cliente.stock_envases, dict):
    for env_id_str, cant in cliente.stock_envases.items():
      cantidad = int(cant or 0)
      if cantidad == 0:  # negativo = envases a favor del cliente
        continue
      tipo = mapa_envases.get(str(env_id_str))
      if tipo:
        detalle.append({
            "tipo_envase_id": tipo.id,
            "nombre": tipo.nombre,
            "codigo": tipo.codigo,
            "cantidad": cantidad,
            "valor_reposicion": tipo.valor_reposicion,
            "subtotal_reposicion": round(max(cantidad, 0) * tipo.valor_reposicion, 2),
        })
  cliente.envases_detalle = detalle
  return cliente

def crear_cliente_con_acceso(
    db: Session, cliente_in: ClienteCreate, tenant_id: int
):
  if not cliente_in.telefono:
    raise ValueError("El teléfono es obligatorio para el acceso")

  usuario_existente = (
      db.query(User)
      .filter(
          User.username == cliente_in.telefono,
          User.tenant_id == tenant_id,
      )
      .first()
  )
  if usuario_existente:
    raise ValueError("Este teléfono ya tiene acceso al portal en esta empresa")

  nuevo_usuario = User(
      tenant_id=tenant_id,
      username=cliente_in.telefono,
      hashed_password=security.get_password_hash(cliente_in.pin_acceso),
      role=UserRole.CLIENTE,
      full_name=cliente_in.nombre_negocio,
      is_active=True,
  )
  db.add(nuevo_usuario)
  try:
    db.flush()
  except IntegrityError:
    # Doble envío: otra solicitud creó el mismo teléfono después del control de arriba.
    db.rollback()
    raise ValueError("Este teléfono ya tiene acceso al portal en esta empresa")

  cliente_db = crud_cliente.create_cliente(
      db=db,
      cliente_in=cliente_in,
      user_id=nuevo_usuario.id,
      tenant_id=tenant_id,
  )
  cliente_db.envases_detalle = []
  return cliente_db

def obtener_clientes_paginados(
    db: Session, tenant_id: int, skip: int = 0, limit: int = 100, estado: str = "activos"
):
  query = db.query(Cliente).filter(Cliente.tenant_id == tenant_id)
  if estado == "activos":
    query = query.filter(Cliente.activo.is_(True))
  elif estado == "inactivos":
    query = query.filter(Cliente.activo.is_(False))
  total = query.count()
  items = query.offset(skip).limit(limit).all()

  tipos_envase = (
      db.query(TipoEnvase).filter(TipoEnvase.tenant_id == tenant_id).all()
  )
  mapa_envases = {str(e.id): e for e in tipos_envase}

  for item in items:
    _enriquecer_envases_cliente(item, mapa_envases)
  anotar_ultima_visita(db, tenant_id, items)

  return {"total": total, "items": items}

def obtener_cliente_por_id(db: Session, cliente_id: int, tenant_id: int):
  cliente = (
      db.query(Cliente)
      .filter(Cliente.id == cliente_id, Cliente.tenant_id == tenant_id)
      .first()
  )
  if not cliente:
    raise ValueError("Cliente no encontrado")

  tipos_envase = (
      db.query(TipoEnvase).filter(TipoEnvase.tenant_id == tenant_id).all()
  )
  mapa_envases = {str(e.id): e for e in tipos_envase}
  anotar_ultima_visita(db, tenant_id, [cliente])
  return _enriquecer_envases_cliente(cliente, mapa_envases)


def actualizar_cliente(
    db: Session, cliente_id: int, update_data: dict, tenant_id: int
):
  cliente = (
      db.query(Cliente)
      .filter(Cliente.id == cliente_id, Cliente.tenant_id == tenant_id)
      .first()
  )
  if not cliente:
    raise ValueError("Cliente no encontrado")

  usuario = (
      db.query(User).filter(User.id == cliente.user_id).first()
      if cliente.user_id
      else None
  )

  nuevo_pin = update_data.pop("pin_acceso", None)
  if update_data.get("cuit") and update_data["cuit"] != cliente.cuit:
    update_data["cuit"] = validadores.normalizar_cuit(update_data["cuit"])

  if "telefono" in update_data and update_data["telefono"] and usuario:
    nuevo_tel = update_data["telefono"].strip()
    duplicado = (
        db.query(User)
        .filter(
            User.username == nuevo_tel,
            User.tenant_id == tenant_id,
            User.id != usuario.id,
        )
        .first()
    )
    if duplicado:
      raise ValueError("Ya existe otro cliente con ese teléfono")
    usuario.username = nuevo_tel

  if nuevo_pin and usuario:
    usuario.hashed_password = security.get_password_hash(nuevo_pin)
    usuario.token_version += 1

  if "nombre_negocio" in update_data and update_data["nombre_negocio"] and usuario:
    usuario.full_name = update_data["nombre_negocio"]

  for field, value in update_data.items():
    setattr(cliente, field, value)

  db.commit()
  db.refresh(cliente)
  if nuevo_pin and usuario:
    intentos_login.liberar(intentos_login.de_usuario(usuario.id))

  tipos_envase = (
      db.query(TipoEnvase).filter(TipoEnvase.tenant_id == tenant_id).all()
  )
  mapa_envases = {str(e.id): e for e in tipos_envase}
  anotar_ultima_visita(db, tenant_id, [cliente])
  return _enriquecer_envases_cliente(cliente, mapa_envases)


def eliminar_cliente(db: Session, cliente_id: int, tenant_id: int):
  cliente = (
      db.query(Cliente)
      .filter(Cliente.id == cliente_id, Cliente.tenant_id == tenant_id)
      .first()
  )
  if not cliente:
    raise ValueError("Cliente no encontrado")

  tiene_historial = (
      db.query(Movimiento.id)
      .filter(Movimiento.cliente_id == cliente.id, Movimiento.tenant_id == tenant_id)
      .first()
      is not None
  )
  if tiene_historial:
    raise ClienteConHistorialError(
        "No se puede eliminar: el cliente tiene movimientos registrados y su "
        "historial se conserva para la auditoría de caja."
    )

  usuario = (
      db.query(User).filter(User.id == cliente.user_id).first()
      if cliente.user_id
      else None
  )

  tiene_equipos = (
      db.query(Equipo.id).filter(Equipo.cliente_id == cliente.id).first() is not None
      or db.query(Cargo.id).filter(Cargo.cliente_id == cliente.id).first() is not None
  )
  if tiene_equipos:
    raise ClienteConHistorialError(
        "No se puede eliminar: el cliente tiene equipos asignados o cuotas de alquiler."
    )

  if db.query(Pedido.id).filter(Pedido.cliente_id == cliente.id).first() is not None:
    raise ClienteConHistorialError("No se puede eliminar: el cliente tiene pedidos cargados.")

  crud_logistica.quitar_cliente_de_recorridos(db, cliente.id, tenant_id)
  db.delete(cliente)
  if usuario:
    db.delete(usuario)

  db.commit()


def _cliente_y_usuario(db: Session, cliente_id: int, tenant_id: int):
  cliente = (
      db.query(Cliente)
      .filter(Cliente.id == cliente_id, Cliente.tenant_id == tenant_id)
      .first()
  )
  if not cliente:
    raise ValueError("Cliente no encontrado")
  usuario = db.query(User).filter(User.id == cliente.user_id).first() if cliente.user_id else None
  return cliente, usuario


def dar_de_baja_cliente(db: Session, cliente_id: int, tenant_id: int):
  """Baja lógica: el cliente se oculta, sale de los recorridos y pierde el acceso al portal.

  El historial (movimientos, pedidos, cargos) queda intacto, así la caja sigue cerrando.
  """
  cliente, usuario = _cliente_y_usuario(db, cliente_id, tenant_id)
  cliente.activo = False
  if usuario:
    usuario.is_active = False
  crud_logistica.quitar_cliente_de_recorridos(db, cliente.id, tenant_id)
  db.commit()
  return obtener_cliente_por_id(db, cliente_id, tenant_id)


def reactivar_cliente(db: Session, cliente_id: int, tenant_id: int):
  cliente, usuario = _cliente_y_usuario(db, cliente_id, tenant_id)
  cliente.activo = True
  if usuario:
    usuario.is_active = True
  db.commit()
  return obtener_cliente_por_id(db, cliente_id, tenant_id)
