from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text

from app.db.base import Base


class SuscripcionPush(Base):
    """Un dispositivo (navegador o app instalada) que acepto recibir avisos push."""
    __tablename__ = "suscripciones_push"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    # El endpoint identifica al dispositivo: es unico y lo define el servicio push del navegador.
    endpoint = Column(Text, nullable=False, unique=True)
    p256dh = Column(String(255), nullable=False)
    auth = Column(String(255), nullable=False)
    creada = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
