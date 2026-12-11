"""pedidos y activación del módulo por empresa

Revision ID: b2e4d8a6c1f3
Revises: a1d9c3f5b720
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "b2e4d8a6c1f3"
down_revision: Union[str, Sequence[str], None] = "a1d9c3f5b720"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("tenants", sa.Column("pedidos_activos", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.create_table(
        "pedidos",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("cliente_id", sa.Integer(), sa.ForeignKey("clientes.id"), nullable=False),
        sa.Column("fecha_entrega", sa.Date(), nullable=False),
        sa.Column("estado", sa.String(12), nullable=False),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.Column("nota", sa.String(300), nullable=True),
        sa.Column("creado_por", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("movimiento_id", sa.Integer(), sa.ForeignKey("movimientos.id"), nullable=True),
    )
    for columna in ("id", "tenant_id", "cliente_id", "fecha_entrega"):
        op.create_index(f"ix_pedidos_{columna}", "pedidos", [columna])


def downgrade() -> None:
    op.drop_table("pedidos")
    op.drop_column("tenants", "pedidos_activos")
