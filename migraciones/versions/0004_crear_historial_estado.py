"""Crea el historial de estados de las publicaciones.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "historial_estado",
        sa.Column("identificador", sa.Integer(), primary_key=True, nullable=False),
        sa.Column(
            "publicacion_id",
            sa.Integer(),
            sa.ForeignKey(
                "publicacion.identificador",
                name="fk_historial_estado_publicacion_id_publicacion",
                ondelete="CASCADE",
            ),
            nullable=True,
        ),
        sa.Column("estado_anterior", sa.String(length=20), nullable=True),
        sa.Column("estado_nuevo", sa.String(length=20), nullable=False),
        sa.Column("motivo", sa.String(length=300), nullable=True),
        sa.Column(
            "responsable_id",
            sa.Integer(),
            sa.ForeignKey(
                "usuario.identificador",
                name="fk_historial_estado_responsable_id_usuario",
                ondelete="SET NULL",
            ),
            nullable=True,
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_historial_estado_publicacion",
        "historial_estado",
        ["publicacion_id", "creado_en"],
    )


def downgrade() -> None:
    op.drop_index("ix_historial_estado_publicacion", table_name="historial_estado")
    op.drop_table("historial_estado")
