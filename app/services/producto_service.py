from fastapi import UploadFile
from sqlalchemy.orm import Session
from app.crud import crud_producto
from app.services import cloudinary_service, imagenes
from app.schemas.producto import (ProductoCreate, ProductoUpdate, TipoEnvaseCreate, TipoEnvaseUpdate)


# --- TIPOS DE ENVASE ---
def crear_tipo_envase(db: Session, envase_in: TipoEnvaseCreate, tenant_id: int):
  codigo_norm = envase_in.codigo.upper().strip()
  existente = crud_producto.get_tipo_envase_by_codigo(
      db, codigo_norm, tenant_id
  )
  if existente:
    raise ValueError("Ya existe un tipo de envase con ese código")
  return crud_producto.create_tipo_envase(db, envase_in, tenant_id)


def actualizar_tipo_envase(
    db: Session,
    tipo_envase_id: int,
    envase_in: TipoEnvaseUpdate,
    tenant_id: int,
):
  tipo_envase = crud_producto.get_tipo_envase_by_id(
      db, tipo_envase_id, tenant_id
  )
  if not tipo_envase:
    raise ValueError("Tipo de envase no encontrado")

  update_data = envase_in.model_dump(exclude_unset=True)
  for field, value in update_data.items():
    setattr(tipo_envase, field, value)

  return crud_producto.update_tipo_envase_db(db, tipo_envase)


def alternar_estado_tipo_envase(
    db: Session, tipo_envase_id: int, tenant_id: int
):
  tipo_envase = crud_producto.get_tipo_envase_by_id(
      db, tipo_envase_id, tenant_id
  )
  if not tipo_envase:
    raise ValueError("Tipo de envase no encontrado")

  tipo_envase.activo = not tipo_envase.activo
  return crud_producto.update_tipo_envase_db(db, tipo_envase)


# --- PRODUCTOS ---
def _validar_envase_producto(
    db: Session,
    es_retornable: bool,
    tipo_envase_id: int | None,
    tenant_id: int,
):
  if es_retornable:
    if not tipo_envase_id:
      raise ValueError(
          "Los productos retornables deben tener un tipo de envase asignado"
      )
    envase = crud_producto.get_tipo_envase_by_id(db, tipo_envase_id, tenant_id)
    if not envase:
      raise ValueError("El tipo de envase seleccionado no existe")
    if not envase.activo:
      raise ValueError("El tipo de envase seleccionado está inactivo")


def crear_producto(db: Session, prod_in: ProductoCreate, tenant_id: int):
  codigo_norm = prod_in.codigo.upper().strip()
  producto_existente = crud_producto.get_producto_by_codigo(
      db, codigo_norm, tenant_id
  )
  if producto_existente:
    raise ValueError("Ya existe un producto con ese código")

  _validar_envase_producto(
      db, prod_in.es_retornable, prod_in.tipo_envase_id, tenant_id
  )
  return crud_producto.create_producto(db, prod_in, tenant_id)


def actualizar_producto(
    db: Session, producto_id: int, prod_in: ProductoUpdate, tenant_id: int
):
  producto = crud_producto.get_producto_by_id(db, producto_id, tenant_id)
  if not producto:
    raise ValueError("Producto no encontrado")

  update_data = prod_in.model_dump(exclude_unset=True)

  if "codigo" in update_data and update_data["codigo"]:
    nuevo_codigo = update_data["codigo"].upper().strip()
    existente = crud_producto.get_producto_by_codigo(
        db, nuevo_codigo, tenant_id
    )
    if existente and existente.id != producto_id:
      raise ValueError("Ya existe otro producto con ese código")
    update_data["codigo"] = nuevo_codigo

  if "unidad_medida" in update_data and update_data["unidad_medida"]:
    update_data["unidad_medida"] = update_data["unidad_medida"].value

  es_retornable_final = update_data.get("es_retornable", producto.es_retornable)
  tipo_envase_final = update_data.get(
      "tipo_envase_id", producto.tipo_envase_id
  )

  if not es_retornable_final:
    update_data["tipo_envase_id"] = None
  else:
    _validar_envase_producto(db, True, tipo_envase_final, tenant_id)

  for field, value in update_data.items():
    setattr(producto, field, value)

  return crud_producto.update_producto_db(db, producto)


def alternar_estado_producto(db: Session, producto_id: int, tenant_id: int):
  producto = crud_producto.get_producto_by_id(db, producto_id, tenant_id)
  if not producto:
    raise ValueError("Producto no encontrado")

  producto.activo = not producto.activo
  return crud_producto.update_producto_db(db, producto)


# --- IMAGENES ---
def _carpeta(tenant_id: int, tipo: str) -> str:
  return f"drip_gestion/tenants/tenant_{tenant_id}/{tipo}"


def _guardar_imagen(db: Session, fila, tenant_id: int, archivo: UploadFile, tipo: str):
  """Sube la nueva imagen PRIMERO y borra la anterior recien con la base ya guardada.

  Si la subida falla, la fila conserva la imagen que tenia; si falla el borrado, solo queda
  una imagen huerfana en la nube.
  """
  imagenes.validar_imagen(archivo)
  nueva = cloudinary_service.subir_imagen(archivo, _carpeta(tenant_id, tipo))
  anterior = fila.imagen_public_id
  fila.imagen_url, fila.imagen_public_id = nueva["url"], nueva["public_id"]
  db.commit()
  db.refresh(fila)
  if anterior and anterior != nueva["public_id"]:
    cloudinary_service.borrar_imagen(anterior)
  return fila


def _quitar_imagen(db: Session, fila):
  anterior = fila.imagen_public_id
  fila.imagen_url = fila.imagen_public_id = None
  db.commit()
  db.refresh(fila)
  cloudinary_service.borrar_imagen(anterior)
  return fila


def _producto(db: Session, producto_id: int, tenant_id: int):
  producto = crud_producto.get_producto_by_id(db, producto_id, tenant_id)
  if not producto:
    raise ValueError("Producto no encontrado")
  return producto


def _tipo_envase(db: Session, tipo_envase_id: int, tenant_id: int):
  tipo = crud_producto.get_tipo_envase_by_id(db, tipo_envase_id, tenant_id)
  if not tipo:
    raise ValueError("Tipo de envase no encontrado")
  return tipo


def subir_imagen_producto(db: Session, producto_id: int, tenant_id: int, archivo: UploadFile):
  return _guardar_imagen(db, _producto(db, producto_id, tenant_id), tenant_id, archivo, "productos")


def quitar_imagen_producto(db: Session, producto_id: int, tenant_id: int):
  return _quitar_imagen(db, _producto(db, producto_id, tenant_id))


def subir_imagen_tipo_envase(db: Session, tipo_envase_id: int, tenant_id: int, archivo: UploadFile):
  return _guardar_imagen(db, _tipo_envase(db, tipo_envase_id, tenant_id), tenant_id, archivo, "envases")


def quitar_imagen_tipo_envase(db: Session, tipo_envase_id: int, tenant_id: int):
  return _quitar_imagen(db, _tipo_envase(db, tipo_envase_id, tenant_id))
