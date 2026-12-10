from datetime import date
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.db.types import DINERO_MAXIMO
from app.models.equipo import EstadoEquipo

Cuota = Field(0, ge=0, le=DINERO_MAXIMO, allow_inf_nan=False)


class EquipoDatos(BaseModel):
    codigo: str = Field(..., max_length=30)
    descripcion: Optional[str] = Field(None, max_length=100)
    cuota: float = Cuota
    notas: Optional[str] = Field(None, max_length=300)

    @field_validator("codigo")
    @classmethod
    def _codigo(cls, v):
        v = " ".join(v.split()).upper()
        if not v:
            raise ValueError("El código es obligatorio")
        return v


class EquipoAsignar(BaseModel):
    cliente_id: int
    cuota: float = Cuota


class EquipoEstadoNuevo(BaseModel):
    estado: EstadoEquipo


class EquipoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    codigo: str
    descripcion: Optional[str] = None
    estado: EstadoEquipo
    cliente_id: Optional[int] = None
    cliente_nombre: Optional[str] = None
    cuota: float
    asignado_desde: Optional[date] = None
    notas: Optional[str] = None


class CuotaPendiente(BaseModel):
    equipo_id: int
    codigo: str
    cliente_id: int
    cliente_nombre: str
    monto: float


class VistaPreviaCuotas(BaseModel):
    periodo: str
    total: float
    items: List[CuotaPendiente]


class GenerarCuotas(BaseModel):
    periodo: str
    equipo_ids: List[int] = Field(..., max_length=2000)


class CuotasGeneradas(BaseModel):
    periodo: str
    generados: int
    total: float
