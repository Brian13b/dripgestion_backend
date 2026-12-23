from typing import Generator, Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app import models, schemas
from app.core import monitoreo, security
from app.core.config import settings
from app.db.session import SessionLocal, get_db

reusable_oauth2 = OAuth2PasswordBearer(
    tokenUrl="/api/v1/auth/login/access-token"
)

def get_db_session() -> Generator:
    try:
        db = SessionLocal()
        yield db
    finally:
        db.close()

def get_current_user(db: Session = Depends(get_db), token: str = Depends(reusable_oauth2)) -> models.user.User:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id: str = payload.get("sub")
        token_version: int = payload.get("version") 
        token_data = schemas.token.TokenPayload(**payload)
    except (JWTError, ValidationError):
        # 401 (no 403): el front cierra sesión ante un 401, p. ej. con un token vencido (BUG-12).
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No se pudo validar las credenciales",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(models.user.User).filter(models.user.User.id == token_data.sub).first()

    if not user:
        # Token válido de un usuario que ya no existe: sesión inválida, no "recurso no encontrado".
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario no encontrado",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Usuario inactivo")
        
    if token_version is None or user.token_version != token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, 
            detail="Sesión invalidada. Por favor, vuelva a iniciar sesión."
        )

    if user.tenant_id:
        monitoreo.marcar_empresa(user.tenant_id)

    if user.role != models.user.UserRole.SUPERADMIN:
        if not user.tenant_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Usuario sin empresa asignada",
            )
        tenant = (
            db.query(models.tenant.Tenant)
            .filter(models.tenant.Tenant.id == user.tenant_id)
            .first()
        )
        if not tenant or not tenant.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "El acceso de esta empresa se encuentra suspendido. Contacte a"
                    " soporte."
                ),
        )
    
    return user

def get_current_staff(
    current_user: models.user.User = Depends(get_current_user)
) -> models.user.User:
    """Personal de la empresa (admin o repartidor). Excluye a los usuarios con
    rol CLIENTE (portal) y al superadmin, que no opera datos de una empresa."""
    if current_user.role not in [
        models.user.UserRole.ADMIN,
        models.user.UserRole.REPARTIDOR,
    ]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tenés permiso para realizar esta acción",
        )
    return current_user


def get_current_admin(
    current_user: models.user.User = Depends(get_current_user)
) -> models.user.User:
    if current_user.role not in [
        models.user.UserRole.ADMIN,
        models.user.UserRole.SUPERADMIN,
    ]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="El usuario no tiene privilegios de administrador",
        )
    return current_user

def get_current_superadmin(current_user: models.user.User = Depends(get_current_user)) -> models.user.User:
  if current_user.role != models.user.UserRole.SUPERADMIN:
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Acceso restringido al administrador del sistema",
    )
  return current_user


def requiere_funcion(clave: str):
    """Dependencia: la empresa del usuario tiene `clave` en su plan. El superadmin siempre pasa."""
    def _verificar(
        current_user: models.user.User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> models.user.User:
        from app.services import suscripcion_service
        if current_user.role != models.user.UserRole.SUPERADMIN and not suscripcion_service.tiene_funcion(
            db, current_user.tenant_id, clave
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Tu plan no incluye esta función. Consultá para cambiar de plan.",
            )
        return current_user
    return _verificar
