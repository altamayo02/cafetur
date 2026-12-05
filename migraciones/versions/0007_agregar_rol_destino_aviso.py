"""Agrega el rol destinatario a la bandeja de salida.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("aviso_salida") as lote:
        lote.add_column(sa.Column("rol_destino", sa.String(length=20), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("aviso_salida") as lote:
        lote.drop_column("rol_destino")
