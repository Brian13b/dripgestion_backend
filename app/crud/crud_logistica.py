from typing import Any, List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import date
from app.core.timezone import rango_dia, rango_mes
from app.models import logistica, cliente
from app.models.user import User, UserRole
from app.models.logistica import Recorrido
from app.services.errores import Conflicto

def get_recorrido(db: Session, recorrido_id: int, tenant_id: int):
    return db.query(logistica.Recorrido).filter(
        logistica.Recorrido.id == recorrido_id,
        logistica.Recorrido.tenant_id == tenant_id
    ).first()

def get_recorridos_by_tenant(db: Session, tenant_id: int):
    return db.query(logistica.Recorrido).filter(logistica.Recorrido.tenant_id == tenant_id).all()

def get_recorridos_smart(db: Session, user: Any):
    if user.role != UserRole.ADMIN:
        from app.services import turno_service  # import tardio: evita ciclo crud <-> services
        con_turno_hoy = turno_service.recorridos_con_turno_hoy(db, user.tenant_id, user.id)
        return db.query(Recorrido).filter(
            Recorrido.tenant_id == user.tenant_id,
            (Recorrido.repartidor_id == user.id) | (Recorrido.id.in_(con_turno_hoy)),
        ).all()
    
    return db.query(Recorrido).filter(Recorrido.tenant_id == user.tenant_id).all()

def validar_repartidor(db: Session, repartidor_id: Optional[int], tenant_id: int):
    """El chofer habitual debe ser un repartidor activo de la empresa (None = sin chofer)."""
    if repartidor_id is None:
        return
    repartidor = db.query(User.id).filter(
        User.id == repartidor_id,
        User.tenant_id == tenant_id,
        User.role == UserRole.REPARTIDOR,
        User.is_active == True
    ).first()
    if not repartidor:
        raise ValueError("Repartidor no encontrado o no válido para este tenant")

def validar_clientes_orden(db: Session, clientes_orden: List[int], tenant_id: int, actuales: Optional[List[int]] = None) -> List[int]:
    """Devuelve la lista si todos los IDs son clientes de la empresa.

    Los IDs inválidos que YA estaban guardados (clientes borrados o datos viejos) se
    descartan en lugar de rechazar: el front reenvía la lista completa al editar.
    """
    if not clientes_orden:
        return []
    propios = {
        i for (i,) in db.query(cliente.Cliente.id).filter(
            cliente.Cliente.tenant_id == tenant_id, cliente.Cliente.id.in_(clientes_orden)
        )
    }
    nuevos_invalidos = set(clientes_orden) - propios - set(actuales or [])
    if nuevos_invalidos:
        raise ValueError("Hay clientes que no existen o no son de esta empresa")
    return [i for i in clientes_orden if i in propios]

def quitar_cliente_de_recorridos(db: Session, cliente_id: int, tenant_id: int):
    """Sin commit: forma parte de la baja del cliente."""
    for recorrido in get_recorridos_by_tenant(db, tenant_id):
        if cliente_id in (recorrido.clientes_orden or []):
            recorrido.clientes_orden = [i for i in recorrido.clientes_orden if i != cliente_id]

def create_recorrido(db: Session, recorrido_in_dict: dict, tenant_id: int):
    validar_repartidor(db, recorrido_in_dict.get("repartidor_id"), tenant_id)
    recorrido_in_dict["clientes_orden"] = validar_clientes_orden(db, recorrido_in_dict.get("clientes_orden"), tenant_id)
    nuevo = logistica.Recorrido(**recorrido_in_dict, tenant_id=tenant_id)
    db.add(nuevo)
    db.commit()
    db.refresh(nuevo)
    return nuevo

def update_recorrido_repartidor(db: Session, recorrido: Recorrido, repartidor_id: Optional[int], tenant_id: int):
    validar_repartidor(db, repartidor_id, tenant_id)
    recorrido.repartidor_id = repartidor_id
    db.commit()
    db.refresh(recorrido)
    return recorrido


def delete_recorrido(db: Session, recorrido: logistica.Recorrido):
    # Los movimientos son historial de caja: la ruta que los tiene no se borra (BUG-16).
    tiene_movimientos = db.query(logistica.Movimiento.id).filter(
        logistica.Movimiento.recorrido_id == recorrido.id
    ).first()
    if tiene_movimientos:
        raise Conflicto("No se puede eliminar: la ruta tiene entregas registradas y el historial se conserva")
    db.delete(recorrido)
    db.commit()

def create_movimiento(db: Session, mov_data: dict):
    nuevo_mov = logistica.Movimiento(**mov_data)
    db.add(nuevo_mov)
    db.flush()
    return nuevo_mov

def get_movimientos_dia(db: Session, fecha: date, tenant_id: int, chofer_id: Optional[int] = None, recorrido_id: Optional[int] = None):
    # "Día" = día LOCAL del negocio, no el día UTC del servidor (ver app/core/timezone.py)
    inicio, fin = rango_dia(fecha)
    query = db.query(logistica.Movimiento, cliente.Cliente.nombre_negocio)\
        .join(cliente.Cliente)\
        .filter(
            logistica.Movimiento.tenant_id == tenant_id,
            logistica.Movimiento.fecha >= inicio,
            logistica.Movimiento.fecha < fin,
        )
    
    if chofer_id:
        query = query.filter(logistica.Movimiento.repartidor_id == chofer_id)

    if recorrido_id:
        query = query.filter(logistica.Movimiento.recorrido_id == recorrido_id)

    
    return query.order_by(logistica.Movimiento.fecha.desc()).all()

def get_movimientos_mes(db: Session, mes: int, anio: int, tenant_id: int):
    inicio, fin = rango_mes(anio, mes)
    return db.query(logistica.Movimiento).filter(
        logistica.Movimiento.tenant_id == tenant_id,
        logistica.Movimiento.fecha >= inicio,
        logistica.Movimiento.fecha < fin,
    ).all()

def get_movimientos_by_repartidor(db: Session, repartidor_id: int, tenant_id: int, fecha: Optional[date] = None):
    query = db.query(logistica.Movimiento, cliente.Cliente.nombre_negocio) \
        .join(cliente.Cliente, logistica.Movimiento.cliente_id == cliente.Cliente.id) \
        .filter(
            logistica.Movimiento.tenant_id == tenant_id,
            logistica.Movimiento.repartidor_id == repartidor_id
        )
    if fecha:
        inicio, fin = rango_dia(fecha)
        query = query.filter(logistica.Movimiento.fecha >= inicio, logistica.Movimiento.fecha < fin)
    return query.order_by(logistica.Movimiento.fecha.desc()).all()
