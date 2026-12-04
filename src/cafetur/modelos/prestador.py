"""Modelo de prestador."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, ModeloConFechas

if TYPE_CHECKING:
    from .municipio import Municipio
    from .publicacion import Publicacion
    from .usuario import Usuario


class Prestador(ModeloConFechas, Base):
    """Perfil de negocio vinculado a un usuario; puede tener varias publicaciones."""

    __tablename__ = "prestador"
    __table_args__ = (
        UniqueConstraint(
            "municipio_id",
            "nombre_negocio_normalizado",
            name="uq_prestador_municipio_nombre",
        ),
        Index("ix_prestador_estado", "estado"),
    )

    identificador: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuario.identificador"), nullable=False, unique=True
    )
    municipio_id: Mapped[int] = mapped_column(ForeignKey("municipio.identificador"), nullable=False)
    nombre_negocio: Mapped[str] = mapped_column(String(160), nullable=False)
    nombre_negocio_normalizado: Mapped[str] = mapped_column(String(160), nullable=False)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="pendiente")
    confianza: Mapped[bool] = mapped_column(default=False, nullable=False)
    motivo_rechazo: Mapped[str | None] = mapped_column(String(300), nullable=True)

    usuario: Mapped[Usuario] = relationship(back_populates="prestador")
    municipio: Mapped[Municipio] = relationship()
    publicaciones: Mapped[list[Publicacion]] = relationship(back_populates="prestador")
