"""Pedidos de clientes, entregados desde el reparto."""
import enum

from sqlalchemy import JSON, Column, Date, DateTime, Enum, ForeignKey, Integer, String
from sqlalchemy.sql import func

from app.db.base import Base


class EstadoPedido(str, enum.Enum):
    PENDIENTE = "pendiente"
    CONFIRMADO = "confirmado"
    RECHAZADO = "rechazado"
    CANCELADO = "cancelado"
    ENTREGADO = "entregado"


class Pedido(Base):
    __tablename__ = "pedidos"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, index=True, nullable=False)
    cliente_id = Column(Integer, ForeignKey("clientes.id"), nullable=False, index=True)
    fecha_entrega = Column(Date, nullable=False, index=True)
    estado = Column(
        Enum(EstadoPedido, native_enum=False, length=12, values_callable=lambda e: [x.value for x in e]),
        nullable=False,
        default=EstadoPedido.PENDIENTE,
    )
    items = Column(JSON, nullable=False)  # [{"producto_id": 1, "cantidad": 3}]
    nota = Column(String(300), nullable=True)
    creado_por = Column(Integer, ForeignKey("users.id"), nullable=False)
    creado_en = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    movimiento_id = Column(Integer, ForeignKey("movimientos.id"), nullable=True)
