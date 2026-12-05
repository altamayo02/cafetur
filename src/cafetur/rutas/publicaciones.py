"""Rutas para que el prestador gestione sus publicaciones y el administrador las valide."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..base_datos import obtener_sesion
from ..esquemas.publicaciones import (
    ImagenEntrada,
    MotivoEntrada,
    PublicacionEntrada,
    PublicacionGestionDetalle,
    PublicacionGestionResumen,
)
from ..modelos import Usuario
from ..permisos import PermisoDenegado
from ..servicios import publicaciones
from .dependencias import actor_actual

router = APIRouter(prefix="/api/v1/publicaciones", tags=["publicaciones"])

Sesion = Annotated[AsyncSession, Depends(obtener_sesion)]
DatosInicio = Annotated[str | None, Header(alias="X-Telegram-Init-Data")]


async def _actor(request: Request, sesion: AsyncSession, datos_inicio: str | None) -> Usuario:
    return await actor_actual(request, sesion, datos_inicio)


def _respuesta(error: Exception) -> HTTPException:
    if isinstance(error, PermisoDenegado):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(error))
    if isinstance(error, publicaciones.ErrorConflictoPublicacion):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))
    if isinstance(error, publicaciones.ErrorPublicacion):
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        )
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


@router.post("", response_model=PublicacionGestionDetalle, status_code=status.HTTP_201_CREATED)
async def crear_publicacion(
    datos: PublicacionEntrada,
    request: Request,
    sesion: Sesion,
    x_telegram_init_data: DatosInicio = None,
) -> PublicacionGestionDetalle:
    """Crea una publicación en borrador para el usuario autenticado."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        publicacion = await publicaciones.crear_publicacion(sesion, actor, datos)
    except (PermisoDenegado, publicaciones.ErrorPublicacion) as error:
        raise _respuesta(error) from error
    respuesta = publicaciones.detalle_publicacion(publicacion)
    await sesion.commit()
    return respuesta


@router.get("/propias", response_model=list[PublicacionGestionResumen])
async def listar_propias(
    request: Request,
    sesion: Sesion,
    x_telegram_init_data: DatosInicio = None,
) -> list[PublicacionGestionResumen]:
    """Lista las publicaciones del prestador; el administrador ve todas."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        propias = await publicaciones.listar_propias(sesion, actor)
    except (PermisoDenegado, publicaciones.ErrorPublicacion) as error:
        raise _respuesta(error) from error
    respuesta = [publicaciones.resumir_publicacion(publicacion) for publicacion in propias]
    await sesion.commit()
    return respuesta


@router.get("/propias/{identificador}", response_model=PublicacionGestionDetalle)
async def obtener_propia(
    identificador: int,
    request: Request,
    sesion: Sesion,
    x_telegram_init_data: DatosInicio = None,
) -> PublicacionGestionDetalle:
    """Devuelve una publicación propia con imágenes, contactos e historial."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        publicacion = await publicaciones.obtener_propia(sesion, actor, identificador)
    except (PermisoDenegado, publicaciones.ErrorPublicacion) as error:
        raise _respuesta(error) from error
    respuesta = publicaciones.detalle_publicacion(publicacion)
    await sesion.commit()
    return respuesta


@router.put("/propias/{identificador}", response_model=PublicacionGestionDetalle)
async def editar_publicacion(
    identificador: int,
    datos: PublicacionEntrada,
    request: Request,
    sesion: Sesion,
    x_telegram_init_data: DatosInicio = None,
) -> PublicacionGestionDetalle:
    """Edita una publicación propia; si estaba publicada vuelve a pendiente."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        publicacion = await publicaciones.editar_publicacion(sesion, actor, identificador, datos)
    except (PermisoDenegado, publicaciones.ErrorPublicacion) as error:
        raise _respuesta(error) from error
    respuesta = publicaciones.detalle_publicacion(publicacion)
    await sesion.commit()
    return respuesta


@router.post("/propias/{identificador}/enviar", response_model=PublicacionGestionDetalle)
async def enviar_a_validacion(
    identificador: int,
    request: Request,
    sesion: Sesion,
    x_telegram_init_data: DatosInicio = None,
) -> PublicacionGestionDetalle:
    """Envía un borrador o una publicación rechazada a revisión."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        publicacion = await publicaciones.enviar_a_validacion(sesion, actor, identificador)
    except (PermisoDenegado, publicaciones.ErrorPublicacion) as error:
        raise _respuesta(error) from error
    respuesta = publicaciones.detalle_publicacion(publicacion)
    await sesion.commit()
    return respuesta


