import logging
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.api import deps
from app.db.session import get_db
from app.models.user import User
from app.services import dashboard_service

router = APIRouter()
logger = logging.getLogger(__name__)

# Annotated y no un `Query(...)` compartido: FastAPI le fija el alias al objeto.
Mes = Annotated[Optional[int], Query(ge=1, le=12)]
Anio = Annotated[Optional[int], Query(ge=2000, le=2100)]

@router.get("/resumen")
def get_dashboard_stats(mes_a: Mes = None, anio_a: Anio = None, mes_b: Mes = None, anio_b: Anio = None, db: Session = Depends(get_db), current_admin: User = Depends(deps.get_current_admin)):
    try:
        return dashboard_service.obtener_metricas_dashboard(db, current_admin, mes_a, anio_a, mes_b, anio_b)
    except Exception:
        logger.exception("Error al calcular métricas (tenant %s)", current_admin.tenant_id)
        raise HTTPException(status_code=500, detail="No se pudieron calcular las métricas. Probá de nuevo.")