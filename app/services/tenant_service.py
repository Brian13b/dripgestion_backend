from sqlalchemy.orm import Session
from app.core import validadores
from app.crud import crud_tenant
from app.services.errores import NoEncontrado

def obtener_info_tenant(db: Session, subdominio: str):
    tenant = crud_tenant.get_tenant_by_subdomain(db, subdominio)
    if not tenant:
        raise ValueError("Empresa no encontrada o inactiva")
    return tenant

def actualizar_config_tenant(db: Session, tenant_id: int, config_in: dict):
    tenant = crud_tenant.get_tenant_by_id(db, tenant_id)
    if not tenant:
        raise NoEncontrado("Empresa no encontrada")

    nuevo = config_in.get("subdominio")
    if nuevo is not None:
        if nuevo == tenant.subdominio.strip().lower():
            del config_in["subdominio"]  # sin cambios
        else:
            validadores.validar_subdominio(nuevo)
            if crud_tenant.subdominio_en_uso(db, nuevo, excluir_id=tenant.id):
                raise ValueError("Ese subdominio ya está en uso por otra empresa")

    return crud_tenant.update_tenant(db, tenant, config_in)