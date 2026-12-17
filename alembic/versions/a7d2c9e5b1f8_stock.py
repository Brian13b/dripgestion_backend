"""stock: deposito y camion

Revision ID: a7d2c9e5b1f8
Revises: f6c1b8e4a7d3
Create Date: 2026-12-17
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'a7d2c9e5b1f8'
down_revision: Union[str, Sequence[str], None] = 'f6c1b8e4a7d3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('productos', sa.Column('controla_stock', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('productos', sa.Column('stock_minimo', sa.Integer(), nullable=False, server_default='0'))

    op.create_table(
        'stock_saldos',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.Integer(), nullable=False),
        sa.Column('producto_id', sa.Integer(), sa.ForeignKey('productos.id', ondelete='CASCADE'), nullable=False),
        sa.Column('ubicacion', sa.String(length=10), nullable=False),
        sa.Column('camion_de', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('cantidad', sa.Integer(), nullable=False, server_default='0'),
        sa.UniqueConstraint('tenant_id', 'producto_id', 'ubicacion', 'camion_de', name='uq_stock_saldo'),
    )
    op.create_index('ix_stock_saldos_id', 'stock_saldos', ['id'])
    op.create_index('ix_stock_saldos_tenant_id', 'stock_saldos', ['tenant_id'])
    op.create_index('ix_stock_saldos_producto_id', 'stock_saldos', ['producto_id'])

    op.create_table(
        'stock_movimientos',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tenant_id', sa.Integer(), nullable=False),
        sa.Column('producto_id', sa.Integer(), sa.ForeignKey('productos.id', ondelete='CASCADE'), nullable=False),
        sa.Column('ubicacion', sa.String(length=10), nullable=False),
        sa.Column('camion_de', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('cantidad', sa.Integer(), nullable=False),
        sa.Column('saldo_resultante', sa.Integer(), nullable=False),
        sa.Column('tipo', sa.String(length=20), nullable=False),
        sa.Column('nota', sa.String(length=200), nullable=True),
        sa.Column('usuario_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('movimiento_id', sa.Integer(), sa.ForeignKey('movimientos.id'), nullable=True),
        sa.Column('referencia', sa.String(length=36), nullable=True),
        sa.Column('fecha', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('ix_stock_movimientos_id', 'stock_movimientos', ['id'])
    op.create_index('ix_stock_movimientos_tenant_id', 'stock_movimientos', ['tenant_id'])
    op.create_index('ix_stock_movimientos_producto_id', 'stock_movimientos', ['producto_id'])
    op.create_index('ix_stock_movimientos_fecha', 'stock_movimientos', ['fecha'])


def downgrade() -> None:
    op.drop_table('stock_movimientos')
    op.drop_table('stock_saldos')
    op.drop_column('productos', 'stock_minimo')
    op.drop_column('productos', 'controla_stock')
