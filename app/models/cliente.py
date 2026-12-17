import enum
from app.db.base import Base
from app.db.types import Dinero
from sqlalchemy import true, Boolean, Column, Enum, Float, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import relationship

class CondicionIVA(str, enum.Enum):
  CONSUMIDOR_FINAL = "Consumidor Final"
  MONOTRIBUTISTA = "Monotributista"
  RESPONSABLE_INSCRIPTO = "Responsable Inscripto"
  EXENTO = "Exento"

class Cliente(Base):
  __tablename__ = "clientes"

  id = Column(Integer, primary_key=True, index=True)
  tenant_id = Column(Integer, index=True, nullable=False)

  user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=True)

  # Datos de negocio
  nombre_negocio = Column(String, index=True)
  direccion = Column(String, nullable=False)
  telefono = Column(String, nullable=True)
  observaciones = Column(String, nullable=True)
  # Zona / barrio para agrupar y filtrar clientes (texto libre, opcional)
  zona = Column(String(60), nullable=True, index=True)

  # Geolocalización para mapa de reparto
  latitud = Column(Float, nullable=True)
  longitud = Column(Float, nullable=True)

  # Datos fiscales
  cuit = Column(String(11), nullable=True)
  condicion_iva = Column(
      Enum(
          CondicionIVA,
          native_enum=False,
          values_callable=lambda obj: [e.value for e in obj],
      ),
      default=CondicionIVA.CONSUMIDOR_FINAL,
      nullable=True,
  )

  # Saldos
  saldo_dinero = Column(Dinero, default=0.0)
  stock_envases = Column(JSON, default={})

  # Logística
  orden_visita_default = Column(Integer, default=0)

  # Baja lógica: el cliente deja de aparecer y de entrar al portal, pero su historial se conserva.
  activo = Column(Boolean, nullable=False, default=True, server_default=true(), index=True)

  # Relación inversa
  usuario = relationship("app.models.user.User", backref="perfil_cliente")