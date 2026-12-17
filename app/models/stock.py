from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint

from app.db.base import Base

DEPOSITO = "deposito"
CAMION = "camion"
SIN_CAMION = 0  # `camion_de` del deposito: no pertenece a ningun repartidor


class StockSaldo(Base):
    """Cuantas unidades de un producto hay en una ubicacion: el deposito o el camion de un repartidor."""
    __tablename__ = "stock_saldos"
    __table_args__ = (
        UniqueConstraint("tenant_id", "producto_id", "ubicacion", "camion_de", name="uq_stock_saldo"),
    )

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, index=True, nullable=False)
    producto_id = Column(Integer, ForeignKey("productos.id", ondelete="CASCADE"), index=True, nullable=False)
    ubicacion = Column(String(10), nullable=False)
    camion_de = Column(Integer, nullable=False, default=SIN_CAMION)  # user_id del repartidor, o 0 en el deposito
    cantidad = Column(Integer, nullable=False, default=0)


class StockMovimiento(Base):
    """Historial: cada cambio de stock queda registrado con quien lo hizo y por que."""
    __tablename__ = "stock_movimientos"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, index=True, nullable=False)
    producto_id = Column(Integer, ForeignKey("productos.id", ondelete="CASCADE"), index=True, nullable=False)
    ubicacion = Column(String(10), nullable=False)
    camion_de = Column(Integer, nullable=False, default=SIN_CAMION)
    cantidad = Column(Integer, nullable=False)           # con signo: + suma, - resta
    saldo_resultante = Column(Integer, nullable=False)
    tipo = Column(String(20), nullable=False)            # ingreso | carga_camion | descarga_camion | ajuste | entrega
    nota = Column(String(200), nullable=True)
    usuario_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    movimiento_id = Column(Integer, ForeignKey("movimientos.id"), nullable=True)  # la entrega que lo origino
    referencia = Column(String(36), nullable=True)       # une las dos patas de una carga o descarga
    fecha = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
