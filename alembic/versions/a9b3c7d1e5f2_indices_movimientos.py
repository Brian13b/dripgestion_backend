"""indices de movimientos

Revision ID: a9b3c7d1e5f2
Revises: c8f3b1d6e924
Create Date: 2026-12-21

"""
from typing import Sequence, Union

from alembic import op

revision: str = "a9b3c7d1e5f2"
down_revision: Union[str, Sequence[str], None] = "c8f3b1d6e924"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INDICES = {
    "ix_movimientos_tenant_cliente_fecha": ["tenant_id", "cliente_id", "fecha"],
    "ix_movimientos_tenant_fecha": ["tenant_id", "fecha"],
    "ix_movimientos_recorrido_id": ["recorrido_id"],
    "ix_movimientos_repartidor_id": ["repartidor_id"],
}


def upgrade() -> None:
    for nombre, columnas in INDICES.items():
        op.create_index(nombre, "movimientos", columnas)


def downgrade() -> None:
    for nombre in INDICES:
        op.drop_index(nombre, table_name="movimientos")
