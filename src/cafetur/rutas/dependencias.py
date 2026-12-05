"""Dependencias compartidas por las rutas de la interfaz de programación."""

from fastapi import HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..modelos import Usuario
from ..servicios import identidad
from ..servicios.sesion import ErrorSesion, nombre_de_telegram, validar_datos_inicio


async def actor_actual(
    request: Request,
    sesion: AsyncSession,
    datos_inicio: str | None,
) -> Usuario:
    """Resuelve el usuario a partir de los datos firmados de Telegram."""
    config = request.app.state.configuracion
    try:
        telegram = validar_datos_inicio(datos_inicio, config.token_telegram)
    except ErrorSesion as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(error),
        ) from error

    return await identidad.resolver_usuario(
        sesion,
        telegram["id"],
        nombre_de_telegram(telegram),
        config.identificador_administrador,
    )
