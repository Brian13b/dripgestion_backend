"""imagen de productos y tipos de envase (Cloudinary)

Revision ID: f6c1b8e4a7d3
Revises: e5b9a3d7f2c4
Create Date: 2026-12-17
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'f6c1b8e4a7d3'
down_revision: Union[str, Sequence[str], None] = 'e5b9a3d7f2c4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for tabla in ('productos', 'tipos_envase'):
        op.add_column(tabla, sa.Column('imagen_url', sa.String(), nullable=True))
        op.add_column(tabla, sa.Column('imagen_public_id', sa.String(), nullable=True))


def downgrade() -> None:
    for tabla in ('productos', 'tipos_envase'):
        op.drop_column(tabla, 'imagen_public_id')
        op.drop_column(tabla, 'imagen_url')
