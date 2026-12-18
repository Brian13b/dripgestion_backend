"""Planes que se cobran a cada empresa, su suscripción y los pagos registrados a mano."""
from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, String, true
from sqlalchemy.sql import func

from app.db.base import Base
from app.db.types import Dinero

# Funciones que un plan puede incluir (las del plan Básico no se listan: las tienen todos).
FUNCIONES_PLAN = ("auditoria", "metricas", "portal", "marca")
ESTADOS_SUSCRIPCION = ("prueba", "activa", "cancelada")  # "vencida" no se guarda: se calcula
MEDIOS_PAGO = ("efectivo", "transferencia", "otro")
CONDICIONES_IVA = ("responsable_inscripto", "monotributo", "exento", "consumidor_final")


class Plan(Base):
    __tablename__ = "planes"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String(60), nullable=False)
    precio = Column(Dinero, nullable=False, default=0.0)
    max_repartidores = Column(Integer, nullable=True)  # None = sin límite
    activo = Column(Boolean, nullable=False, default=True, server_default=true())
    # Claves de FUNCIONES_PLAN separadas por coma ("" = solo lo básico).
    funciones = Column(String(120), nullable=False, default="", server_default="")


class Suscripcion(Base):
    __tablename__ = "suscripciones"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, unique=True, index=True, nullable=False)
    plan_id = Column(Integer, ForeignKey("planes.id"), nullable=False)
    estado = Column(String(12), nullable=False, default="prueba")
    vence = Column(Date, nullable=True)


class Pago(Base):
    __tablename__ = "pagos"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, index=True, nullable=False)
    fecha = Column(Date, nullable=False)
    monto = Column(Dinero, nullable=False)
    medio = Column(String(15), nullable=False)
    nota = Column(String(200), nullable=True)
    vence_hasta = Column(Date, nullable=False)
    creado_por = Column(Integer, ForeignKey("users.id"), nullable=False)
    creado_en = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