@router.post("/propias/{identificador}/imagenes", response_model=PublicacionGestionDetalle)
async def agregar_imagen(
    identificador: int,
    datos: ImagenEntrada,
    request: Request,
    sesion: Sesion,
    x_telegram_init_data: DatosInicio = None,
) -> PublicacionGestionDetalle:
    """Asocia una imagen por dirección web o ruta del almacén de medios."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        publicacion = await publicaciones.agregar_imagen(
            sesion,
            actor,
            identificador,
            datos.ruta,
            datos.texto_alternativo,
            datos.principal,
        )
    except (PermisoDenegado, publicaciones.ErrorPublicacion) as error:
        raise _respuesta(error) from error
    respuesta = publicaciones.detalle_publicacion(publicacion)
    await sesion.commit()
    return respuesta


@router.delete(
    "/propias/{identificador}/imagenes/{imagen_id}",
    response_model=PublicacionGestionDetalle,
)
async def retirar_imagen(
    identificador: int,
    imagen_id: int,
    request: Request,
    sesion: Sesion,
    x_telegram_init_data: DatosInicio = None,
) -> PublicacionGestionDetalle:
    """Retira una imagen de una publicación propia."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        publicacion = await publicaciones.retirar_imagen(sesion, actor, identificador, imagen_id)
    except (PermisoDenegado, publicaciones.ErrorPublicacion) as error:
        raise _respuesta(error) from error
    respuesta = publicaciones.detalle_publicacion(publicacion)
    await sesion.commit()
    return respuesta


@router.get("/pendientes", response_model=list[PublicacionGestionResumen])
async def listar_pendientes(
    request: Request,
    sesion: Sesion,
    x_telegram_init_data: DatosInicio = None,
) -> list[PublicacionGestionResumen]:
    """Lista las publicaciones pendientes; solo para el administrador."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        pendientes = await publicaciones.listar_pendientes(sesion, actor)
    except (PermisoDenegado, publicaciones.ErrorPublicacion) as error:
        raise _respuesta(error) from error
    respuesta = [publicaciones.resumir_publicacion(publicacion) for publicacion in pendientes]
    await sesion.commit()
    return respuesta


@router.post("/{identificador}/aprobar", response_model=PublicacionGestionDetalle)
async def aprobar_publicacion(
    identificador: int,
    request: Request,
    sesion: Sesion,
    x_telegram_init_data: DatosInicio = None,
) -> PublicacionGestionDetalle:
    """Publica una publicación pendiente; solo el administrador."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        publicacion = await publicaciones.aprobar_publicacion(sesion, actor, identificador)
    except (PermisoDenegado, publicaciones.ErrorPublicacion) as error:
        raise _respuesta(error) from error
    respuesta = publicaciones.detalle_publicacion(publicacion)
    await sesion.commit()
    return respuesta


@router.post("/{identificador}/rechazar", response_model=PublicacionGestionDetalle)
async def rechazar_publicacion(
    identificador: int,
    datos: MotivoEntrada,
    request: Request,
    sesion: Sesion,
    x_telegram_init_data: DatosInicio = None,
) -> PublicacionGestionDetalle:
    """Rechaza una publicación pendiente con motivo; solo el administrador."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        publicacion = await publicaciones.rechazar_publicacion(
            sesion, actor, identificador, datos.motivo
        )
    except (PermisoDenegado, publicaciones.ErrorPublicacion) as error:
        raise _respuesta(error) from error
    respuesta = publicaciones.detalle_publicacion(publicacion)
    await sesion.commit()
    return respuesta


@router.post("/{identificador}/archivar", response_model=PublicacionGestionDetalle)
async def archivar_publicacion(
    identificador: int,
    request: Request,
    sesion: Sesion,
    x_telegram_init_data: DatosInicio = None,
) -> PublicacionGestionDetalle:
    """Archiva una publicación publicada; solo el administrador."""
    actor = await _actor(request, sesion, x_telegram_init_data)
    try:
        publicacion = await publicaciones.archivar_publicacion(sesion, actor, identificador)
    except (PermisoDenegado, publicaciones.ErrorPublicacion) as error:
        raise _respuesta(error) from error
    respuesta = publicaciones.detalle_publicacion(publicacion)
    await sesion.commit()
    return respuesta
