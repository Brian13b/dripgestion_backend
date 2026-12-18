"""marca propia (logo y colores) solo en el plan Completo

Revision ID: c8f3b1d6e924
Revises: b4e7a2c9d815
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "c8f3b1d6e924"
down_revision: Union[str, Sequence[str], None] = "b4e7a2c9d815"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _poner(nombre: str, funciones: str) -> None:
    op.execute(sa.text("UPDATE planes SET funciones = :f WHERE nombre = :n").bindparams(f=funciones, n=nombre))


def upgrade() -> None:
    _poner("Avanzado", "auditoria,metricas,portal")
    _poner("Completo", "auditoria,metricas,portal,marca")


def downgrade() -> None:
    _poner("Avanzado", "auditoria,metricas,portal,marca")
