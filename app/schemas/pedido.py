from datetime import date
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from app.models.pedido import EstadoPedido


class ItemPedido(BaseModel):
    producto_id: int
    cantidad: int = Field(gt=0, le=10000)


class PedidoDatos(BaseModel):
    fecha_entrega: date
    items: List[ItemPedido] = Field(min_length=1, max_length=100)
    nota: Optional[str] = Field(None, max_length=300)


class PedidoCreate(PedidoDatos):
    cliente_id: int
    confirmar: bool = False


class PedidoEstadoNuevo(BaseModel):
    # "entregado" no se pide a mano: lo pone la entrega.
    estado: Literal["confirmado", "rechazado", "cancelado"]


class ItemPedidoResponse(BaseModel):
    producto_id: int
    nombre: str
    cantidad: int
    precio: float
    activo: bool


class PedidoResponse(BaseModel):
    id: int
    cliente_id: int
    cliente_nombre: str
    fecha_entrega: date
    estado: EstadoPedido
    items: List[ItemPedidoResponse]
    total_estimado: float
    nota: Optional[str] = None
    atrasado: bool


class CargaItem(BaseModel):
    producto_id: int
    nombre: str
    cantidad: int
