"""clientes: quitar pin_acceso (PIN en texto plano) (BUG-11)

El PIN ya vive hasheado en users.hashed_password; esta columna solo guardaba una
copia legible. El downgrade recrea la columna vacía: los PIN no se recuperan.

Revision ID: a8c4e1f6b203
Revises: f4b8d2e6a913
Create Date: 2026-12-02
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'a8c4e1f6b203'
down_revision: Union[str, Sequence[str], None] = 'f4b8d2e6a913'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_column('clientes', 'pin_acceso')


def downgrade() -> None:
    op.add_column('clientes', sa.Column('pin_acceso', sa.String(), nullable=True))
