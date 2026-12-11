"""Equipos en alquiler o préstamo: inventario, asignación a clientes y cuotas mensuales."""
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.timezone import hoy_local
from app.models.cliente import Cliente
from app.models.equipo import Cargo, Equipo, EstadoEquipo
from app.schemas.equipo import EquipoAsignar, EquipoDatos
from app.services.logistica_service import _centavos, _query_cliente_bloqueado


class EquipoNoEncontrado(ValueError):
    pass


def _periodo_actual() -> str:
    return hoy_local().strftime("%Y-%m")


def _equipo(db: Session, equipo_id: int, tenant_id: int) -> Equipo:
    equipo = (
        db.query(Equipo)
        .filter(Equipo.id == equipo_id, Equipo.tenant_id == tenant_id)
        .populate_existing()
        .with_for_update()
        .first()
    )
    if not equipo:
        raise EquipoNoEncontrado("Equipo no encontrado")
    return equipo


def _con_cliente(db: Session, equipo: Equipo) -> Equipo:
    equipo.cliente_nombre = (
        db.query(Cliente.nombre_negocio).filter(Cliente.id == equipo.cliente_id).scalar()
        if equipo.cliente_id
        else None
    )
    return equipo


def _guardar(db: Session, equipo: Equipo) -> Equipo:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ValueError("Ya existe un equipo con ese código")
    db.refresh(equipo)
    return _con_cliente(db, equipo)


def listar(db: Session, tenant_id: int, cliente_id: Optional[int] = None) -> list[Equipo]:
    consulta = (
        db.query(Equipo, Cliente.nombre_negocio)
        .outerjoin(Cliente, Cliente.id == Equipo.cliente_id)
        .filter(Equipo.tenant_id == tenant_id)
    )
    if cliente_id is not None:
        consulta = consulta.filter(Equipo.cliente_id == cliente_id)
    equipos = []
    for equipo, nombre in consulta.order_by(Equipo.codigo).all():
        equipo.cliente_nombre = nombre
        equipos.append(equipo)
    return equipos


def crear(db: Session, datos: EquipoDatos, tenant_id: int) -> Equipo:
    equipo = Equipo(tenant_id=tenant_id, **datos.model_dump())
    db.add(equipo)
    return _guardar(db, equipo)


def actualizar(db: Session, equipo_id: int, datos: EquipoDatos, tenant_id: int) -> Equipo:
    equipo = _equipo(db, equipo_id, tenant_id)
    for campo, valor in datos.model_dump(exclude_unset=True).items():
        setattr(equipo, campo, valor)
    return _guardar(db, equipo)


def asignar(db: Session, equipo_id: int, datos: EquipoAsignar, tenant_id: int) -> Equipo:
    equipo = _equipo(db, equipo_id, tenant_id)
    if equipo.estado != EstadoEquipo.DEPOSITO:
        raise ValueError("Solo se puede asignar un equipo que está en depósito")
    if not _query_cliente_bloqueado(db, datos.cliente_id, tenant_id).first():
        raise EquipoNoEncontrado("Cliente no encontrado")
    equipo.estado = EstadoEquipo.CLIENTE
    equipo.cliente_id = datos.cliente_id
    equipo.cuota = datos.cuota
    equipo.asignado_desde = hoy_local()
    return _guardar(db, equipo)


def cambiar_estado(db: Session, equipo_id: int, estado: EstadoEquipo, tenant_id: int) -> Equipo:
    equipo = _equipo(db, equipo_id, tenant_id)
    if estado == EstadoEquipo.CLIENTE:
        raise ValueError("Para entregarlo a un cliente usá Asignar")
    if estado == EstadoEquipo.BAJA and equipo.estado == EstadoEquipo.CLIENTE:
        raise ValueError("Primero retiralo del cliente")
    equipo.estado = estado
    equipo.cliente_id = None
    equipo.asignado_desde = None
    return _guardar(db, equipo)


def _pendientes(db: Session, tenant_id: int, periodo: str, equipo_ids: Optional[list[int]] = None):
    """Equipos en un cliente, con cuota y sin cargo (ni anulado) en el período."""
    cobrados = db.query(Cargo.equipo_id).filter(Cargo.tenant_id == tenant_id, Cargo.periodo == periodo)
    consulta = (
        db.query(Equipo, Cliente.nombre_negocio)
        .join(Cliente, Cliente.id == Equipo.cliente_id)
        .filter(
            Equipo.tenant_id == tenant_id,
            Cliente.tenant_id == tenant_id,
            Equipo.estado == EstadoEquipo.CLIENTE,
            Equipo.cuota > 0,
            Equipo.id.notin_(cobrados),
        )
    )
    if equipo_ids is not None:
        consulta = consulta.filter(Equipo.id.in_(equipo_ids))
    return consulta.order_by(Cliente.nombre_negocio, Equipo.codigo).populate_existing().all()


def vista_previa(db: Session, tenant_id: int) -> dict:
    periodo = _periodo_actual()
    items = [
        {
            "equipo_id": e.id,
            "codigo": e.codigo,
            "cliente_id": e.cliente_id,
            "cliente_nombre": nombre,
            "monto": e.cuota,
        }
        for e, nombre in _pendientes(db, tenant_id, periodo)
    ]
    return {"periodo": periodo, "total": _centavos(sum(i["monto"] for i in items)), "items": items}


def generar(db: Session, tenant_id: int, usuario_id: int, periodo: str, equipo_ids: list[int]) -> dict:
    if periodo != _periodo_actual():
        raise ValueError("El mes cambió: volvé a abrir la vista previa")
    try:
        # Se bloquean los clientes (en orden, para no cruzarse con otro pedido) y recién
        # entonces se recalcula qué falta: dos pedidos simultáneos no duplican.
        candidatos = _pendientes(db, tenant_id, periodo, equipo_ids)
        clientes = {
            cid: _query_cliente_bloqueado(db, cid, tenant_id).one()
            for cid in sorted({e.cliente_id for e, _ in candidatos})
        }
        generados, total = 0, 0.0
        for equipo, _ in _pendientes(db, tenant_id, periodo, equipo_ids):
            cliente = clientes.get(equipo.cliente_id)
            if cliente is None:
                continue
            db.add(Cargo(
                tenant_id=tenant_id,
                cliente_id=cliente.id,
                equipo_id=equipo.id,
                periodo=periodo,
                monto=equipo.cuota,
                creado_por=usuario_id,
            ))
            cliente.saldo_dinero = _centavos((cliente.saldo_dinero or 0) + equipo.cuota)
            generados += 1
            total = _centavos(total + equipo.cuota)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ValueError("Las cuotas se estaban generando desde otro lado: volvé a revisar")
    return {"periodo": periodo, "generados": generados, "total": total}


def anular(db: Session, cargo_id: int, tenant_id: int) -> None:
    cargo = db.query(Cargo).filter(Cargo.id == cargo_id, Cargo.tenant_id == tenant_id).first()
    if not cargo:
        raise EquipoNoEncontrado("Cuota no encontrada")
    cliente = _query_cliente_bloqueado(db, cargo.cliente_id, tenant_id).one()
    db.refresh(cargo)  # ya con el cliente bloqueado: dos anulaciones no restan dos veces
    if cargo.anulado:
        db.rollback()
        raise ValueError("La cuota ya estaba anulada")
    cargo.anulado = True
    cliente.saldo_dinero = _centavos((cliente.saldo_dinero or 0) - cargo.monto)
    db.commit()
