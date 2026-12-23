from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.config import settings

# max_overflow: reserva para /health y los avisos push, que no pasan por el límite de concurrencia.
engine = create_engine(
    settings.SQLALCHEMY_DATABASE_URL,
    pool_size=settings.DB_POOL_SIZE,
    max_overflow=5,
    pool_pre_ping=True,
    hide_parameters=True,  # los errores de base no incluyen teléfonos ni claves en el log ni en Sentry
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()