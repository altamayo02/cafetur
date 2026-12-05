"""Modelos de publicación y sus detalles por tipo."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Date,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, ModeloConFechas
from .categoria import Categoria
from .contacto import Contacto
from .imagen import Imagen
from .municipio import Municipio

if TYPE_CHECKING:
    from .historial import HistorialEstado
    from .prestador import Prestador
    from .solicitud import Solicitud


class Publicacion(ModeloConFechas, Base):
    """Registro central del catálogo. Su tipo determina el detalle asociado."""

    __tablename__ = "publicacion"
    __table_args__ = (
        UniqueConstraint(
            "municipio_id",
            "nombre_normalizado",
            name="uq_publicacion_municipio_nombre",
        ),
        Index("ix_publicacion_estado_municipio", "estado", "municipio_id"),
        Index("ix_publicacion_categoria", "categoria_id"),
        Index("ix_publicacion_prestador_estado", "prestador_id", "estado"),
    )

    identificador: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    nombre: Mapped[str] = mapped_column(String(160), nullable=False)
    nombre_normalizado: Mapped[str] = mapped_column(String(160), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text(), nullable=True)
    municipio_id: Mapped[int] = mapped_column(ForeignKey("municipio.identificador"), nullable=False)
    categoria_id: Mapped[int] = mapped_column(ForeignKey("categoria.identificador"), nullable=False)
    prestador_id: Mapped[int | None] = mapped_column(
        ForeignKey("prestador.identificador", ondelete="SET NULL"), nullable=True
    )
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="borrador")
    direccion: Mapped[str | None] = mapped_column(String(200), nullable=True)
    latitud: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    longitud: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)

    municipio: Mapped[Municipio] = relationship()
    categoria: Mapped[Categoria] = relationship()
    prestador: Mapped[Prestador | None] = relationship(back_populates="publicaciones")
    imagenes: Mapped[list[Imagen]] = relationship(
        back_populates="publicacion",
        cascade="all, delete-orphan",
        order_by="Imagen.orden",
    )
    contactos: Mapped[list[Contacto]] = relationship(
        back_populates="publicacion",
        cascade="all, delete-orphan",
    )
    historial: Mapped[list[HistorialEstado]] = relationship(
        back_populates="publicacion",
        cascade="all, delete-orphan",
        order_by="HistorialEstado.identificador",
    )
    solicitudes: Mapped[list[Solicitud]] = relationship(
        back_populates="publicacion",
        cascade="all, delete-orphan",
        order_by="Solicitud.identificador",
    )

    __mapper_args__ = {
        "polymorphic_on": tipo,
        "polymorphic_identity": "publicacion",
    }

    @property
    def motivo_rechazo(self) -> str | None:
        """Motivo del último rechazo registrado en el historial."""
        for entrada in reversed(self.historial):
            if entrada.estado_nuevo == "rechazado":
                return entrada.motivo
        return None


class Atractivo(Publicacion):
    """Sitio natural, cultural, histórico o patrimonial."""

    __tablename__ = "atractivo_detalle"

    identificador: Mapped[int] = mapped_column(
        ForeignKey("publicacion.identificador", ondelete="CASCADE"),
        primary_key=True,
    )
    tipo_atractivo: Mapped[str | None] = mapped_column(String(40), nullable=True)

    __mapper_args__ = {"polymorphic_identity": "atractivo"}


class Establecimiento(Publicacion):
    """Hotel, finca, alojamiento rural o restaurante."""

    __tablename__ = "establecimiento_detalle"

    identificador: Mapped[int] = mapped_column(
        ForeignKey("publicacion.identificador", ondelete="CASCADE"),
        primary_key=True,
    )
    tipo_establecimiento: Mapped[str | None] = mapped_column(String(40), nullable=True)
    horario: Mapped[str | None] = mapped_column(String(200), nullable=True)
    servicios: Mapped[str | None] = mapped_column(Text(), nullable=True)

    __mapper_args__ = {"polymorphic_identity": "establecimiento"}


class Ruta(Publicacion):
    """Recorrido, actividad o experiencia guiada."""

    __tablename__ = "ruta_detalle"

    identificador: Mapped[int] = mapped_column(
        ForeignKey("publicacion.identificador", ondelete="CASCADE"),
        primary_key=True,
    )
    duracion: Mapped[str | None] = mapped_column(String(60), nullable=True)
    dificultad: Mapped[str | None] = mapped_column(String(30), nullable=True)
    precio_referencia: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)

    __mapper_args__ = {"polymorphic_identity": "ruta"}


class Evento(Publicacion):
    """Festividad, feria o actividad cultural con fecha."""

    __tablename__ = "evento_detalle"

    identificador: Mapped[int] = mapped_column(
        ForeignKey("publicacion.identificador", ondelete="CASCADE"),
        primary_key=True,
    )
    fecha_inicio: Mapped[date] = mapped_column(Date(), nullable=False)
    fecha_fin: Mapped[date | None] = mapped_column(Date(), nullable=True)
    lugar: Mapped[str | None] = mapped_column(String(160), nullable=True)

    __mapper_args__ = {"polymorphic_identity": "evento"}
