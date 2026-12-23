import logging
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.api import deps
from app.db.session import get_db
from app.models.user import User
from app.services import dashboard_service, suscripcion_service

router = APIRouter()
logger = logging.getLogger(__name__)

# Annotated y no un `Query(...)` compartido: FastAPI le fija el alias al objeto.
Mes = Annotated[Optional[int], Query(ge=1, le=12)]
Anio = Annotated[Optional[int], Query(ge=2000, le=2100)]

@router.get("/resumen")
def get_dashboard_stats(mes_a: Mes = None, anio_a: Anio = None, mes_b: Mes = None, anio_b: Anio = None, db: Session = Depends(get_db), current_admin: User = Depends(deps.get_current_admin)):
    """Panel de inicio. Sin la función `metricas` solo van los números del día, sin gráficos ni otros meses."""
    if suscripcion_service.tiene_funcion(db, current_admin.tenant_id, "metricas"):
        return _calcular(db, current_admin, mes_a, anio_a, mes_b, anio_b)
    datos = _calcular(db, current_admin, None, None, None, None)
    return {**datos, **{clave: [] for clave in datos if clave.startswith("grafico_")}}


@router.get("/metricas")
def get_metricas(mes_a: Mes = None, anio_a: Anio = None, mes_b: Mes = None, anio_b: Anio = None, db: Session = Depends(get_db), current_admin: User = Depends(deps.get_current_admin), _plan: User = Depends(deps.requiere_funcion("metricas"))):
    """Métricas y reportes con comparativo de meses: función del plan."""
    return _calcular(db, current_admin, mes_a, anio_a, mes_b, anio_b)


def _calcular(db, current_admin, mes_a, anio_a, mes_b, anio_b):
    try:
        return dashboard_service.obtener_metricas_dashboard(db, current_admin, mes_a, anio_a, mes_b, anio_b)
    except Exception:
        logger.exception("Error al calcular métricas (tenant %s)", current_admin.tenant_id)
        raise HTTPException(status_code=500, detail="No se pudieron calcular las métricas. Probá de nuevo.")


@router.get("/mi-dia")
def get_mi_dia(db: Session = Depends(get_db), current_user: User = Depends(deps.get_current_staff)):
    """Jornada de hoy de quien reparte: turno, cobrado, entregas, camión y próximos turnos."""
    try:
        return dashboard_service.mi_dia(db, current_user)
    except Exception:
        logger.exception("Error al armar mi día (tenant %s)", current_user.tenant_id)
        raise HTTPException(status_code=500, detail="No se pudo cargar tu jornada. Probá de nuevo.")
