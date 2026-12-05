"""Ruta del reporte operativo para el administrador."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..base_datos import obtener_sesion
from ..esquemas.reportes import ReporteOperativo
from ..modelos import Usuario
from ..permisos import PermisoDenegado
from ..servicios import reportes
from .dependencias import actor_actual

router = APIRouter(prefix="/api/v1/reportes", tags=["reportes"])

Sesion = Annotated[AsyncSession, Depends(obtener_sesion)]
DatosInicio = Annotated[str | None, Header(alias="X-Telegram-Init-Data")]


async def _actor(request: Request, sesion: AsyncSession, datos_inicio: str | None) -> Usuario:
    return await actor_actual(request, sesion, datos_inicio)


@router.get("", response_model=ReporteOperativo)
async def obtener_reporte(
    request: Request,
    sesion: Sesion,
    desde: date | None = None,
    hasta: date | None = None,
    x_telegram_init_data: DatosInicio = None,
) -> ReporteOperativo:
    """Devuelve el resumen operativo; solo el administrador."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        respuesta = await reportes.generar_reporte(sesion, actor, desde, hasta)
    except PermisoDenegado as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(error),
        ) from error
    except reportes.ErrorReporte as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error
    await sesion.commit()
    return respuesta
