from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app import models
from app.api import deps
from app.db.session import get_db
from app.services import push_service

router = APIRouter()

# Servicios de avisos de los navegadores. El servidor hace un POST al endpoint guardado: sin esta
# lista, cualquier usuario del equipo podría apuntarlo a la red interna o a un sitio ajeno.
SERVICIOS_DE_AVISOS = (
    "fcm.googleapis.com", "android.googleapis.com",  # Chrome, Android y derivados
    ".push.services.mozilla.com",                    # Firefox
    ".push.apple.com",                               # Safari e iPhone
    ".notify.windows.com",                           # Edge en Windows
)


class SuscripcionIn(BaseModel):
    endpoint: str = Field(min_length=10, max_length=2000)
    p256dh: str = Field(min_length=10, max_length=255)
    auth: str = Field(min_length=5, max_length=255)

    @field_validator("endpoint")
    @classmethod
    def _servicio_conocido(cls, v: str) -> str:
        url = urlsplit(v)
        host = url.hostname or ""
        conocido = any(host.endswith(s) if s.startswith(".") else host == s for s in SERVICIOS_DE_AVISOS)
        # netloc igual al host: sin usuario, puerto ni barras invertidas que se lean distinto al enviar.
        if url.scheme != "https" or url.netloc.lower() != host or not conocido:
            raise ValueError("No es un servicio de avisos conocido")
        return v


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
