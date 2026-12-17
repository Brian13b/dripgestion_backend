from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app import models
from app.api import deps
from app.db.session import get_db
from app.schemas.stock import (
    AjusteStock, IngresoStock, StockMiCamion, StockMovimientoResponse, StockProducto, TraspasoStock,
)
from app.services import stock_service
from app.services.errores import NoEncontrado

router = APIRouter()


def _ejecutar(operacion, *args):
  try:
    return operacion(*args)
  except NoEncontrado as e:
    raise HTTPException(status_code=404, detail=str(e))
  except ValueError as e:
    raise HTTPException(status_code=400, detail=str(e))


@router.get("", response_model=List[StockProducto])
def resumen(db: Session = Depends(get_db), admin: models.user.User = Depends(deps.get_current_admin)):
  """Stock de cada producto con control activado: deposito, camiones y alertas."""
  return stock_service.resumen(db, admin.tenant_id)


@router.get("/mi-camion", response_model=List[StockMiCamion])
def mi_camion(db: Session = Depends(get_db), user: models.user.User = Depends(deps.get_current_staff)):
  return stock_service.mi_camion(db, user.tenant_id, user)


@router.get("/movimientos", response_model=List[StockMovimientoResponse])
def movimientos(producto_id: Optional[int] = None, skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db), admin: models.user.User = Depends(deps.get_current_admin)):
  return stock_service.movimientos(db, admin.tenant_id, producto_id, skip, limit)


@router.post("/ingreso", status_code=204)
def ingreso(datos: IngresoStock, db: Session = Depends(get_db), admin: models.user.User = Depends(deps.get_current_admin)):
  _ejecutar(stock_service.ingresar, db, admin.tenant_id, admin, datos.producto_id, datos.cantidad, datos.nota)


@router.post("/traspaso", status_code=204)
def traspaso(datos: TraspasoStock, db: Session = Depends(get_db), admin: models.user.User = Depends(deps.get_current_admin)):
  _ejecutar(stock_service.traspasar, db, admin.tenant_id, admin, datos.producto_id, datos.repartidor_id, datos.cantidad, datos.sentido, datos.nota)


@router.post("/ajuste", status_code=204)
def ajuste(datos: AjusteStock, db: Session = Depends(get_db), admin: models.user.User = Depends(deps.get_current_admin)):
  _ejecutar(stock_service.ajustar, db, admin.tenant_id, admin, datos.producto_id, datos.ubicacion, datos.repartidor_id, datos.cantidad_real, datos.motivo)
