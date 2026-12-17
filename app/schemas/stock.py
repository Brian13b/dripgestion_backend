from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

CantidadStock = Field(gt=0, le=1_000_000)


class IngresoStock(BaseModel):
  producto_id: int
  cantidad: int = CantidadStock
  nota: Optional[str] = Field(default=None, max_length=200)


class TraspasoStock(BaseModel):
  """Mueve mercaderia entre el deposito y el camion de un repartidor."""
  producto_id: int
  repartidor_id: int
  cantidad: int = CantidadStock
  # carga: deposito -> camion. descarga: camion -> deposito (lo que sobro al volver).
  sentido: Literal["carga", "descarga"]
  nota: Optional[str] = Field(default=None, max_length=200)


class AjusteStock(BaseModel):
  """Corrige lo que hay (conteo fisico): se indica la cantidad real, no la diferencia."""
  producto_id: int
  ubicacion: Literal["deposito", "camion"]
  repartidor_id: Optional[int] = None  # obligatorio si la ubicacion es un camion
  cantidad_real: int = Field(ge=0, le=1_000_000)
  motivo: str = Field(min_length=3, max_length=200)


class StockCamion(BaseModel):
  user_id: int
  nombre: str
  cantidad: int


class StockProducto(BaseModel):
  producto_id: int
  nombre: str
  activo: bool
  imagen_miniatura: Optional[str] = None
  stock_minimo: int
  deposito: int
  camiones: List[StockCamion]
  total: int
  # None = todo bien. "bajo": el deposito esta por debajo del minimo. "negativo": hay saldos negativos
  # (se entrego mas de lo cargado: conviene recontar).
  alerta: Optional[Literal["bajo", "negativo"]] = None


class StockMiCamion(BaseModel):
  producto_id: int
  cantidad: int


class StockMovimientoResponse(BaseModel):
  id: int
  fecha: datetime
  producto_id: int
  producto: str
  ubicacion: str
  camion_de: Optional[str] = None
  cantidad: int
  saldo_resultante: int
  tipo: str
  nota: Optional[str] = None
  usuario: Optional[str] = None
