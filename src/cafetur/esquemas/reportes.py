"""Contrato del reporte operativo para el administrador."""

from datetime import date

from pydantic import BaseModel, Field


class ReporteOperativo(BaseModel):
    """Resumen de la operación en un rango de fechas."""

    desde: date
    hasta: date
    publicaciones_pendientes: int = 0
    publicaciones_publicadas: int = 0
    prestadores_activos: int = 0
    solicitudes_recibidas: int = 0
    solicitudes_por_estado: dict[str, int] = Field(default_factory=dict)
