"""Modelo de solicitudes de información y reserva."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, ModeloConFechas

if TYPE_CHECKING:
    from .historial import HistorialEstado
    from .publicacion import Publicacion
    from .usuario import Usuario


class Solicitud(ModeloConFechas, Base):
    """Solicitud enviada por un visitante a una publicación.

    El radicado visible sigue el formato ``CAF-AAAA-NNNNNN``. Las solicitudes
    de reserva guardan la fecha deseada y vencen 48 horas antes de esa fecha.
    """

    __tablename__ = "solicitud"
    __table_args__ = (
        UniqueConstraint("radicado", name="uq_solicitud_radicado"),
        Index("ix_solicitud_publicacion_estado", "publicacion_id", "estado"),
        Index("ix_solicitud_usuario_creado", "usuario_id", "creado_en"),
        Index("ix_solicitud_estado_vence", "estado", "vence_en"),
    )

    identificador: Mapped[int] = mapped_column(primary_key=True)
    publicacion_id: Mapped[int] = mapped_column(
        ForeignKey("publicacion.identificador", ondelete="CASCADE"),
        nullable=False,
    )
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuario.identificador", ondelete="CASCADE"),
        nullable=False,
    )
    tipo: Mapped[str] = mapped_column(String(20), nullable=False, default="informacion")
    radicado: Mapped[str] = mapped_column(String(20), nullable=False)
    fecha_deseada: Mapped[date | None] = mapped_column(Date(), nullable=True)
    cantidad_personas: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    observaciones: Mapped[str | None] = mapped_column(Text(), nullable=True)
    respuesta: Mapped[str | None] = mapped_column(Text(), nullable=True)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="recibida")
    vence_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    publicacion: Mapped[Publicacion] = relationship(back_populates="solicitudes")
    usuario: Mapped[Usuario] = relationship()
    historial: Mapped[list[HistorialEstado]] = relationship(
        back_populates="solicitud",
        cascade="all, delete-orphan",
        order_by="HistorialEstado.identificador",
    )

    @property
    def motivo(self) -> str | None:
        """Motivo del último rechazo o anulación registrado en el historial."""
        for entrada in reversed(self.historial):
            if entrada.estado_nuevo in ("rechazada", "anulada"):
                return entrada.motivo
        return None
