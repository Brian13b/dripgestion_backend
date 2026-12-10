from pydantic import BaseModel, ConfigDict, field_validator
from typing import Optional
from app.core import validadores
from app.models.user import UserRole

class UserBase(BaseModel):
    username: str
    full_name: Optional[str] = None
    is_active: Optional[bool] = True
    role: UserRole = UserRole.CLIENTE

class UserCreate(UserBase):
    password: str
    # La empresa se toma SIEMPRE del admin autenticado; este campo, si llega, se ignora.
    tenant_id: Optional[int] = None
    role: UserRole = UserRole.REPARTIDOR

    @field_validator("password")
    @classmethod
    def _password(cls, v):
        return validadores.validar_password(v)

class UserUpdate(BaseModel):
    username: Optional[str] = None
    full_name: Optional[str] = None
    role: Optional[UserRole] = None
    is_active: Optional[bool] = True
    password: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)

    @field_validator("password")
    @classmethod
    def _password(cls, v):
        # Vacía o nula significa "no cambiarla".
        return validadores.validar_password(v) if v else v

    @field_validator("username", "role", "is_active", mode="before")
    @classmethod
    def _no_nulos(cls, v):
        """Se pueden omitir, pero no enviar en null (BUG-05)."""
        if v is None:
            raise ValueError("No puede ser nulo")
        return v

class UserResponse(BaseModel):
  id: int
  username: str
  full_name: Optional[str] = None
  role: str
  tenant_id: Optional[int] = None
  is_active: bool

  class Config:
    from_attributes = True

class PasswordUpdate(BaseModel):
    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _password(cls, v):
        return validadores.validar_password(v)