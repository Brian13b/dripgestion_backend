from datetime import date
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from app.db.types import DINERO_MAXIMO


class PlanDatos(BaseModel):
    nombre: str = Field(..., max_length=60)
    precio: float = Field(..., ge=0, le=DINERO_MAXIMO, allow_inf_nan=False)
    max_repartidores: Optional[int] = Field(None, ge=1)
    funciones: List[Literal["auditoria", "metricas", "portal", "marca"]] = Field(default_factory=list)

    @field_validator("funciones")
    @classmethod
    def _sin_repetidas(cls, v):
        return list(dict.fromkeys(v))

    @field_validator("nombre")
    @classmethod
    def _nombre(cls, v):
        v = " ".join(v.split())
        if not v:
            raise ValueError("El nombre es obligatorio")
        return v


class PlanEditar(PlanDatos):
    activo: bool = True


class SuscripcionDatos(BaseModel):
    plan_id: int
    estado: Literal["prueba", "activa", "cancelada"]
    vence: Optional[date] = None


class PagoDatos(BaseModel):
    monto: float = Field(..., gt=0, le=DINERO_MAXIMO, allow_inf_nan=False)
    medio: Literal["efectivo", "transferencia", "otro"]
    fecha: Optional[date] = None
    nota: Optional[str] = Field(None, max_length=200)


class FiscalDatos(BaseModel):
    razon_social: Optional[str] = Field(None, max_length=120)
    cuit: Optional[str] = Field(None, max_length=20)
    condicion_iva: Optional[Literal["responsable_inscripto", "monotributo", "exento", "consumidor_final"]] = None
