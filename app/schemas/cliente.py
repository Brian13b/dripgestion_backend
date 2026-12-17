import enum
from datetime import datetime
from typing import Any, Dict, List, Optional
from app.core import validadores
from app.models.cliente import CondicionIVA
from pydantic import BaseModel, Field, computed_field, field_validator

class EnvaseSaldoItem(BaseModel):
  tipo_envase_id: int
  nombre: str
  codigo: str
  cantidad: int
  valor_reposicion: float = 0.0
  subtotal_reposicion: float = 0.0

def _limpiar_zona(v):
  """Espacios de más fuera; vacío = sin zona."""
  if v is None:
    return None
  v = " ".join(str(v).split())
  return v or None


class ClienteBase(BaseModel):
  nombre_negocio: str
  direccion: str
  telefono: Optional[str] = None
  cuit: Optional[str] = None
  condicion_iva: Optional[CondicionIVA] = CondicionIVA.CONSUMIDOR_FINAL
  observaciones: Optional[str] = None
  zona: Optional[str] = Field(default=None, max_length=60)
  latitud: Optional[float] = None
  longitud: Optional[float] = None

  @field_validator("zona")
  @classmethod
  def _zona(cls, v):
    return _limpiar_zona(v)

def _vacio_a_nulo(v):
  if isinstance(v, str) and not v.strip():
    return None
  return v


class ClienteCreate(ClienteBase):
  # Sin valor por defecto: cada cliente recibe un PIN elegido en el alta.
  pin_acceso: str

  @field_validator("pin_acceso")
  @classmethod
  def _pin(cls, v):
    return validadores.validar_pin(v)

  @field_validator("cuit")
  @classmethod
  def _cuit(cls, v):
    v = _vacio_a_nulo(v)
    return v if v is None else validadores.normalizar_cuit(v)

class ClienteUpdate(BaseModel):
  nombre_negocio: Optional[str] = None
  direccion: Optional[str] = None
  telefono: Optional[str] = None
  observaciones: Optional[str] = None
  zona: Optional[str] = Field(default=None, max_length=60)
  pin_acceso: Optional[str] = None
  cuit: Optional[str] = None
  condicion_iva: Optional[CondicionIVA] = None
  latitud: Optional[float] = None
  longitud: Optional[float] = None
  orden_visita_default: Optional[int] = None

  @field_validator("nombre_negocio", "direccion", "orden_visita_default", mode="before")
  @classmethod
  def _no_nulos(cls, v):
    """Se pueden omitir, pero no enviar en null."""
    if v is None:
      raise ValueError("No puede ser nulo")
    return v

  @field_validator("pin_acceso")
  @classmethod
  def _pin(cls, v):
    # Vacío o null = no cambiar el PIN.
    v = _vacio_a_nulo(v)
    return v if v is None else validadores.validar_pin(v)

  # El formato del CUIT se valida en el servicio, solo si cambia (puede haber datos viejos).
  @field_validator("cuit")
  @classmethod
  def _cuit(cls, v):
    return _vacio_a_nulo(v)

  @field_validator("zona")
  @classmethod
  def _zona(cls, v):
    return _limpiar_zona(v)

class ClienteResponse(ClienteBase):
  id: int
  tenant_id: int
  saldo_dinero: float
  stock_envases: Dict[str, Any] = {}
  envases_detalle: List[EnvaseSaldoItem] = []
  orden_visita_default: int
  activo: bool = True
  ultima_visita: Optional[datetime] = None
  user_id: Optional[int] = Field(default=None, exclude=True)

  @computed_field
  @property
  def has_pin(self) -> bool:
    # El PIN solo existe hasheado en el usuario de portal del cliente.
    return self.user_id is not None

  class Config:
    from_attributes = True

class MovimientoCliente(BaseModel):
  id: int
  fecha: datetime
  resumen_productos: str
  tipo: str = "movimiento"
  anulado: bool = False
  metodo_pago: Optional[str] = None
  monto_total: float
  monto_cobrado: float
  repartidor: Optional[str] = None
  observacion: Optional[str] = None
  visita_excepcional: bool = False


class UltimoPago(BaseModel):
  fecha: datetime
  monto: float
  metodo_pago: str


class ResumenCliente(BaseModel):
  ultima_visita: Optional[datetime] = None
  ultimo_pago: Optional[UltimoPago] = None
  dias_entre_entregas: Optional[int] = None


class HistorialClienteResponse(BaseModel):
  total: int
  items: List[MovimientoCliente]
  resumen: ResumenCliente


class ClienteListResponse(BaseModel):
  total: int
  items: List[ClienteResponse]

  class Config:
    from_attributes = True