"""Pedidos: alta, estados, cierre al entregar y carga del camión."""
from datetime import date
from typing import Optional

from sqlalchemy.orm import Session

from app.core.timezone import hoy_local
from app.models.cliente import Cliente
from app.services.imagenes import miniatura
from app.models.logistica import Recorrido
from app.models.pedido import EstadoPedido, Pedido
from app.models.producto import Producto
from app.models.tenant import Tenant
from app.schemas.pedido import PedidoCreate, PedidoDatos

ABIERTOS = (EstadoPedido.PENDIENTE, EstadoPedido.CONFIRMADO)

# Estado actual → a cuáles puede pasar a mano.
TRANSICIONES = {
    EstadoPedido.PENDIENTE: {EstadoPedido.CONFIRMADO, EstadoPedido.RECHAZADO, EstadoPedido.CANCELADO},
    EstadoPedido.CONFIRMADO: {EstadoPedido.CANCELADO},
}


class PedidoNoEncontrado(ValueError):
    pass


class PedidosInactivos(ValueError):
    """La empresa no tiene el módulo de pedidos activado."""


# Tope de pedidos abiertos por cliente desde el portal: evita llenar el sistema por error o a propósito.
MAX_ABIERTOS_PORTAL = 10


def _productos(db: Session, tenant_id: int) -> dict:
    return {p.id: p for p in db.query(Producto).filter(Producto.tenant_id == tenant_id)}


def _items(db: Session, tenant_id: int, datos: PedidoDatos) -> list[dict]:
    productos = _productos(db, tenant_id)
    cantidades: dict[int, int] = {}
    for item in datos.items:
        producto = productos.get(item.producto_id)
        if not producto or not producto.activo:
            raise ValueError("Hay un producto que no existe o está dado de baja")
        cantidades[item.producto_id] = cantidades.get(item.producto_id, 0) + item.cantidad
    return [{"producto_id": pid, "cantidad": cant} for pid, cant in cantidades.items()]


def _salida(db: Session, tenant_id: int, filas: list[tuple[Pedido, str]]) -> list[dict]:
    productos = _productos(db, tenant_id)
    hoy = hoy_local()
    salida = []
    for pedido, cliente_nombre in filas:
        items = []
        for item in pedido.items:
            producto = productos.get(item["producto_id"])
            items.append({
                "producto_id": item["producto_id"],
                "nombre": producto.nombre if producto else "Producto",
                "cantidad": item["cantidad"],
                "precio": producto.precio_actual if producto else 0,
                "activo": bool(producto and producto.activo),
                "imagen_miniatura": miniatura(producto.imagen_url) if producto else None,
            })
        salida.append({
            "id": pedido.id,
            "cliente_id": pedido.cliente_id,
            "cliente_nombre": cliente_nombre,
            "fecha_entrega": pedido.fecha_entrega,
            "estado": pedido.estado,
            "items": items,
            "total_estimado": round(sum(i["precio"] * i["cantidad"] for i in items), 2),
            "nota": pedido.nota,
            "atrasado": pedido.estado in ABIERTOS and pedido.fecha_entrega < hoy,
        })
    return salida


def _consulta(db: Session, tenant_id: int):
    return (
        db.query(Pedido, Cliente.nombre_negocio)
        .join(Cliente, Cliente.id == Pedido.cliente_id)
        .filter(Pedido.tenant_id == tenant_id)
    )


def _uno(db: Session, tenant_id: int, pedido: Pedido) -> dict:
    return _salida(db, tenant_id, _consulta(db, tenant_id).filter(Pedido.id == pedido.id).all())[0]


def _pedido(db: Session, pedido_id: int, tenant_id: int) -> Pedido:
    pedido = (
        db.query(Pedido)
        .filter(Pedido.id == pedido_id, Pedido.tenant_id == tenant_id)
        .populate_existing()
        .with_for_update()
        .first()
    )
    if not pedido:
        raise PedidoNoEncontrado("Pedido no encontrado")
    return pedido


