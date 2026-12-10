"""Historial de un cliente para su ficha, y última visita para la lista."""
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.core.timezone import a_local
from app.models.cliente import Cliente
from app.models.logistica import Movimiento
from app.models.producto import Producto, TipoEnvase
from app.models.user import User
from app.services.cargos_historial import cargos_del_cliente


def anotar_ultima_visita(db: Session, tenant_id: int, clientes: list[Cliente]) -> None:
    """Pone `ultima_visita` (hora local) en cada cliente: su último movimiento."""
    ids = [c.id for c in clientes]
    ultimas = dict(
        db.query(Movimiento.cliente_id, func.max(Movimiento.fecha))
        .filter(Movimiento.tenant_id == tenant_id, Movimiento.cliente_id.in_(ids))
        .group_by(Movimiento.cliente_id)
        .all()
    ) if ids else {}
    for cliente in clientes:
        fecha = ultimas.get(cliente.id)
        cliente.ultima_visita = a_local(fecha) if fecha else None


def _entregados(mov: Movimiento) -> list[tuple[str, int]]:
    return [
        (prod_id, int(cant.get("entregado", 0)))
        for prod_id, cant in (mov.detalles or {}).items()
        if prod_id != "_devoluciones_envases" and isinstance(cant, dict) and int(cant.get("entregado", 0)) > 0
    ]


def _texto(mov: Movimiento, productos: dict, envases: dict) -> str:
    partes = [f"{cant} {productos.get(str(pid), 'Producto')}" for pid, cant in _entregados(mov)]
    devueltos = (mov.detalles or {}).get("_devoluciones_envases") or {}
    partes += [f"-{cant} {envases.get(str(eid), 'Envase')}" for eid, cant in devueltos.items() if int(cant or 0) > 0]
    return " + ".join(partes) or "Solo cobro / Sin entrega"


def _resumen(movimientos: list[Movimiento]) -> dict:
    """Sobre todo el historial (ordenado del más nuevo al más viejo)."""
    pago = next((m for m in movimientos if (m.monto_cobrado or 0) > 0), None)
    dias = sorted({a_local(m.fecha).date() for m in movimientos if _entregados(m)})
    return {
        "ultima_visita": a_local(movimientos[0].fecha) if movimientos else None,
        "ultimo_pago": pago and {
            "fecha": a_local(pago.fecha),
            "monto": pago.monto_cobrado,
            "metodo_pago": pago.metodo_pago.value,
        },
        # Con una sola entrega no hay frecuencia que calcular.
        "dias_entre_entregas": round((dias[-1] - dias[0]).days / (len(dias) - 1)) if len(dias) > 1 else None,
    }


def obtener_historial(db: Session, cliente_id: int, tenant_id: int, skip: int, limit: int, solo_pagos: bool) -> dict:
    existe = db.query(Cliente.id).filter(Cliente.id == cliente_id, Cliente.tenant_id == tenant_id).first()
    if not existe:
        raise ValueError("Cliente no encontrado")

    movimientos = (
        db.query(Movimiento)
        .filter(Movimiento.cliente_id == cliente_id, Movimiento.tenant_id == tenant_id)
        .order_by(desc(Movimiento.fecha), desc(Movimiento.id))
        .all()
    )
    filtrados = [m for m in movimientos if (m.monto_cobrado or 0) > 0] if solo_pagos else movimientos
    # Las cuotas se mezclan por fecha; no son pagos ni visitas, así que no tocan el resumen.
    cargos = [] if solo_pagos else cargos_del_cliente(db, cliente_id, tenant_id)
    todo = sorted(
        [(a_local(m.fecha), m, None) for m in filtrados] + [(a_local(c.fecha), c, texto) for c, texto in cargos],
        key=lambda fila: fila[0],
        reverse=True,
    )
    pagina = todo[skip: skip + limit]

    productos = {str(i): n for i, n in db.query(Producto.id, Producto.nombre).filter(Producto.tenant_id == tenant_id)}
    envases = {str(i): n for i, n in db.query(TipoEnvase.id, TipoEnvase.nombre).filter(TipoEnvase.tenant_id == tenant_id)}
    nombres = {
        u.id: u.full_name or u.username
        for u in db.query(User).filter(User.id.in_({m.repartidor_id for _, m, texto in pagina if texto is None}), User.tenant_id == tenant_id)
    }

    def item(fecha, fila, texto_cuota):
        if texto_cuota is not None:
            return {
                "id": fila.id, "tipo": "alquiler", "fecha": fecha, "resumen_productos": texto_cuota,
                "monto_total": fila.monto, "monto_cobrado": 0, "anulado": fila.anulado,
            }
        return {
            "id": fila.id,
            "tipo": "movimiento",
            "fecha": fecha,
            "resumen_productos": _texto(fila, productos, envases),
            "metodo_pago": fila.metodo_pago.value,
            "monto_total": fila.monto_total,
            "monto_cobrado": fila.monto_cobrado,
            "repartidor": nombres.get(fila.repartidor_id),
            "observacion": fila.observacion,
            "visita_excepcional": bool(fila.visita_excepcional),
        }

    return {
        "total": len(todo),
        "items": [item(*fila) for fila in pagina],
        "resumen": _resumen(movimientos),
    }
