"""Planes, suscripciones y pagos de cada empresa. Todo lo opera el superadmin."""
import calendar
from datetime import date
from typing import Optional

from sqlalchemy.orm import Session

from app.core import validadores
from app.core.timezone import hoy_local
from app.models.suscripcion import FUNCIONES_PLAN, Pago, Plan, Suscripcion
from app.models.tenant import Tenant
from app.schemas.suscripcion import FiscalDatos, PagoDatos, PlanDatos, PlanEditar, SuscripcionDatos
from app.services.errores import NoEncontrado


def estado_calculado(sus: Optional[Suscripcion], hoy: date) -> str:
  """'vencida' no se guarda: una suscripción vigente hasta hoy inclusive deja de serlo mañana."""
  if sus is None:
    return "sin_suscripcion"
  if sus.estado == "cancelada":
    return "cancelada"
  if sus.vence is not None and sus.vence < hoy:
    return "vencida"
  return sus.estado


def _plan_dict(plan: Optional[Plan]):
  if plan is None:
    return None
  return {"id": plan.id, "nombre": plan.nombre, "precio": plan.precio,
          "max_repartidores": plan.max_repartidores, "activo": plan.activo,
          "funciones": _funciones_de(plan)}


def _funciones_de(plan: Plan) -> list:
  guardadas = {f for f in (plan.funciones or "").split(",") if f}
  return [f for f in FUNCIONES_PLAN if f in guardadas]


# ─── Qué puede usar cada empresa según su plan ───────────────────────────────
def plan_de_empresa(db: Session, tenant_id: Optional[int]) -> Optional[Plan]:
  """El plan asignado, o None si la empresa todavía no tiene uno (queda sin restricciones)."""
  if tenant_id is None:
    return None
  sus = db.query(Suscripcion).filter(Suscripcion.tenant_id == tenant_id).first()
  return db.query(Plan).filter(Plan.id == sus.plan_id).first() if sus else None


def acceso_de_empresa(db: Session, tenant_id: Optional[int]) -> dict:
  """Lo que la empresa puede usar. Sin plan asignado no se restringe nada."""
  plan = plan_de_empresa(db, tenant_id)
  if plan is None:
    return {"plan": None, "funciones": list(FUNCIONES_PLAN), "max_repartidores": None}
  return {"plan": plan.nombre, "funciones": _funciones_de(plan), "max_repartidores": plan.max_repartidores}


def tiene_funcion(db: Session, tenant_id: Optional[int], clave: str) -> bool:
  return clave in acceso_de_empresa(db, tenant_id)["funciones"]


# ─── Planes ──────────────────────────────────────────────────────────────────
def listar_planes(db: Session):
  planes = db.query(Plan).order_by(Plan.activo.desc(), Plan.id).all()
  return [_plan_dict(p) for p in planes]


def _nombre_en_uso(db: Session, nombre: str, excluir_id: Optional[int] = None) -> bool:
  clave = nombre.lower()
  return any(p.nombre.lower() == clave and p.id != excluir_id for p in db.query(Plan).all())


def crear_plan(db: Session, datos: PlanDatos):
  if _nombre_en_uso(db, datos.nombre):
    raise ValueError("Ya existe un plan con ese nombre")
  plan = Plan(nombre=datos.nombre, precio=datos.precio, max_repartidores=datos.max_repartidores,
              funciones=",".join(datos.funciones))
  db.add(plan)
  db.commit()
  db.refresh(plan)
  return _plan_dict(plan)


def editar_plan(db: Session, plan_id: int, datos: PlanEditar):
  plan = db.query(Plan).filter(Plan.id == plan_id).first()
  if not plan:
    raise NoEncontrado("Plan no encontrado")
  if _nombre_en_uso(db, datos.nombre, excluir_id=plan.id):
    raise ValueError("Ya existe un plan con ese nombre")
  plan.nombre, plan.precio = datos.nombre, datos.precio
  plan.max_repartidores, plan.activo = datos.max_repartidores, datos.activo
  plan.funciones = ",".join(datos.funciones)
  db.commit()
  db.refresh(plan)
  return _plan_dict(plan)


# ─── Suscripciones ───────────────────────────────────────────────────────────
def _tenant(db: Session, tenant_id: int) -> Tenant:
  tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
  if not tenant:
    raise NoEncontrado("Empresa no encontrada")
  return tenant


def _dias_restantes(sus: Optional[Suscripcion], hoy: date):
  return (sus.vence - hoy).days if sus is not None and sus.vence is not None else None


