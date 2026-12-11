"""Equipos alquilados o prestados (dispensers, heladeras, choperas), y las cuotas que generan."""
import enum

from sqlalchemy import Boolean, Column, Date, DateTime, Enum, ForeignKey, Integer, String, UniqueConstraint, false
from sqlalchemy.sql import func

from app.db.base import Base
from app.db.types import Dinero


class EstadoEquipo(str, enum.Enum):
    DEPOSITO = "deposito"
    CLIENTE = "cliente"
    REPARACION = "reparacion"
    BAJA = "baja"


class Equipo(Base):
    __tablename__ = "equipos"
    __table_args__ = (UniqueConstraint("tenant_id", "codigo", name="uq_equipo_tenant_codigo"),)

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, index=True, nullable=False)
    codigo = Column(String(30), nullable=False)  # siempre en mayúsculas
    descripcion = Column(String(100), nullable=True)
    estado = Column(
        Enum(EstadoEquipo, native_enum=False, length=12, values_callable=lambda e: [x.value for x in e]),
        nullable=False,
        default=EstadoEquipo.DEPOSITO,
    )
    cliente_id = Column(Integer, ForeignKey("clientes.id"), nullable=True, index=True)
    cuota = Column(Dinero, nullable=False, default=0.0)  # 0 = prestado
    asignado_desde = Column(Date, nullable=True)
    notas = Column(String(300), nullable=True)


class Cargo(Base):
    """Cuota de un mes. No es un movimiento: no cuenta como entrega, visita ni cobro."""
    __tablename__ = "cargos"
    __table_args__ = (UniqueConstraint("tenant_id", "equipo_id", "periodo", name="uq_cargo_equipo_periodo"),)

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, index=True, nullable=False)
    cliente_id = Column(Integer, ForeignKey("clientes.id"), nullable=False, index=True)
    equipo_id = Column(Integer, ForeignKey("equipos.id"), nullable=False, index=True)
    periodo = Column(String(7), nullable=False)  # AAAA-MM
    monto = Column(Dinero, nullable=False)
    fecha = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    creado_por = Column(Integer, ForeignKey("users.id"), nullable=False)
    anulado = Column(Boolean, nullable=False, default=False, server_default=false())
