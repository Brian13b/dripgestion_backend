from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import models
from app.api import deps
from app.db.session import get_db
from app.services import push_service

router = APIRouter()


class SuscripcionIn(BaseModel):
    endpoint: str = Field(min_length=10, max_length=2000)
    p256dh: str = Field(min_length=10, max_length=255)
    auth: str = Field(min_length=5, max_length=255)


class DesuscripcionIn(BaseModel):
    endpoint: str = Field(min_length=10, max_length=2000)


@router.get("/clave")
def clave_publica(current_user: models.user.User = Depends(deps.get_current_staff)):
    """Clave publica VAPID para que el navegador pueda suscribirse. 503 si el servicio no esta configurado."""
    clave = push_service.clave_publica()
    if not clave:
        raise HTTPException(status_code=503, detail="Los avisos no están configurados en el servidor")
    return {"clave": clave}


@router.post("/suscripcion", status_code=204)
def suscribir(datos: SuscripcionIn, db: Session = Depends(get_db), current_user: models.user.User = Depends(deps.get_current_staff)):
    push_service.suscribir(db, current_user, datos.endpoint, datos.p256dh, datos.auth)


@router.delete("/suscripcion", status_code=204)
def desuscribir(datos: DesuscripcionIn, db: Session = Depends(get_db), current_user: models.user.User = Depends(deps.get_current_staff)):
    push_service.desuscribir(db, current_user, datos.endpoint)
