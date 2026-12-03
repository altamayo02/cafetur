"""Rutas de estado del servicio."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ..base_datos import obtener_sesion
from ..configuracion import obtener_configuracion

router = APIRouter(tags=["salud"])
registro = logging.getLogger(__name__)


@router.get("/")
async def inicio() -> dict[str, str]:
    """Información básica del servicio."""
    config = obtener_configuracion()
    return {
        "nombre": config.nombre_aplicacion,
        "entorno": config.entorno,
        "estado": "ok",
    }


@router.get("/salud")
async def salud(sesion: Annotated[AsyncSession, Depends(obtener_sesion)]):
    """Comprueba el estado del servicio y de la base de datos."""
    try:
        await sesion.execute(text("SELECT 1"))
        estado_base_datos = "ok"
    except Exception:
        registro.exception("Falló la verificación de la base de datos")
        estado_base_datos = "error"

    if estado_base_datos != "ok":
        return JSONResponse(
            status_code=503,
            content={"estado": "degradado", "base_datos": estado_base_datos},
        )

    return {"estado": "ok", "base_datos": estado_base_datos}
