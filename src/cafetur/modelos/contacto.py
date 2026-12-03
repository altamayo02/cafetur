"""Modelo de contacto de una publicación."""

from __future__ import annotations

from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class Contacto(Base):
    """Canal de contacto de una publicación."""

    __tablename__ = "contacto"
    __table_args__ = (Index("ix_contacto_publicacion", "publicacion_id"),)

    identificador: Mapped[int] = mapped_column(primary_key=True)
    publicacion_id: Mapped[int] = mapped_column(
        ForeignKey("publicacion.identificador", ondelete="CASCADE"), nullable=False
    )
    tipo: Mapped[str] = mapped_column(String(30), nullable=False)
    valor: Mapped[str] = mapped_column(String(200), nullable=False)

    publicacion = relationship("Publicacion", back_populates="contactos")
