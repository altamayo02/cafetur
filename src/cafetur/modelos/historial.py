"""Modelo de historial de estados de una publicación."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, ModeloConFechas

if TYPE_CHECKING:
    from .publicacion import Publicacion
    from .usuario import Usuario


class HistorialEstado(ModeloConFechas, Base):
    """Registro de auditoría de cada transición de estado.

    En el incremento 4 se agregará la referencia a las solicitudes; por ahora
    solo audita publicaciones.
    """

    __tablename__ = "historial_estado"
    __table_args__ = (Index("ix_historial_estado_publicacion", "publicacion_id", "creado_en"),)

    identificador: Mapped[int] = mapped_column(primary_key=True)
    publicacion_id: Mapped[int | None] = mapped_column(
        ForeignKey("publicacion.identificador", ondelete="CASCADE"),
        nullable=True,
    )
    estado_anterior: Mapped[str | None] = mapped_column(String(20), nullable=True)
    estado_nuevo: Mapped[str] = mapped_column(String(20), nullable=False)
    motivo: Mapped[str | None] = mapped_column(String(300), nullable=True)
    responsable_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuario.identificador", ondelete="SET NULL"),
        nullable=True,
    )

    publicacion: Mapped[Publicacion | None] = relationship(back_populates="historial")
    responsable: Mapped[Usuario | None] = relationship()
