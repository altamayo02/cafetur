"""Modelo de avisos pendientes de envío por Telegram."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, ModeloConFechas

if TYPE_CHECKING:
    from .solicitud import Solicitud
    from .usuario import Usuario


class AvisoSalida(ModeloConFechas, Base):
    """Bandeja de salida: un aviso duradero que el trabajador reintenta."""

    __tablename__ = "aviso_salida"
    __table_args__ = (
        Index("ix_aviso_salida_estado_creado", "estado", "creado_en"),
        Index("ix_aviso_salida_usuario", "usuario_id"),
    )

    identificador: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuario.identificador", ondelete="CASCADE"),
        nullable=False,
    )
    solicitud_id: Mapped[int | None] = mapped_column(
        ForeignKey("solicitud.identificador", ondelete="SET NULL"),
        nullable=True,
    )
    texto: Mapped[str] = mapped_column(Text(), nullable=False)
    rol_destino: Mapped[str | None] = mapped_column(String(20), nullable=True)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="pendiente")
    intentos: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    enviado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    usuario: Mapped[Usuario] = relationship()
    solicitud: Mapped[Solicitud | None] = relationship()
