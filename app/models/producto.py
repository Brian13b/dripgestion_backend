import enum
from app.db.base import Base
from app.db.types import Dinero
from sqlalchemy import Boolean, Column, ForeignKey, Integer, String, false
from sqlalchemy.orm import relationship

class UnidadMedida(str, enum.Enum):
  UNIDAD = "unidad"
  CAJA = "caja"
  CAJON = "cajon"
  PACK = "pack"
  KG = "kg"
  LITRO = "litro"

class TipoEnvase(Base):
  __tablename__ = "tipos_envase"

  id = Column(Integer, primary_key=True, index=True)
  tenant_id = Column(Integer, index=True, nullable=False)
  nombre = Column(String, nullable=False)
  codigo = Column(String, index=True, nullable=False)
  valor_reposicion = Column(Dinero, default=0.0)
  activo = Column(Boolean, default=True)
  imagen_url = Column(String, nullable=True)
  imagen_public_id = Column(String, nullable=True)

  productos = relationship("Producto", back_populates="tipo_envase")


class Producto(Base):
  __tablename__ = "productos"

  id = Column(Integer, primary_key=True, index=True)
  tenant_id = Column(Integer, index=True, nullable=False)
  nombre = Column(String, index=True, nullable=False)
  codigo = Column(String, index=True, nullable=False)
  precio_actual = Column(Dinero, default=0.0)
  activo = Column(Boolean, default=True)

  unidad_medida = Column(String, default=UnidadMedida.UNIDAD.value, nullable=False)
  es_retornable = Column(Boolean, default=False, nullable=False)
  tipo_envase_id = Column(Integer, ForeignKey("tipos_envase.id"), nullable=True)
  imagen_url = Column(String, nullable=True)
  imagen_public_id = Column(String, nullable=True)

  # Control de stock (deposito y camion): solo los productos que lo tienen activado descuentan al entregar.
  controla_stock = Column(Boolean, nullable=False, default=False, server_default=false())
  stock_minimo = Column(Integer, nullable=False, default=0, server_default="0")

  tipo_envase = relationship("TipoEnvase", back_populates="productos")