def listar(db: Session, tenant_id: int, estados: Optional[list[EstadoPedido]] = None,
           cliente_id: Optional[int] = None, para_hoy: bool = False) -> list[dict]:
    consulta = _consulta(db, tenant_id)
    if estados:
        consulta = consulta.filter(Pedido.estado.in_(estados))
    if cliente_id is not None:
        consulta = consulta.filter(Pedido.cliente_id == cliente_id)
    if para_hoy:
        consulta = consulta.filter(Pedido.fecha_entrega <= hoy_local())
    # Los abiertos, del más urgente al más lejano; el historial, del más nuevo al más viejo.
    historial = bool(estados) and not set(estados) & set(ABIERTOS)
    orden = (Pedido.fecha_entrega.desc(), Pedido.id.desc()) if historial else (Pedido.fecha_entrega, Pedido.id)
    consulta = consulta.order_by(*orden)
    if historial:
        consulta = consulta.limit(200)
    return _salida(db, tenant_id, consulta.all())


def crear(db: Session, datos: PedidoCreate, tenant_id: int, usuario_id: int) -> dict:
    cliente = db.query(Cliente.id).filter(Cliente.id == datos.cliente_id, Cliente.tenant_id == tenant_id).first()
    if not cliente:
        raise PedidoNoEncontrado("Cliente no encontrado")
    pedido = Pedido(
        tenant_id=tenant_id,
        cliente_id=datos.cliente_id,
        fecha_entrega=datos.fecha_entrega,
        estado=EstadoPedido.CONFIRMADO if datos.confirmar else EstadoPedido.PENDIENTE,
        items=_items(db, tenant_id, datos),
        nota=datos.nota,
        creado_por=usuario_id,
    )
    db.add(pedido)
    db.commit()
    return _uno(db, tenant_id, pedido)


def editar(db: Session, pedido_id: int, datos: PedidoDatos, tenant_id: int) -> dict:
    pedido = _pedido(db, pedido_id, tenant_id)
    if pedido.estado not in ABIERTOS:
        raise ValueError("Ese pedido ya no se puede editar")
    pedido.items = _items(db, tenant_id, datos)
    pedido.fecha_entrega = datos.fecha_entrega
    pedido.nota = datos.nota
    db.commit()
    return _uno(db, tenant_id, pedido)


def cambiar_estado(db: Session, pedido_id: int, estado: EstadoPedido, tenant_id: int) -> dict:
    pedido = _pedido(db, pedido_id, tenant_id)
    if estado not in TRANSICIONES.get(pedido.estado, set()):
        raise ValueError(f"Un pedido {pedido.estado.value} no puede pasar a {estado.value}")
    pedido.estado = estado
    db.commit()
    return _uno(db, tenant_id, pedido)


def pedidos_a_entregar(db: Session, ids: list[int], tenant_id: int, cliente_id: int) -> list[Pedido]:
    """Pedidos que cierra una entrega. Los que ya no están confirmados se ignoran: la
    entrega ocurrió igual y tiene que quedar registrada."""
    pedidos = []
    for pedido_id in dict.fromkeys(ids):
        pedido = _pedido(db, pedido_id, tenant_id)
        if pedido.cliente_id != cliente_id:
            raise PedidoNoEncontrado("El pedido no es de este cliente")
        if pedido.estado == EstadoPedido.CONFIRMADO:
            pedidos.append(pedido)
    return pedidos


def carga_del_camion(db: Session, tenant_id: int, fecha: date, recorrido_id: Optional[int] = None) -> list[dict]:
    """Suma por producto de los confirmados para ese día (incluye los atrasados)."""
    consulta = db.query(Pedido.items).filter(
        Pedido.tenant_id == tenant_id,
        Pedido.estado == EstadoPedido.CONFIRMADO,
        Pedido.fecha_entrega <= fecha,
    )
    if recorrido_id is not None:
        recorrido = db.query(Recorrido).filter(Recorrido.id == recorrido_id, Recorrido.tenant_id == tenant_id).first()
        if not recorrido:
            raise PedidoNoEncontrado("Recorrido no encontrado")
        consulta = consulta.filter(Pedido.cliente_id.in_([int(c) for c in recorrido.clientes_orden or []]))

    totales: dict[int, int] = {}
    for (items,) in consulta:
        for item in items:
            totales[item["producto_id"]] = totales.get(item["producto_id"], 0) + item["cantidad"]
    productos = _productos(db, tenant_id)
    carga = [
        {
            "producto_id": pid,
            "nombre": productos[pid].nombre if pid in productos else "Producto",
            "cantidad": cant,
            "imagen_miniatura": miniatura(productos[pid].imagen_url) if pid in productos else None,
        }
        for pid, cant in totales.items()
    ]
    return sorted(carga, key=lambda i: i["nombre"])


