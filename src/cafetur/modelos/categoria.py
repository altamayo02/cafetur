"""Modelo de categoría."""

from sqlalchemy import Index, String
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, ModeloConFechas


class Categoria(ModeloConFechas, Base):
    """Clasificación temática de las publicaciones."""

    __tablename__ = "categoria"
    __table_args__ = (Index("ix_categoria_nombre_normalizado", "nombre_normalizado", unique=True),)

    identificador: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(80), nullable=False)
    nombre_normalizado: Mapped[str] = mapped_column(String(80), nullable=False)
    tipo: Mapped[str | None] = mapped_column(String(30), nullable=True)
    activo: Mapped[bool] = mapped_column(default=True, nullable=False)
