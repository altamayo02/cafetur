"""Rutas de identidad: cuenta propia y solicitud de prestador."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..base_datos import obtener_sesion
from ..esquemas.identidad import CuentaDetalle, PrestadorResumen, SolicitudCuenta
from ..modelos import Usuario
from ..permisos import PermisoDenegado
from ..servicios import identidad
from ..servicios.sesion import ErrorSesion, nombre_de_telegram, validar_datos_inicio

router = APIRouter(prefix="/api/v1", tags=["identidad"])

Sesion = Annotated[AsyncSession, Depends(obtener_sesion)]


async def _actor(request: Request, sesion: AsyncSession, datos_inicio: str | None) -> Usuario:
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


@router.get("/yo", response_model=CuentaDetalle)
async def consultar_cuenta(
    request: Request,
    sesion: Sesion,
    x_telegram_init_data: Annotated[str | None, Header()] = None,
) -> CuentaDetalle:
    """Devuelve la cuenta del usuario autenticado por Telegram."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    await sesion.commit()
    return identidad.resumir_cuenta(actor)


@router.post(
    "/prestadores/solicitud",
    response_model=PrestadorResumen,
    status_code=status.HTTP_201_CREATED,
)
async def solicitar_cuenta(
    datos: SolicitudCuenta,
    request: Request,
    sesion: Sesion,
    x_telegram_init_data: Annotated[str | None, Header()] = None,
) -> PrestadorResumen:
    """Registra la solicitud de cuenta de prestador del usuario autenticado."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        prestador = await identidad.solicitar_cuenta(
            sesion,
            actor,
            datos.municipio_id,
            datos.nombre_negocio,
        )
    except PermisoDenegado as error:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(error)) from error
    except identidad.ErrorValidacion as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error
    except identidad.ErrorConflicto as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error

    await sesion.commit()
    return identidad.resumir_prestador(prestador)
