"""Crea usuarios, prestadores y la propiedad de las publicaciones.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "usuario",
        sa.Column("identificador", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("identificador_telegram", sa.BigInteger(), nullable=False),
        sa.Column("nombre", sa.String(length=120), nullable=True),
        sa.Column("rol", sa.String(length=20), nullable=False),
        sa.Column("estado", sa.String(length=20), nullable=False),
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
        "ix_usuario_identificador_telegram",
        "usuario",
        ["identificador_telegram"],
        unique=True,
    )

    op.create_table(
        "prestador",
        sa.Column("identificador", sa.Integer(), primary_key=True, nullable=False),
        sa.Column(
            "usuario_id",
            sa.Integer(),
            sa.ForeignKey(
                "usuario.identificador",
                name="fk_prestador_usuario_id_usuario",
            ),
            nullable=False,
        ),
        sa.Column(
            "municipio_id",
            sa.Integer(),
            sa.ForeignKey(
                "municipio.identificador",
                name="fk_prestador_municipio_id_municipio",
            ),
            nullable=False,
        ),
        sa.Column("nombre_negocio", sa.String(length=160), nullable=False),
        sa.Column("nombre_negocio_normalizado", sa.String(length=160), nullable=False),
        sa.Column("estado", sa.String(length=20), nullable=False),
        sa.Column("confianza", sa.Boolean(), nullable=False),
        sa.Column("motivo_rechazo", sa.String(length=300), nullable=True),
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
        sa.UniqueConstraint("usuario_id", name="uq_prestador_usuario_id"),
        sa.UniqueConstraint(
            "municipio_id",
            "nombre_negocio_normalizado",
            name="uq_prestador_municipio_nombre",
        ),
    )
    op.create_index("ix_prestador_estado", "prestador", ["estado"])

    with op.batch_alter_table("publicacion") as lote:
        lote.add_column(sa.Column("prestador_id", sa.Integer(), nullable=True))
        lote.create_foreign_key(
            "fk_publicacion_prestador_id_prestador",
            "prestador",
            ["prestador_id"],
            ["identificador"],
            ondelete="SET NULL",
        )
        lote.create_index(
            "ix_publicacion_prestador_estado",
            ["prestador_id", "estado"],
        )


def downgrade() -> None:
    with op.batch_alter_table("publicacion") as lote:
        lote.drop_index("ix_publicacion_prestador_estado")
        lote.drop_constraint(
            "fk_publicacion_prestador_id_prestador",
            type_="foreignkey",
        )
        lote.drop_column("prestador_id")

    op.drop_index("ix_prestador_estado", table_name="prestador")
    op.drop_table("prestador")
    op.drop_index("ix_usuario_identificador_telegram", table_name="usuario")
    op.drop_table("usuario")
