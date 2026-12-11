"""alquiler de dispensers: equipos y cargos

Revision ID: a1d9c3f5b720
Revises: b9d4f2a7c610
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "a1d9c3f5b720"
down_revision: Union[str, Sequence[str], None] = "b9d4f2a7c610"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "equipos",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("codigo", sa.String(30), nullable=False),
        sa.Column("descripcion", sa.String(100), nullable=True),
        sa.Column("estado", sa.String(12), nullable=False),
        sa.Column("cliente_id", sa.Integer(), sa.ForeignKey("clientes.id"), nullable=True),
        sa.Column("cuota", sa.Numeric(12, 2), nullable=False),
        sa.Column("asignado_desde", sa.Date(), nullable=True),
        sa.Column("notas", sa.String(300), nullable=True),
        sa.UniqueConstraint("tenant_id", "codigo", name="uq_equipo_tenant_codigo"),
    )
    op.create_table(
        "cargos",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("cliente_id", sa.Integer(), sa.ForeignKey("clientes.id"), nullable=False),
        sa.Column("equipo_id", sa.Integer(), sa.ForeignKey("equipos.id"), nullable=False),
        sa.Column("periodo", sa.String(7), nullable=False),
        sa.Column("monto", sa.Numeric(12, 2), nullable=False),
        sa.Column("fecha", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("creado_por", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("anulado", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.UniqueConstraint("tenant_id", "equipo_id", "periodo", name="uq_cargo_equipo_periodo"),
    )
    for tabla, columnas in (("equipos", ("id", "tenant_id", "cliente_id")), ("cargos", ("id", "tenant_id", "cliente_id", "equipo_id"))):
        for columna in columnas:
            op.create_index(f"ix_{tabla}_{columna}", tabla, [columna])


def downgrade() -> None:
    op.drop_table("cargos")
    op.drop_table("equipos")
