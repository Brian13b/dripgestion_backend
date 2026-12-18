"""funciones incluidas en cada plan

Revision ID: b4e7a2c9d815
Revises: a7d2c9e5b1f8
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "b4e7a2c9d815"
down_revision: Union[str, Sequence[str], None] = "a7d2c9e5b1f8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TODAS = "auditoria,metricas,portal,marca"


def upgrade() -> None:
    op.add_column("planes", sa.Column("funciones", sa.String(length=120), nullable=False, server_default=""))
    # Como figura en la landing: Básico solo lo básico; Avanzado y Completo suman estas funciones.
    for nombre in ("Avanzado", "Completo"):
        op.execute(sa.text("UPDATE planes SET funciones = :f WHERE nombre = :n").bindparams(f=TODAS, n=nombre))


def downgrade() -> None:
    op.drop_column("planes", "funciones")
