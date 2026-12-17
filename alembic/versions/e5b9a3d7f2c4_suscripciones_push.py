"""suscripciones_push (avisos push a repartidores)

Revision ID: e5b9a3d7f2c4
Revises: d4a8f1c2e6b9
Create Date: 2026-12-17
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'e5b9a3d7f2c4'
down_revision: Union[str, Sequence[str], None] = 'd4a8f1c2e6b9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'suscripciones_push',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('endpoint', sa.Text(), nullable=False, unique=True),
        sa.Column('p256dh', sa.String(length=255), nullable=False),
        sa.Column('auth', sa.String(length=255), nullable=False),
        sa.Column('creada', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('ix_suscripciones_push_id', 'suscripciones_push', ['id'])
    op.create_index('ix_suscripciones_push_tenant_id', 'suscripciones_push', ['tenant_id'])
    op.create_index('ix_suscripciones_push_user_id', 'suscripciones_push', ['user_id'])


def downgrade() -> None:
    op.drop_table('suscripciones_push')
