from sqlalchemy.orm import Session
from app.models.equipo import Cargo
from app.models.pedido import Pedido
from app.models.logistica import Movimiento, Recorrido, TurnoRepartidor
from app.models.user import User, UserRole
from app.core.security import get_password_hash
from app.schemas.user import UserUpdate

def get_user_by_username(db: Session, username: str, tenant_id: int):
    return db.query(User).filter(User.username == username, User.tenant_id == tenant_id).first()

def get_users_by_tenant(db: Session, tenant_id: int):
    return db.query(User).filter(User.tenant_id == tenant_id, User.role != UserRole.CLIENTE).all()

def create_user_within_tenant(db: Session, user_in, tenant_id: int):
    db_user = User(
        username=user_in.username,
        full_name=user_in.full_name,
        hashed_password=get_password_hash(user_in.password),
        role=user_in.role,
        tenant_id=tenant_id,
        is_active=True
    )
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user

def update_user_within_tenant(db: Session, user_id: int, user_in: UserUpdate, tenant_id: int):
    db_user = db.query(User).filter(
        User.id == user_id, User.tenant_id == tenant_id, User.role != UserRole.CLIENTE
    ).first()
    if not db_user:
        return None

    update_data = user_in.model_dump(exclude_unset=True)

    # La contraseña llega como "password" pero se guarda hasheada en "hashed_password".
    nueva_password = update_data.pop("password", None)
    if nueva_password:
        db_user.hashed_password = get_password_hash(nueva_password)
        db_user.token_version += 1  # cierra las sesiones abiertas del usuario

    for field, value in update_data.items():
        setattr(db_user, field, value)

    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user

def referencias_de_usuario(db: Session, user_id: int) -> list:
    """Qué datos apuntan al usuario (y por lo tanto impiden borrarlo)."""
    consultas = (
        ("movimientos", db.query(Movimiento.id).filter(Movimiento.repartidor_id == user_id)),
        ("pedidos cargados", db.query(Pedido.id).filter(Pedido.creado_por == user_id)),
        ("cuotas generadas", db.query(Cargo.id).filter(Cargo.creado_por == user_id)),
        ("turnos", db.query(TurnoRepartidor.id).filter(TurnoRepartidor.user_id == user_id)),
        ("recorridos asignados", db.query(Recorrido.id).filter(Recorrido.repartidor_id == user_id)),
    )
    return [nombre for nombre, consulta in consultas if consulta.first() is not None]

def delete_user(db: Session, user: User):
    db.delete(user)
    db.commit()