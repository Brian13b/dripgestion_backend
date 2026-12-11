from typing import Optional
from pydantic import BaseModel, field_validator
from app.core import branding, validadores

_COLORES = (
    "color_primario", "color_primario_light", "color_primario_dark",
    "color_background", "color_success", "color_danger", "color_secondary",
)

class TenantBase(BaseModel):
    nombre: str
    subdominio: str
    whatsapp: Optional[str] = None
    logo_url: Optional[str] = None
    logo_public_id: Optional[str] = None
    is_active: bool = True
    pedidos_activos: bool = False
    font_sans: Optional[str] = branding.FONT_SANS
    color_primario: Optional[str] = branding.COLOR_PRIMARIO
    color_primario_light: Optional[str] = branding.COLOR_PRIMARIO_LIGHT
    color_primario_dark: Optional[str] = branding.COLOR_PRIMARIO_DARK
    color_background: Optional[str] = branding.COLOR_BACKGROUND
    color_success: Optional[str] = branding.COLOR_SUCCESS
    color_danger: Optional[str] = branding.COLOR_DANGER
    color_secondary: Optional[str] = branding.COLOR_SECONDARY

class TenantCreate(TenantBase):
    nombre: Optional[str] = None
    subdominio: Optional[str] = None
    whatsapp: Optional[str] = None
    logo_url: Optional[str] = None
    logo_public_id: Optional[str] = None
    is_active: Optional[bool] = None
    font_sans: Optional[str] = None
    color_primario: Optional[str] = None
    color_primario_light: Optional[str] = None
    color_primario_dark: Optional[str] = None
    color_background: Optional[str] = None
    color_success: Optional[str] = None
    color_danger: Optional[str] = None
    color_secondary: Optional[str] = None

class TenantUpdate(BaseModel):
    # Sin logo_url ni logo_public_id (si llegan, se ignoran): solo los escribe la subida
    # de logo, que además borra en Cloudinary el public_id guardado.
    nombre: Optional[str] = None
    subdominio: Optional[str] = None
    whatsapp: Optional[str] = None
    font_sans: Optional[str] = None
    color_primario: Optional[str] = None
    color_primario_light: Optional[str] = None
    color_primario_dark: Optional[str] = None
    color_background: Optional[str] = None
    color_success: Optional[str] = None
    color_danger: Optional[str] = None
    color_secondary: Optional[str] = None
    pedidos_activos: Optional[bool] = None

    @field_validator("nombre", "subdominio", "pedidos_activos", mode="before")
    @classmethod
    def _no_nulos(cls, v):
        if v is None:
            raise ValueError("No puede ser nulo")
        return v

    @field_validator("subdominio")
    @classmethod
    def _subdominio(cls, v):
        # El formato se valida en el servicio, solo si cambia: así una empresa con un
        # subdominio viejo no válido se puede seguir editando.
        return v.strip().lower()

    @field_validator(*_COLORES)
    @classmethod
    def _color(cls, v):
        return v if v is None else validadores.validar_color(v)

    @field_validator("font_sans")
    @classmethod
    def _fuente(cls, v):
        return v if v is None else validadores.validar_fuente(v)

class TenantOnboardingCreate(BaseModel):
  # Datos de la empresa
  nombre: str
  subdominio: str
  whatsapp: Optional[str] = None
  color_primario: Optional[str] = branding.COLOR_PRIMARIO

  admin_username: str
  admin_password: str
  admin_full_name: str

  @field_validator("subdominio")
  @classmethod
  def _subdominio(cls, v):
    return validadores.validar_subdominio(v.strip().lower())

  @field_validator("color_primario")
  @classmethod
  def _color(cls, v):
    return v if v is None else validadores.validar_color(v)

  @field_validator("admin_password")
  @classmethod
  def _password(cls, v):
    return validadores.validar_password(v)

class TenantResponse(TenantBase):
    id: int
    is_active: bool

    class Config:
        from_attributes = True