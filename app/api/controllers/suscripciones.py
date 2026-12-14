from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api import deps
from app.db.session import get_db
from app.models.user import User
from app.schemas.suscripcion import FiscalDatos, PagoDatos, PlanDatos, PlanEditar, SuscripcionDatos
from app.services import suscripcion_service
from app.services.errores import NoEncontrado

router_planes = APIRouter()
router = APIRouter()


def _ejecutar(funcion, *args):
    try:
        return funcion(*args)
    except NoEncontrado as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router_planes.get("")
def listar_planes(db: Session = Depends(get_db), superadmin: User = Depends(deps.get_current_superadmin)):
    return suscripcion_service.listar_planes(db)


@router_planes.post("", status_code=201)
def crear_plan(datos: PlanDatos, db: Session = Depends(get_db), superadmin: User = Depends(deps.get_current_superadmin)):
    return _ejecutar(suscripcion_service.crear_plan, db, datos)


@router_planes.put("/{plan_id}")
def editar_plan(plan_id: int, datos: PlanEditar, db: Session = Depends(get_db), superadmin: User = Depends(deps.get_current_superadmin)):
    return _ejecutar(suscripcion_service.editar_plan, db, plan_id, datos)


@router.get("")
def listar_suscripciones(db: Session = Depends(get_db), superadmin: User = Depends(deps.get_current_superadmin)):
    return suscripcion_service.listar(db)


@router.get("/{tenant_id}")
def obtener_suscripcion(tenant_id: int, db: Session = Depends(get_db), superadmin: User = Depends(deps.get_current_superadmin)):
    return _ejecutar(suscripcion_service.obtener, db, tenant_id)


@router.put("/{tenant_id}")
def guardar_suscripcion(tenant_id: int, datos: SuscripcionDatos, db: Session = Depends(get_db), superadmin: User = Depends(deps.get_current_superadmin)):
    return _ejecutar(suscripcion_service.guardar, db, tenant_id, datos)


@router.put("/{tenant_id}/fiscal")
def actualizar_fiscal(tenant_id: int, datos: FiscalDatos, db: Session = Depends(get_db), superadmin: User = Depends(deps.get_current_superadmin)):
    return _ejecutar(suscripcion_service.actualizar_fiscal, db, tenant_id, datos)


@router.get("/{tenant_id}/pagos")
def listar_pagos(tenant_id: int, db: Session = Depends(get_db), superadmin: User = Depends(deps.get_current_superadmin)):
    return _ejecutar(suscripcion_service.listar_pagos, db, tenant_id)


@router.post("/{tenant_id}/pagos", status_code=201)
def registrar_pago(tenant_id: int, datos: PagoDatos, db: Session = Depends(get_db), superadmin: User = Depends(deps.get_current_superadmin)):
    return _ejecutar(suscripcion_service.registrar_pago, db, tenant_id, datos, superadmin.id)
