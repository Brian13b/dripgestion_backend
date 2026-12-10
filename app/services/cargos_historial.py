"""Las cuotas de un cliente, listas para mezclar con sus movimientos."""
from sqlalchemy.orm import Session

from app.models.equipo import Cargo, Equipo

MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre")


def cargos_del_cliente(db: Session, cliente_id: int, tenant_id: int) -> list[tuple[Cargo, str]]:
    """(cargo, texto) del más nuevo al más viejo."""
    filas = (
        db.query(Cargo, Equipo.codigo, Equipo.descripcion)
        .join(Equipo, Equipo.id == Cargo.equipo_id)
        .filter(Cargo.cliente_id == cliente_id, Cargo.tenant_id == tenant_id)
        .order_by(Cargo.fecha.desc(), Cargo.id.desc())
        .all()
    )
    return [
        (c, f"Alquiler {MESES[int(c.periodo[5:]) - 1]} · " + (f"{que} ({codigo})" if que else codigo))
        for c, codigo, que in filas
    ]
