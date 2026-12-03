"""Crea las tablas del catálogo público.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "categoria",
        sa.Column("identificador", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("nombre", sa.String(length=80), nullable=False),
        sa.Column("nombre_normalizado", sa.String(length=80), nullable=False),
        sa.Column("tipo", sa.String(length=30), nullable=True),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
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
        "ix_categoria_nombre_normalizado",
        "categoria",
        ["nombre_normalizado"],
        unique=True,
    )

    op.create_table(
        "publicacion",
        sa.Column("identificador", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("tipo", sa.String(length=20), nullable=False),
        sa.Column("nombre", sa.String(length=160), nullable=False),
        sa.Column("nombre_normalizado", sa.String(length=160), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=True),
        sa.Column(
            "municipio_id",
            sa.Integer(),
            sa.ForeignKey(
                "municipio.identificador",
                name="fk_publicacion_municipio_id_municipio",
            ),
            nullable=False,
        ),
        sa.Column(
            "categoria_id",
            sa.Integer(),
            sa.ForeignKey(
                "categoria.identificador",
                name="fk_publicacion_categoria_id_categoria",
            ),
            nullable=False,
        ),
        sa.Column("estado", sa.String(length=20), nullable=False),
        sa.Column("direccion", sa.String(length=200), nullable=True),
        sa.Column("latitud", sa.Numeric(9, 6), nullable=True),
        sa.Column("longitud", sa.Numeric(9, 6), nullable=True),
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
        sa.UniqueConstraint(
            "municipio_id",
            "nombre_normalizado",
            name="uq_publicacion_municipio_nombre",
        ),
    )
    op.create_index(
        "ix_publicacion_estado_municipio",
        "publicacion",
        ["estado", "municipio_id"],
    )
    op.create_index(
        "ix_publicacion_categoria",
        "publicacion",
        ["categoria_id"],
    )

    op.create_table(
        "atractivo_detalle",
        sa.Column(
            "identificador",
            sa.Integer(),
            sa.ForeignKey("publicacion.identificador", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
        ),
        sa.Column("tipo_atractivo", sa.String(length=40), nullable=True),
    )

    op.create_table(
        "establecimiento_detalle",
        sa.Column(
            "identificador",
            sa.Integer(),
            sa.ForeignKey("publicacion.identificador", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
        ),
        sa.Column("tipo_establecimiento", sa.String(length=40), nullable=True),
        sa.Column("horario", sa.String(length=200), nullable=True),
        sa.Column("servicios", sa.Text(), nullable=True),
    )

    op.create_table(
        "ruta_detalle",
        sa.Column(
            "identificador",
            sa.Integer(),
            sa.ForeignKey("publicacion.identificador", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
        ),
        sa.Column("duracion", sa.String(length=60), nullable=True),
        sa.Column("dificultad", sa.String(length=30), nullable=True),
        sa.Column("precio_referencia", sa.Numeric(10, 2), nullable=True),
    )

    op.create_table(
        "evento_detalle",
        sa.Column(
            "identificador",
            sa.Integer(),
            sa.ForeignKey("publicacion.identificador", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
        ),
        sa.Column("fecha_inicio", sa.Date(), nullable=False),
        sa.Column("fecha_fin", sa.Date(), nullable=True),
        sa.Column("lugar", sa.String(length=160), nullable=True),
    )

    op.create_table(
        "imagen",
        sa.Column("identificador", sa.Integer(), primary_key=True, nullable=False),
        sa.Column(
            "publicacion_id",
            sa.Integer(),
            sa.ForeignKey("publicacion.identificador", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ruta", sa.String(length=500), nullable=False),
        sa.Column("texto_alternativo", sa.String(length=200), nullable=True),
        sa.Column("orden", sa.Integer(), nullable=False),
        sa.Column("principal", sa.Boolean(), nullable=False),
    )
    op.create_index(
        "ix_imagen_publicacion_orden",
        "imagen",
        ["publicacion_id", "orden"],
    )

    op.create_table(
        "contacto",
        sa.Column("identificador", sa.Integer(), primary_key=True, nullable=False),
        sa.Column(
            "publicacion_id",
            sa.Integer(),
            sa.ForeignKey("publicacion.identificador", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tipo", sa.String(length=30), nullable=False),
        sa.Column("valor", sa.String(length=200), nullable=False),
    )
    op.create_index(
        "ix_contacto_publicacion",
        "contacto",
        ["publicacion_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_contacto_publicacion", table_name="contacto")
    op.drop_table("contacto")
    op.drop_index("ix_imagen_publicacion_orden", table_name="imagen")
    op.drop_table("imagen")
    op.drop_table("evento_detalle")
    op.drop_table("ruta_detalle")
    op.drop_table("establecimiento_detalle")
    op.drop_table("atractivo_detalle")
    op.drop_index("ix_publicacion_categoria", table_name="publicacion")
    op.drop_index("ix_publicacion_estado_municipio", table_name="publicacion")
    op.drop_table("publicacion")
    op.drop_index("ix_categoria_nombre_normalizado", table_name="categoria")
    op.drop_table("categoria")
