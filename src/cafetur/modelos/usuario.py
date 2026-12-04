"""Modelo de usuario."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, ModeloConFechas

if TYPE_CHECKING:
    from .prestador import Prestador


class Usuario(ModeloConFechas, Base):
    """Persona que interactúa con Cafetur; su identidad proviene de Telegram."""

    __tablename__ = "usuario"
    __table_args__ = (
        Index("ix_usuario_identificador_telegram", "identificador_telegram", unique=True),
    )

    identificador: Mapped[int] = mapped_column(primary_key=True)
    identificador_telegram: Mapped[int] = mapped_column(BigInteger(), nullable=False)
    nombre: Mapped[str | None] = mapped_column(String(120), nullable=True)
    rol: Mapped[str] = mapped_column(String(20), nullable=False, default="visitante")
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="activo")

    prestador: Mapped[Prestador | None] = relationship(back_populates="usuario", uselist=False)
