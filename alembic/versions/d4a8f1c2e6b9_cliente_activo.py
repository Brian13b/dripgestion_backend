"""clientes.activo (baja logica)

Revision ID: d4a8f1c2e6b9
Revises: c7e1a5d93f42
Create Date: 2026-12-17
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'd4a8f1c2e6b9'
down_revision: Union[str, Sequence[str], None] = 'c7e1a5d93f42'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('clientes', sa.Column('activo', sa.Boolean(), nullable=False, server_default=sa.true()))
    op.create_index('ix_clientes_activo', 'clientes', ['activo'])


def downgrade() -> None:
    op.drop_index('ix_clientes_activo', table_name='clientes')
    op.drop_column('clientes', 'activo')
