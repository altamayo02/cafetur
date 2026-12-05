"""Agrega la respuesta de las solicitudes de información.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("solicitud") as lote:
        lote.add_column(sa.Column("respuesta", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("solicitud") as lote:
        lote.drop_column("respuesta")
