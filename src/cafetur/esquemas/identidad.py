"""Contratos de identidad y cuentas de prestador."""

from datetime import datetime

from pydantic import BaseModel, Field


class UsuarioResumen(BaseModel):
    """Datos públicos de un usuario de Cafetur."""

    identificador: int
    identificador_telegram: int
    nombre: str | None = None
    rol: str
    estado: str


class PrestadorResumen(BaseModel):
    """Estado de una cuenta de prestador."""

    identificador: int
    nombre_negocio: str
    municipio_id: int
    municipio: str
    estado: str
    confianza: bool = False
    motivo_rechazo: str | None = None
    creado_en: datetime


class CuentaDetalle(BaseModel):
    """Cuenta del actor con su perfil de prestador y sus capacidades."""

    usuario: UsuarioResumen
    prestador: PrestadorResumen | None = None
    capacidades: list[str] = Field(default_factory=list)


class SolicitudCuenta(BaseModel):
    """Datos que envía un visitante para solicitar una cuenta de prestador."""

    municipio_id: int = Field(gt=0)
    nombre_negocio: str = Field(min_length=3, max_length=160)