# ─── Portal del cliente ───────────────────────────────────────────────────────
def _cliente_del_usuario(db: Session, user_id: int, tenant_id: int) -> Cliente:
    if not db.query(Tenant.pedidos_activos).filter(Tenant.id == tenant_id).scalar():
        raise PedidosInactivos("Esta distribuidora todavía no recibe pedidos desde la app")
    cliente = db.query(Cliente).filter(Cliente.user_id == user_id, Cliente.tenant_id == tenant_id).first()
    if not cliente:
        raise PedidoNoEncontrado("Perfil de cliente no encontrado")
    return cliente


def catalogo_portal(db: Session, user_id: int, tenant_id: int) -> list[dict]:
    _cliente_del_usuario(db, user_id, tenant_id)
    productos = (
        db.query(Producto).filter(Producto.tenant_id == tenant_id, Producto.activo.is_(True))
        .order_by(Producto.nombre).all()
    )
    return [
        {
            "id": p.id, "nombre": p.nombre, "precio": p.precio_actual,
            "es_retornable": bool(p.es_retornable), "imagen_miniatura": miniatura(p.imagen_url),
        }
        for p in productos
    ]


def pedidos_del_cliente(db: Session, user_id: int, tenant_id: int) -> list[dict]:
    cliente = _cliente_del_usuario(db, user_id, tenant_id)
    abiertos = listar(db, tenant_id, list(ABIERTOS), cliente.id)
    recientes = listar(
        db, tenant_id, [EstadoPedido.ENTREGADO, EstadoPedido.RECHAZADO, EstadoPedido.CANCELADO], cliente.id
    )[:10]
    return abiertos + recientes


def crear_desde_portal(db: Session, datos: PedidoDatos, user_id: int, tenant_id: int) -> dict:
    cliente = _cliente_del_usuario(db, user_id, tenant_id)
    if datos.fecha_entrega < hoy_local():
        raise ValueError("La fecha de entrega no puede ser anterior a hoy")
    # El cliente fija la fila para que dos pedidos simultáneos no superen el tope.
    db.query(Cliente.id).filter(Cliente.id == cliente.id).with_for_update().first()
    abiertos = (
        db.query(Pedido.id)
        .filter(Pedido.cliente_id == cliente.id, Pedido.tenant_id == tenant_id, Pedido.estado.in_(ABIERTOS))
        .count()
    )
    if abiertos >= MAX_ABIERTOS_PORTAL:
        raise ValueError("Tenés demasiados pedidos abiertos. Esperá a que se entreguen o cancelá alguno")
    pedido = Pedido(
        tenant_id=tenant_id, cliente_id=cliente.id, fecha_entrega=datos.fecha_entrega,
        estado=EstadoPedido.PENDIENTE, items=_items(db, tenant_id, datos), nota=datos.nota, creado_por=user_id,
    )
    db.add(pedido)
    db.commit()
    return _uno(db, tenant_id, pedido)


def cancelar_desde_portal(db: Session, pedido_id: int, user_id: int, tenant_id: int) -> dict:
    cliente = _cliente_del_usuario(db, user_id, tenant_id)
    pedido = _pedido(db, pedido_id, tenant_id)
    if pedido.cliente_id != cliente.id:
        raise PedidoNoEncontrado("Pedido no encontrado")  # no se revela que existe
    if pedido.estado != EstadoPedido.PENDIENTE:
        raise ValueError("Solo podés cancelar un pedido que todavía no fue confirmado. Contactá a la distribuidora")
    pedido.estado = EstadoPedido.CANCELADO
    db.commit()
    return _uno(db, tenant_id, pedido)
