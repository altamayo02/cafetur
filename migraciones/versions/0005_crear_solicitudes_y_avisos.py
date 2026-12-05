"""Crea solicitudes, bandeja de salida y auditoría de solicitudes.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "solicitud",
        sa.Column("identificador", sa.Integer(), primary_key=True, nullable=False),
        sa.Column(
            "publicacion_id",
            sa.Integer(),
            sa.ForeignKey(
                "publicacion.identificador",
                name="fk_solicitud_publicacion_id_publicacion",
                ondelete="CASCADE",
            ),
            nullable=False,
        ),
        sa.Column(
            "usuario_id",
            sa.Integer(),
            sa.ForeignKey(
                "usuario.identificador",
                name="fk_solicitud_usuario_id_usuario",
                ondelete="CASCADE",
            ),
            nullable=False,
        ),
        sa.Column("tipo", sa.String(length=20), nullable=False),
        sa.Column("radicado", sa.String(length=20), nullable=False),
        sa.Column("fecha_deseada", sa.Date(), nullable=True),
        sa.Column("cantidad_personas", sa.Integer(), nullable=True),
        sa.Column("observaciones", sa.Text(), nullable=True),
        sa.Column("estado", sa.String(length=20), nullable=False),
        sa.Column("vence_en", sa.DateTime(timezone=True), nullable=True),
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
        sa.UniqueConstraint("radicado", name="uq_solicitud_radicado"),
    )
    op.create_index(
        "ix_solicitud_publicacion_estado",
        "solicitud",
        ["publicacion_id", "estado"],
    )
    op.create_index(
        "ix_solicitud_usuario_creado",
        "solicitud",
        ["usuario_id", "creado_en"],
    )
    op.create_index(
        "ix_solicitud_estado_vence",
        "solicitud",
        ["estado", "vence_en"],
    )

    op.create_table(
        "aviso_salida",
        sa.Column("identificador", sa.Integer(), primary_key=True, nullable=False),
        sa.Column(
            "usuario_id",
            sa.Integer(),
            sa.ForeignKey(
                "usuario.identificador",
                name="fk_aviso_salida_usuario_id_usuario",
                ondelete="CASCADE",
            ),
            nullable=False,
        ),
        sa.Column(
            "solicitud_id",
            sa.Integer(),
            sa.ForeignKey(
                "solicitud.identificador",
                name="fk_aviso_salida_solicitud_id_solicitud",
                ondelete="SET NULL",
            ),
            nullable=True,
        ),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column("estado", sa.String(length=20), nullable=False),
        sa.Column("intentos", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error", sa.String(length=300), nullable=True),
        sa.Column("enviado_en", sa.DateTime(timezone=True), nullable=True),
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
        "ix_aviso_salida_estado_creado",
        "aviso_salida",
        ["estado", "creado_en"],
    )
    op.create_index("ix_aviso_salida_usuario", "aviso_salida", ["usuario_id"])

    with op.batch_alter_table("historial_estado") as lote:
        lote.add_column(
            sa.Column(
                "solicitud_id",
                sa.Integer(),
                sa.ForeignKey(
                    "solicitud.identificador",
                    name="fk_historial_estado_solicitud_id_solicitud",
                    ondelete="CASCADE",
                ),
                nullable=True,
            )
        )
        lote.create_index(
            "ix_historial_estado_solicitud",
            ["solicitud_id", "creado_en"],
        )


def downgrade() -> None:
    with op.batch_alter_table("historial_estado") as lote:
        lote.drop_index("ix_historial_estado_solicitud")
        lote.drop_column("solicitud_id")

    op.drop_index("ix_aviso_salida_usuario", table_name="aviso_salida")
    op.drop_index("ix_aviso_salida_estado_creado", table_name="aviso_salida")
    op.drop_table("aviso_salida")

    op.drop_index("ix_solicitud_estado_vence", table_name="solicitud")
    op.drop_index("ix_solicitud_usuario_creado", table_name="solicitud")
    op.drop_index("ix_solicitud_publicacion_estado", table_name="solicitud")
    op.drop_table("solicitud")
