"""Modelo de municipio."""

from sqlalchemy import Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, ModeloConFechas


class Municipio(ModeloConFechas, Base):
    """Municipio del Eje Cafetero que agrupa publicaciones."""

    __tablename__ = "municipio"
    __table_args__ = (Index("ix_municipio_nombre_normalizado", "nombre_normalizado", unique=True),)

    identificador: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    nombre_normalizado: Mapped[str] = mapped_column(String(120), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text(), nullable=True)
    activo: Mapped[bool] = mapped_column(default=True, nullable=False)
