"""Rutas de solicitudes de información y reserva."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..base_datos import obtener_sesion
from ..esquemas.solicitudes import (
    CancelacionEntrada,
    ConteoSolicitudes,
    ModeracionEntrada,
    RespuestaEntrada,
    RespuestaInformacionEntrada,
    SolicitudDetalle,
    SolicitudEntrada,
    SolicitudResumen,
)
from ..modelos import Usuario
from ..permisos import PermisoDenegado
from ..servicios import solicitudes
from .dependencias import actor_actual

router = APIRouter(prefix="/api/v1/solicitudes", tags=["solicitudes"])

Sesion = Annotated[AsyncSession, Depends(obtener_sesion)]
DatosInicio = Annotated[str | None, Header(alias="X-Telegram-Init-Data")]


async def _actor(request: Request, sesion: AsyncSession, datos_inicio: str | None) -> Usuario:
    return await actor_actual(request, sesion, datos_inicio)


def _respuesta(error: Exception) -> HTTPException:
    if isinstance(error, PermisoDenegado):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(error))
    if isinstance(error, solicitudes.ErrorConflictoSolicitud):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))
    if isinstance(error, solicitudes.ErrorSolicitud):
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        )
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


@router.post("", response_model=SolicitudDetalle, status_code=status.HTTP_201_CREATED)
async def crear_solicitud(
    datos: SolicitudEntrada,
    request: Request,
    sesion: Sesion,
    x_telegram_init_data: DatosInicio = None,
) -> SolicitudDetalle:
    """Registra una solicitud y devuelve su radicado."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        solicitud = await solicitudes.crear_solicitud(sesion, actor, datos)
    except (PermisoDenegado, solicitudes.ErrorSolicitud) as error:
        raise _respuesta(error) from error
    respuesta = solicitudes.detalle_solicitud(solicitud, actor)
    await sesion.commit()
    return respuesta


@router.get("/mias", response_model=list[SolicitudResumen])
async def listar_enviadas(
    request: Request,
    sesion: Sesion,
    estado: str | None = None,
    x_telegram_init_data: DatosInicio = None,
) -> list[SolicitudResumen]:
    """Lista las solicitudes enviadas por el usuario autenticado."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        enviadas = await solicitudes.listar_enviadas(sesion, actor, estado)
    except (PermisoDenegado, solicitudes.ErrorSolicitud) as error:
        raise _respuesta(error) from error
    respuesta = [solicitudes.resumir_solicitud(item, actor) for item in enviadas]
    await sesion.commit()
    return respuesta


@router.get("/bandeja", response_model=list[SolicitudResumen])
async def bandeja_prestador(
    request: Request,
    sesion: Sesion,
    estado: str | None = None,
    x_telegram_init_data: DatosInicio = None,
) -> list[SolicitudResumen]:
    """Lista las solicitudes recibidas por las publicaciones del prestador."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        recibidas = await solicitudes.bandeja_prestador(sesion, actor, estado)
    except (PermisoDenegado, solicitudes.ErrorSolicitud) as error:
        raise _respuesta(error) from error
    respuesta = [solicitudes.resumir_solicitud(item, actor) for item in recibidas]
    await sesion.commit()
    return respuesta


@router.get("/todas", response_model=list[SolicitudResumen])
async def listar_todas(
    request: Request,
    sesion: Sesion,
    estado: str | None = None,
    municipio_id: int | None = None,
    desde: date | None = None,
    hasta: date | None = None,
    publicacion_id: int | None = None,
    limite: int = Query(default=100, ge=1, le=200),
    x_telegram_init_data: DatosInicio = None,
) -> list[SolicitudResumen]:
    """Consulta administrativa con filtros de estado, municipio y fechas."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        todas = await solicitudes.listar_todas(
            sesion,
            actor,
            estado=estado,
            municipio_id=municipio_id,
            desde=desde,
            hasta=hasta,
            publicacion_id=publicacion_id,
            limite=limite,
        )
    except (PermisoDenegado, solicitudes.ErrorSolicitud) as error:
        raise _respuesta(error) from error
    respuesta = [solicitudes.resumir_solicitud(item, actor) for item in todas]
    await sesion.commit()
    return respuesta


@router.get("/resumen", response_model=ConteoSolicitudes)
async def resumen(
    request: Request,
    sesion: Sesion,
    x_telegram_init_data: DatosInicio = None,
) -> ConteoSolicitudes:
    """Contadores de solicitudes para el menú del usuario."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    enviadas = await solicitudes.contar_enviadas(sesion, actor)
    abiertas = await solicitudes.contar_abiertas_prestador(sesion, actor)
    moderacion = (
        await solicitudes.contar_autoaceptadas(sesion, actor) if actor.rol == "administrador" else 0
    )
    await sesion.commit()
    return ConteoSolicitudes(
        enviadas=enviadas,
        abiertas=abiertas,
        pendientes_moderacion=moderacion,
    )


