"""Contratos de las solicitudes de información y reserva."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

TipoSolicitud = Literal["informacion", "reserva"]

LARGO_MINIMO_OBSERVACION = 5
LARGO_MAXIMO_OBSERVACION = 1000


class SolicitudEntrada(BaseModel):
    """Datos que envía el visitante para abrir una solicitud."""

    tipo: TipoSolicitud
    publicacion_id: int = Field(gt=0)
    observaciones: str | None = Field(default=None, max_length=LARGO_MAXIMO_OBSERVACION)
    fecha_deseada: date | None = None
    cantidad_personas: int | None = Field(default=None, gt=0, le=100)

    @model_validator(mode="after")
    def validar_reserva(self) -> "SolicitudEntrada":
        """Una reserva exige fecha y cantidad; una información no las usa."""
        if self.tipo == "reserva":
            if self.fecha_deseada is None:
                raise ValueError("La reserva necesita una fecha deseada.")
            if self.cantidad_personas is None:
                raise ValueError("La reserva necesita la cantidad de personas.")
        else:
            self.fecha_deseada = None
            self.cantidad_personas = None
        return self


class RespuestaEntrada(BaseModel):
    """Decisión del prestador sobre una solicitud de reserva."""

    aceptar: bool
    motivo: str | None = Field(default=None, max_length=300)


class RespuestaInformacionEntrada(BaseModel):
    """Respuesta escrita del prestador a una solicitud de información."""

    respuesta: str = Field(
        min_length=LARGO_MINIMO_OBSERVACION,
        max_length=LARGO_MAXIMO_OBSERVACION,
    )


class ModeracionEntrada(BaseModel):
    """Decisión del administrador sobre una solicitud autoaceptada."""

    aprobar: bool
    motivo: str | None = Field(default=None, max_length=300)


class CancelacionEntrada(BaseModel):
    """Motivo opcional con el que el visitante cancela su solicitud."""

    motivo: str | None = Field(default=None, max_length=300)


class HistorialSolicitud(BaseModel):
    """Una transición del historial de la solicitud."""

    estado_anterior: str | None = None
    estado_nuevo: str
    motivo: str | None = None
    responsable: str | None = None
    creado_en: datetime


class SolicitudResumen(BaseModel):
    """Ficha breve de una solicitud para bandejas y listados."""

    identificador: int
    radicado: str
    tipo: str
    estado: str
    publicacion_id: int
    publicacion: str
    publicacion_tipo: str
    municipio_id: int
    municipio: str
    prestador_id: int | None = None
    prestador: str | None = None
    solicitante_id: int
    solicitante: str | None = None
    fecha_deseada: date | None = None
    cantidad_personas: int | None = None
    observaciones: str | None = None
    respuesta: str | None = None
    vence_en: datetime | None = None
    motivo: str | None = None
    creado_en: datetime
    actualizado_en: datetime
    puede_cancelar: bool = False
    puede_tomar: bool = False
    puede_responder: bool = False
    puede_moderar: bool = False


class SolicitudDetalle(SolicitudResumen):
    """Solicitud completa con su historial de estados."""

    historial: list[HistorialSolicitud] = Field(default_factory=list)


class ConteoSolicitudes(BaseModel):
    """Contadores que alimentan el menú y las bandejas."""

    enviadas: int = 0
    abiertas: int = 0
    pendientes_moderacion: int = 0
