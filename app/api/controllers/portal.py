from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.api import deps
from app.db.session import get_db
from app.models.user import User, UserRole
from app.schemas.pedido import PedidoPortalCreate, PedidoResponse, ProductoPortal
from app.services import pedido_service, portal_service

router = APIRouter()


def _cliente_del_portal(user: User = Depends(deps.requiere_funcion("portal"))) -> User:
    if user.role != UserRole.CLIENTE:
        raise HTTPException(status_code=403, detail="Solo para clientes")
    return user


def _ejecutar(funcion, *args):
    try:
        return funcion(*args)
    except pedido_service.PedidoNoEncontrado as e:
        raise HTTPException(status_code=404, detail=str(e))
    except pedido_service.PedidosInactivos as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/mi-cuenta")
def get_mi_cuenta(db: Session = Depends(get_db), current_user: User = Depends(deps.requiere_funcion("portal"))):
    try:
        return portal_service.obtener_datos_mi_cuenta(db, current_user.id, current_user.tenant_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/catalogo", response_model=list[ProductoPortal])
def get_catalogo(db: Session = Depends(get_db), user: User = Depends(_cliente_del_portal)):
    """Productos que el cliente puede pedir (activos), con precio y foto."""
    return _ejecutar(pedido_service.catalogo_portal, db, user.id, user.tenant_id)


@router.get("/pedidos", response_model=list[PedidoResponse])
def get_mis_pedidos(db: Session = Depends(get_db), user: User = Depends(_cliente_del_portal)):
    return _ejecutar(pedido_service.pedidos_del_cliente, db, user.id, user.tenant_id)


@router.post("/pedidos", response_model=PedidoResponse)
def crear_pedido(datos: PedidoPortalCreate, db: Session = Depends(get_db), user: User = Depends(_cliente_del_portal)):
    """El pedido queda pendiente hasta que la distribuidora lo confirma."""
    return _ejecutar(pedido_service.crear_desde_portal, db, datos, user.id, user.tenant_id)


@router.post("/pedidos/{pedido_id}/cancelar", response_model=PedidoResponse)
def cancelar_pedido(pedido_id: int, db: Session = Depends(get_db), user: User = Depends(_cliente_del_portal)):
    return _ejecutar(pedido_service.cancelar_desde_portal, db, pedido_id, user.id, user.tenant_id)
