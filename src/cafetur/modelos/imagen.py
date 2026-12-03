"""Modelo de imagen de una publicación."""

from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class Imagen(Base):
    """Archivo visual asociado a una publicación."""

    __tablename__ = "imagen"
    __table_args__ = (Index("ix_imagen_publicacion_orden", "publicacion_id", "orden"),)

    identificador: Mapped[int] = mapped_column(primary_key=True)
    publicacion_id: Mapped[int] = mapped_column(
        ForeignKey("publicacion.identificador", ondelete="CASCADE"), nullable=False
    )
    ruta: Mapped[str] = mapped_column(String(500), nullable=False)
    texto_alternativo: Mapped[str | None] = mapped_column(String(200), nullable=True)
    orden: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    principal: Mapped[bool] = mapped_column(Boolean(), nullable=False, default=False)

    publicacion = relationship("Publicacion", back_populates="imagenes")
