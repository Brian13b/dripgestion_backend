from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api import deps
from app.db.session import get_db
from app.models.user import User
from app.schemas.equipo import (CuotasGeneradas, EquipoAsignar, EquipoDatos, EquipoEstadoNuevo, EquipoResponse, GenerarCuotas, VistaPreviaCuotas)
from app.services import equipo_service

router = APIRouter()


def _ejecutar(funcion, *args):
    try:
        return funcion(*args)
    except equipo_service.EquipoNoEncontrado as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("", response_model=list[EquipoResponse])
def get_equipos(cliente_id: Optional[int] = None, db: Session = Depends(get_db), user: User = Depends(deps.get_current_staff)):
    return equipo_service.listar(db, user.tenant_id, cliente_id)


@router.post("", response_model=EquipoResponse)
def create_equipo(datos: EquipoDatos, db: Session = Depends(get_db), admin: User = Depends(deps.get_current_admin)):
    return _ejecutar(equipo_service.crear, db, datos, admin.tenant_id)


@router.get("/cuotas/vista-previa", response_model=VistaPreviaCuotas)
def preview_cuotas(db: Session = Depends(get_db), admin: User = Depends(deps.get_current_admin)):
    return equipo_service.vista_previa(db, admin.tenant_id)


@router.post("/cuotas", response_model=CuotasGeneradas)
def generate_cuotas(datos: GenerarCuotas, db: Session = Depends(get_db), admin: User = Depends(deps.get_current_admin)):
    return _ejecutar(equipo_service.generar, db, admin.tenant_id, admin.id, datos.periodo, datos.equipo_ids)


@router.post("/cargos/{cargo_id}/anular")
def void_cargo(cargo_id: int, db: Session = Depends(get_db), admin: User = Depends(deps.get_current_admin)):
    _ejecutar(equipo_service.anular, db, cargo_id, admin.tenant_id)
    return {"message": "Cuota anulada"}


@router.put("/{equipo_id}", response_model=EquipoResponse)
def update_equipo(equipo_id: int, datos: EquipoDatos, db: Session = Depends(get_db), admin: User = Depends(deps.get_current_admin)):
    return _ejecutar(equipo_service.actualizar, db, equipo_id, datos, admin.tenant_id)


@router.post("/{equipo_id}/asignar", response_model=EquipoResponse)
def assign_equipo(equipo_id: int, datos: EquipoAsignar, db: Session = Depends(get_db), admin: User = Depends(deps.get_current_admin)):
    return _ejecutar(equipo_service.asignar, db, equipo_id, datos, admin.tenant_id)


@router.post("/{equipo_id}/estado", response_model=EquipoResponse)
def change_estado(equipo_id: int, datos: EquipoEstadoNuevo, db: Session = Depends(get_db), admin: User = Depends(deps.get_current_admin)):
    return _ejecutar(equipo_service.cambiar_estado, db, equipo_id, datos.estado, admin.tenant_id)