@router.get("/{identificador}", response_model=SolicitudDetalle)
async def obtener_solicitud(
    identificador: int,
    request: Request,
    sesion: Sesion,
    x_telegram_init_data: DatosInicio = None,
) -> SolicitudDetalle:
    """Devuelve una solicitud con su historial si el actor tiene acceso."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        solicitud = await solicitudes.obtener_solicitud(sesion, actor, identificador)
    except (PermisoDenegado, solicitudes.ErrorSolicitud) as error:
        raise _respuesta(error) from error
    respuesta = solicitudes.detalle_solicitud(solicitud, actor)
    await sesion.commit()
    return respuesta


@router.post("/{identificador}/cancelar", response_model=SolicitudDetalle)
async def cancelar_solicitud(
    identificador: int,
    datos: CancelacionEntrada,
    request: Request,
    sesion: Sesion,
    x_telegram_init_data: DatosInicio = None,
) -> SolicitudDetalle:
    """Cancela una solicitud propia recibida o en revisión."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        solicitud = await solicitudes.cancelar_solicitud(sesion, actor, identificador, datos.motivo)
    except (PermisoDenegado, solicitudes.ErrorSolicitud) as error:
        raise _respuesta(error) from error
    respuesta = solicitudes.detalle_solicitud(solicitud, actor)
    await sesion.commit()
    return respuesta


@router.post("/{identificador}/tomar", response_model=SolicitudDetalle)
async def tomar_solicitud(
    identificador: int,
    request: Request,
    sesion: Sesion,
    x_telegram_init_data: DatosInicio = None,
) -> SolicitudDetalle:
    """Pone una solicitud recibida en revisión."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        solicitud = await solicitudes.tomar_solicitud(sesion, actor, identificador)
    except (PermisoDenegado, solicitudes.ErrorSolicitud) as error:
        raise _respuesta(error) from error
    respuesta = solicitudes.detalle_solicitud(solicitud, actor)
    await sesion.commit()
    return respuesta


@router.post("/{identificador}/responder", response_model=SolicitudDetalle)
async def responder_solicitud(
    identificador: int,
    datos: RespuestaEntrada,
    request: Request,
    sesion: Sesion,
    x_telegram_init_data: DatosInicio = None,
) -> SolicitudDetalle:
    """Acepta o rechaza una solicitud en revisión."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        solicitud = await solicitudes.responder_solicitud(
            sesion,
            actor,
            identificador,
            datos.aceptar,
            datos.motivo,
        )
    except (PermisoDenegado, solicitudes.ErrorSolicitud) as error:
        raise _respuesta(error) from error
    respuesta = solicitudes.detalle_solicitud(solicitud, actor)
    await sesion.commit()
    return respuesta


@router.post("/{identificador}/responder-informacion", response_model=SolicitudDetalle)
async def responder_informacion(
    identificador: int,
    datos: RespuestaInformacionEntrada,
    request: Request,
    sesion: Sesion,
    x_telegram_init_data: DatosInicio = None,
) -> SolicitudDetalle:
    """Responde con un texto una solicitud de información."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        solicitud = await solicitudes.responder_informacion(
            sesion,
            actor,
            identificador,
            datos.respuesta,
        )
    except (PermisoDenegado, solicitudes.ErrorSolicitud) as error:
        raise _respuesta(error) from error
    respuesta = solicitudes.detalle_solicitud(solicitud, actor)
    await sesion.commit()
    return respuesta


@router.post("/{identificador}/moderar", response_model=SolicitudDetalle)
async def moderar_solicitud(
    identificador: int,
    datos: ModeracionEntrada,
    request: Request,
    sesion: Sesion,
    x_telegram_init_data: DatosInicio = None,
) -> SolicitudDetalle:
    """Confirma o revierte una autoaceptación; solo el administrador."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        solicitud = await solicitudes.moderar_solicitud(
            sesion,
            actor,
            identificador,
            datos.aprobar,
            datos.motivo,
        )
    except (PermisoDenegado, solicitudes.ErrorSolicitud) as error:
        raise _respuesta(error) from error
    respuesta = solicitudes.detalle_solicitud(solicitud, actor)
    await sesion.commit()
    return respuesta