def obtener(db: Session, tenant_id: int):
  tenant = _tenant(db, tenant_id)
  sus = db.query(Suscripcion).filter(Suscripcion.tenant_id == tenant_id).first()
  plan = db.query(Plan).filter(Plan.id == sus.plan_id).first() if sus else None
  hoy = hoy_local()
  return {
      "tenant_id": tenant.id,
      "plan": _plan_dict(plan),
      "estado": estado_calculado(sus, hoy),
      "estado_guardado": sus.estado if sus else None,
      "vence": sus.vence if sus else None,
      "dias_restantes": _dias_restantes(sus, hoy),
      "fiscal": {"razon_social": tenant.razon_social, "cuit": tenant.cuit, "condicion_iva": tenant.condicion_iva},
  }


def guardar(db: Session, tenant_id: int, datos: SuscripcionDatos):
  _tenant(db, tenant_id)
  plan = db.query(Plan).filter(Plan.id == datos.plan_id).first()
  if not plan or not plan.activo:
    raise ValueError("El plan no existe o está desactivado")
  sus = db.query(Suscripcion).filter(Suscripcion.tenant_id == tenant_id).first()
  if sus is None:
    sus = Suscripcion(tenant_id=tenant_id)
    db.add(sus)
  sus.plan_id, sus.estado, sus.vence = plan.id, datos.estado, datos.vence
  db.commit()
  return obtener(db, tenant_id)


def listar(db: Session):
  hoy = hoy_local()
  planes = {p.id: p for p in db.query(Plan).all()}
  suscripciones = {s.tenant_id: s for s in db.query(Suscripcion).all()}
  ultimos = {}
  for pago in db.query(Pago).order_by(Pago.id).all():
    ultimos[pago.tenant_id] = {"fecha": pago.fecha, "monto": pago.monto}
  filas = []
  for t in db.query(Tenant).all():
    sus = suscripciones.get(t.id)
    filas.append({
        "tenant_id": t.id, "nombre": t.nombre, "subdominio": t.subdominio, "is_active": bool(t.is_active),
        "plan": _plan_dict(planes.get(sus.plan_id)) if sus else None,
        "estado": estado_calculado(sus, hoy),
        "vence": sus.vence if sus else None,
        "dias_restantes": _dias_restantes(sus, hoy),
        "ultimo_pago": ultimos.get(t.id),
    })
  # Primero lo que vence antes; sin fecha o sin suscripción, al final.
  filas.sort(key=lambda f: (f["vence"] is None, f["vence"] or date.max, f["tenant_id"]))
  return filas


# ─── Pagos ───────────────────────────────────────────────────────────────────
def sumar_un_mes(d: date) -> date:
  """Un mes calendario después; si el mes siguiente es más corto, el último día (31/01 -> 28/02)."""
  anio, mes = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
  return date(anio, mes, min(d.day, calendar.monthrange(anio, mes)[1]))


def _pago_dict(p: Pago):
  return {"id": p.id, "fecha": p.fecha, "monto": p.monto, "medio": p.medio, "nota": p.nota, "vence_hasta": p.vence_hasta}


def registrar_pago(db: Session, tenant_id: int, datos: PagoDatos, usuario_id: int):
  _tenant(db, tenant_id)
  sus = (
      db.query(Suscripcion).filter(Suscripcion.tenant_id == tenant_id)
      .populate_existing().with_for_update().first()
  )
  if sus is None:
    raise ValueError("Asigná un plan a la empresa antes de registrar un pago")
  hoy = hoy_local()
  base = max(hoy, sus.vence) if sus.vence else hoy
  nuevo_vencimiento = sumar_un_mes(base)
  pago = Pago(
      tenant_id=tenant_id, fecha=datos.fecha or hoy, monto=datos.monto, medio=datos.medio,
      nota=(datos.nota or "").strip() or None, vence_hasta=nuevo_vencimiento, creado_por=usuario_id,
  )
  sus.vence = nuevo_vencimiento
  if sus.estado == "prueba":
    sus.estado = "activa"
  db.add(pago)
  db.commit()
  db.refresh(pago)
  return _pago_dict(pago)


def listar_pagos(db: Session, tenant_id: int):
  _tenant(db, tenant_id)
  pagos = db.query(Pago).filter(Pago.tenant_id == tenant_id).order_by(Pago.id.desc()).all()
  return [_pago_dict(p) for p in pagos]


# ─── Datos fiscales ──────────────────────────────────────────────────────────
def actualizar_fiscal(db: Session, tenant_id: int, datos: FiscalDatos):
  tenant = _tenant(db, tenant_id)
  cuit = (datos.cuit or "").strip()
  tenant.cuit = validadores.normalizar_cuit(cuit) if cuit else None
  tenant.razon_social = " ".join((datos.razon_social or "").split()) or None
  tenant.condicion_iva = datos.condicion_iva
  db.commit()
  return {"razon_social": tenant.razon_social, "cuit": tenant.cuit, "condicion_iva": tenant.condicion_iva}
