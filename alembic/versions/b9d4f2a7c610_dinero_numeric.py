"""dinero en Numeric(12,2) en lugar de Float (BUG-19)

Redondea a centavos lo ya guardado. Hacer backup antes: el redondeo no se deshace
(el downgrade vuelve a Float con los valores ya redondeados).

Revision ID: b9d4f2a7c610
Revises: a8c4e1f6b203
Create Date: 2026-12-10
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'b9d4f2a7c610'
down_revision: Union[str, Sequence[str], None] = 'a8c4e1f6b203'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLUMNAS = (
    ('clientes', 'saldo_dinero'),
    ('movimientos', 'monto_total'),
    ('movimientos', 'monto_cobrado'),
    ('productos', 'precio_actual'),
    ('tipos_envase', 'valor_reposicion'),
)


def upgrade() -> None:
    for tabla, columna in _COLUMNAS:
        op.alter_column(
            tabla, columna,
            existing_type=sa.Float(), type_=sa.Numeric(12, 2), existing_nullable=True,
            postgresql_using=f'round({columna}::numeric, 2)',
        )


def downgrade() -> None:
    for tabla, columna in _COLUMNAS:
        op.alter_column(
            tabla, columna,
            existing_type=sa.Numeric(12, 2), type_=sa.Float(), existing_nullable=True,
        )
