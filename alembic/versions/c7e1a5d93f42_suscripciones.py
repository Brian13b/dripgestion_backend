"""planes, suscripciones, pagos y datos fiscales de la empresa

Revision ID: c7e1a5d93f42
Revises: b2e4d8a6c1f3
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "c7e1a5d93f42"
down_revision: Union[str, Sequence[str], None] = "b2e4d8a6c1f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("tenants", sa.Column("razon_social", sa.String(), nullable=True))
    op.add_column("tenants", sa.Column("cuit", sa.String(length=11), nullable=True))
    op.add_column("tenants", sa.Column("condicion_iva", sa.String(length=25), nullable=True))

    planes = op.create_table(
        "planes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nombre", sa.String(60), nullable=False),
        sa.Column("precio", sa.Numeric(12, 2), nullable=False),
        sa.Column("max_repartidores", sa.Integer(), nullable=True),
        sa.Column("activo", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.create_index("ix_planes_id", "planes", ["id"])
    # Valores de la landing, todavía sin confirmar: se editan desde SuperAdmin.
    op.bulk_insert(planes, [
        {"nombre": "Básico", "precio": 24900, "max_repartidores": 1, "activo": True},
        {"nombre": "Avanzado", "precio": 39900, "max_repartidores": 3, "activo": True},
        {"nombre": "Completo", "precio": 69900, "max_repartidores": None, "activo": True},
    ])

    op.create_table(
        "suscripciones",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("plan_id", sa.Integer(), sa.ForeignKey("planes.id"), nullable=False),
        sa.Column("estado", sa.String(12), nullable=False),
        sa.Column("vence", sa.Date(), nullable=True),
    )
    op.create_index("ix_suscripciones_id", "suscripciones", ["id"])
    op.create_index("ix_suscripciones_tenant_id", "suscripciones", ["tenant_id"], unique=True)

    op.create_table(
        "pagos",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("monto", sa.Numeric(12, 2), nullable=False),
        sa.Column("medio", sa.String(15), nullable=False),
        sa.Column("nota", sa.String(200), nullable=True),
        sa.Column("vence_hasta", sa.Date(), nullable=False),
        sa.Column("creado_por", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_pagos_id", "pagos", ["id"])
    op.create_index("ix_pagos_tenant_id", "pagos", ["tenant_id"])


def downgrade() -> None:
    op.drop_table("pagos")
    op.drop_table("suscripciones")
    op.drop_table("planes")
    op.drop_column("tenants", "condicion_iva")
    op.drop_column("tenants", "cuit")
    op.drop_column("tenants", "razon_social")
