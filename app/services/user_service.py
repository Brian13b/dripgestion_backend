from sqlalchemy.orm import Session
from app.core import intentos_login
from app.crud import crud_user
from app.models.user import User, UserRole
from app.schemas.user import UserCreate, UserUpdate
from app.services import suscripcion_service
from app.services.errores import Conflicto, NoEncontrado
from fastapi import HTTPException, status

# Roles que un administrador de empresa puede asignar. SUPERADMIN y CLIENTE quedan afuera:
# el superadmin es del sistema y los clientes se crean desde el módulo de clientes.
ROLES_ASIGNABLES = {UserRole.ADMIN, UserRole.REPARTIDOR}


def _validar_rol_asignable(role):
    if role is not None and role not in ROLES_ASIGNABLES:
        raise ValueError("Rol no permitido: solo se puede asignar administrador o repartidor.")


def _validar_cupo_repartidores(db: Session, tenant_id: int, excluir_id=None):
    """No deja pasar el máximo de repartidores activos que permite el plan de la empresa."""
    tope = suscripcion_service.acceso_de_empresa(db, tenant_id)["max_repartidores"]
    if tope is None:
        return
    consulta = db.query(User).filter(
        User.tenant_id == tenant_id, User.role == UserRole.REPARTIDOR, User.is_active.is_(True)
    )
    if excluir_id is not None:
        consulta = consulta.filter(User.id != excluir_id)
    if consulta.count() >= tope:
        raise ValueError(
            f"Tu plan permite hasta {tope} repartidor{'es' if tope != 1 else ''} activo{'s' if tope != 1 else ''}. "
            "Para sumar más, consultá para cambiar de plan."
        )


def crear_nuevo_usuario(db: Session, user_in: UserCreate, tenant_id: int):
    _validar_rol_asignable(user_in.role)
    if user_in.role == UserRole.REPARTIDOR and user_in.is_active is not False:
        _validar_cupo_repartidores(db, tenant_id)
    user_existente = crud_user.get_user_by_username(db, user_in.username, tenant_id)
    if user_existente:
        raise ValueError("El nombre de usuario ya está registrado en esta empresa.")
    
    return crud_user.create_user_within_tenant(db, user_in, tenant_id)

def listar_usuarios(db: Session, tenant_id: int):
    return crud_user.get_users_by_tenant(db, tenant_id)

def obtener_por_id(db: Session, user_id: int, tenant_id: int):
    # Los usuarios con rol CLIENTE (portal) no forman parte del equipo.
    return db.query(User).filter(
        User.id == user_id,
        User.tenant_id == tenant_id,
        User.role != UserRole.CLIENTE,
    ).first()

def _validar_cambio_propio(user_in: UserUpdate, actor: User):
    """Nadie se desactiva ni cambia su propio rol: la empresa no puede quedar sin administrador."""
    cambios = user_in.model_dump(exclude_unset=True)
    if cambios.get("is_active") is False:
        raise ValueError("No podés desactivar tu propio usuario.")
    if "role" in cambios and cambios["role"] != actor.role:
        raise ValueError("No podés cambiar tu propio rol.")


def actualizar_usuario(db: Session, user_id: int, user_in: UserUpdate, tenant_id: int, actor: User):
    if user_id == actor.id:
        _validar_cambio_propio(user_in, actor)
    _validar_rol_asignable(user_in.role)
    user_existente = crud_user.get_user_by_username(db, user_in.username, tenant_id)
    if user_existente and user_existente.id != user_id:
        raise ValueError("El nombre de usuario ya está siendo usado por otro miembro.")
    if user_in.role == UserRole.REPARTIDOR and user_in.is_active is not False:
        _validar_cupo_repartidores(db, tenant_id, excluir_id=user_id)
    
    user_actualizado = crud_user.update_user_within_tenant(db, user_id, user_in, tenant_id)
    if not user_actualizado:
        raise ValueError("Usuario no encontrado o no pertenece a la empresa.")
    if user_in.password:
        intentos_login.liberar(intentos_login.de_usuario(user_id))

    return user_actualizado

def eliminar_usuario(db: Session, user_id: int, tenant_id: int, actor_id: int):
    if user_id == actor_id:
        raise ValueError("No podés eliminar tu propio usuario.")
    user = obtener_por_id(db, user_id, tenant_id)
    if not user:
        raise NoEncontrado("El usuario no existe o no pertenece a tu empresa.")
    referencias = crud_user.referencias_de_usuario(db, user.id)
    if referencias:
        raise Conflicto(
            f"No se puede eliminar: el usuario tiene {', '.join(referencias)}. "
            "El historial se conserva; para quitarle el acceso, cambiale la contraseña "
            "(eso cierra sus sesiones)."
        )
    crud_user.delete_user(db, user)