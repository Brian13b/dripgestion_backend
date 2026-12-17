from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app import models, schemas
from app.api import deps
from app.schemas.cliente import HistorialClienteResponse
from app.db.session import get_db
from app.services import cliente_service, historial_cliente_service

router = APIRouter()

@router.get("", response_model=schemas.ClienteListResponse)
def read_clientes(db: Session = Depends(get_db), skip: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500), estado: str = Query("activos", pattern="^(activos|inactivos|todos)$"), current_user: models.user.User = Depends(deps.get_current_staff)):
    return cliente_service.obtener_clientes_paginados(db, current_user.tenant_id, skip, limit, estado)

@router.post("", response_model=schemas.ClienteResponse)
def create_cliente(cliente_in: schemas.ClienteCreate, db: Session = Depends(get_db), current_user: models.user.User = Depends(deps.get_current_staff)):
    try:
        return cliente_service.crear_cliente_con_acceso(db, cliente_in, current_user.tenant_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/{cliente_id}", response_model=schemas.ClienteResponse)
def read_cliente_by_id(cliente_id: int, db: Session = Depends(get_db), current_user: models.user.User = Depends(deps.get_current_staff)):
    try:
        return cliente_service.obtener_cliente_por_id(db, cliente_id, current_user.tenant_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

@router.get("/{cliente_id}/movimientos", response_model=HistorialClienteResponse)
def read_historial_cliente(cliente_id: int, db: Session = Depends(get_db), skip: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100), solo_pagos: bool = False, current_user: models.user.User = Depends(deps.get_current_staff)):
    try:
        return historial_cliente_service.obtener_historial(db, cliente_id, current_user.tenant_id, skip, limit, solo_pagos)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

@router.put("/{cliente_id}", response_model=schemas.ClienteResponse)
def update_cliente(cliente_id: int, cliente_in: schemas.ClienteUpdate, db: Session = Depends(get_db), current_user: models.user.User = Depends(deps.get_current_staff)):
    try:
        return cliente_service.actualizar_cliente(db, cliente_id, cliente_in.model_dump(exclude_unset=True), current_user.tenant_id)
    except ValueError as e:
        status_code = 404 if "no encontrado" in str(e).lower() else 400
        raise HTTPException(status_code=status_code, detail=str(e))

@router.delete("/{cliente_id}")
def delete_cliente(cliente_id: int, db: Session = Depends(get_db), current_user: models.user.User = Depends(deps.get_current_admin)):
    try:
        cliente_service.eliminar_cliente(db, cliente_id, current_user.tenant_id)
        return {"message": "Cliente eliminado exitosamente"}
    except cliente_service.ClienteConHistorialError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/{cliente_id}/baja", response_model=schemas.ClienteResponse)
def dar_de_baja(cliente_id: int, db: Session = Depends(get_db), current_user: models.user.User = Depends(deps.get_current_admin)):
    try:
        return cliente_service.dar_de_baja_cliente(db, cliente_id, current_user.tenant_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/{cliente_id}/reactivar", response_model=schemas.ClienteResponse)
def reactivar(cliente_id: int, db: Session = Depends(get_db), current_user: models.user.User = Depends(deps.get_current_admin)):
    try:
        return cliente_service.reactivar_cliente(db, cliente_id, current_user.tenant_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
