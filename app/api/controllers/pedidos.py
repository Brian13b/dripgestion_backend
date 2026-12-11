from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.db.session import get_db
from app.models.pedido import EstadoPedido
from app.models.tenant import Tenant
from app.models.user import User, UserRole
from app.schemas.pedido import CargaItem, PedidoCreate, PedidoDatos, PedidoEstadoNuevo, PedidoResponse
from app.services import pedido_service

router = APIRouter()


def _modulo_activo(db: Session, user: User) -> None:
    if not db.query(Tenant.pedidos_activos).filter(Tenant.id == user.tenant_id).scalar():
        raise HTTPException(status_code=403, detail="El módulo de pedidos no está activo")


def _staff(db: Session = Depends(get_db), user: User = Depends(deps.get_current_staff)) -> User:
    _modulo_activo(db, user)
    return user


def _admin(db: Session = Depends(get_db), user: User = Depends(deps.get_current_admin)) -> User:
    _modulo_activo(db, user)
    return user


def _ejecutar(funcion, *args):
    try:
        return funcion(*args)
    except pedido_service.PedidoNoEncontrado as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("", response_model=list[PedidoResponse])
def get_pedidos(estado: Optional[list[EstadoPedido]] = Query(None), cliente_id: Optional[int] = None, para_hoy: bool = False, db: Session = Depends(get_db), user: User = Depends(_staff)):
    if user.role != UserRole.ADMIN:
        estado = [EstadoPedido.CONFIRMADO]  # el repartidor solo ve lo que tiene que entregar
    return pedido_service.listar(db, user.tenant_id, estado, cliente_id, para_hoy)


@router.get("/carga", response_model=list[CargaItem])
def get_carga(fecha: date, recorrido_id: Optional[int] = None, db: Session = Depends(get_db), user: User = Depends(_staff)):
    return _ejecutar(pedido_service.carga_del_camion, db, user.tenant_id, fecha, recorrido_id)


@router.post("", response_model=PedidoResponse)
def create_pedido(datos: PedidoCreate, db: Session = Depends(get_db), admin: User = Depends(_admin)):
    return _ejecutar(pedido_service.crear, db, datos, admin.tenant_id, admin.id)


@router.put("/{pedido_id}", response_model=PedidoResponse)
def update_pedido(pedido_id: int, datos: PedidoDatos, db: Session = Depends(get_db), admin: User = Depends(_admin)):
    return _ejecutar(pedido_service.editar, db, pedido_id, datos, admin.tenant_id)


@router.post("/{pedido_id}/estado", response_model=PedidoResponse)
def change_estado(pedido_id: int, datos: PedidoEstadoNuevo, db: Session = Depends(get_db), admin: User = Depends(_admin)):
    return _ejecutar(pedido_service.cambiar_estado, db, pedido_id, EstadoPedido(datos.estado), admin.tenant_id)
