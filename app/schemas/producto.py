from typing import Annotated, Optional
from app.db.types import DINERO_MAXIMO
from app.models.producto import UnidadMedida
from app.services.imagenes import miniatura
from pydantic import BaseModel, Field, StringConstraints, computed_field, field_validator

# Reglas de lo que ENTRA (BUG-15). Los schemas de respuesta no las usan, para que un
# dato viejo que no las cumpla se pueda seguir leyendo y corrigiendo.
Texto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Importe = Annotated[float, Field(ge=0, le=DINERO_MAXIMO, allow_inf_nan=False)]


def _no_nulo(cls, v):
  """Se pueden omitir, pero no enviar en null."""
  if v is None:
    raise ValueError("No puede ser nulo")
  return v

# --- TIPOS DE ENVASE ---
class TipoEnvaseBase(BaseModel):
  nombre: str
  codigo: str
  valor_reposicion: float = 0.0
  activo: bool = True

class TipoEnvaseCreate(TipoEnvaseBase):
  nombre: Texto
  codigo: Texto
  valor_reposicion: Importe = 0.0

class TipoEnvaseUpdate(BaseModel):
  nombre: Optional[Texto] = None
  valor_reposicion: Optional[Importe] = None
  activo: Optional[bool] = None

  _no_nulos = field_validator("nombre", "valor_reposicion", "activo", mode="before")(_no_nulo)

class TipoEnvaseResponse(TipoEnvaseBase):
  id: int
  tenant_id: int
  imagen_url: Optional[str] = None

  @computed_field
  @property
  def imagen_miniatura(self) -> Optional[str]:
    return miniatura(self.imagen_url)

  class Config:
    from_attributes = True

# --- PRODUCTOS ---
class ProductoBase(BaseModel):
  nombre: str
  codigo: str
  precio_actual: float
  activo: bool = True
  unidad_medida: UnidadMedida = UnidadMedida.UNIDAD
  es_retornable: bool = False
  tipo_envase_id: Optional[int] = None
  controla_stock: bool = False
  stock_minimo: int = Field(default=0, ge=0, le=1_000_000)

class ProductoCreate(ProductoBase):
  nombre: Texto
  codigo: Texto
  precio_actual: Importe

class ProductoUpdate(BaseModel):
  nombre: Optional[Texto] = None
  codigo: Optional[Texto] = None
  precio_actual: Optional[Importe] = None
  activo: Optional[bool] = None
  unidad_medida: Optional[UnidadMedida] = None
  es_retornable: Optional[bool] = None
  tipo_envase_id: Optional[int] = None
  controla_stock: Optional[bool] = None
  stock_minimo: Optional[int] = Field(default=None, ge=0, le=1_000_000)

  _no_nulos = field_validator(
      "nombre", "codigo", "precio_actual", "activo", "unidad_medida", "es_retornable", "controla_stock", "stock_minimo", mode="before"
  )(_no_nulo)

class ProductoResponse(ProductoBase):
  id: int
  tenant_id: int
  imagen_url: Optional[str] = None

  @computed_field
  @property
  def imagen_miniatura(self) -> Optional[str]:
    return miniatura(self.imagen_url)
  tipo_envase: Optional[TipoEnvaseResponse] = None

  class Config:
    from_attributes = True