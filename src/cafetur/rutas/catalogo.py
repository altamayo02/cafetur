"""Rutas del catálogo público."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ..base_datos import obtener_sesion
from ..esquemas.catalogo import (
    CategoriaResumen,
    EventoResumen,
    MunicipioDetalle,
    MunicipioResumen,
    PublicacionDetalle,
    PublicacionResumen,
)
from ..servicios import catalogo

router = APIRouter(prefix="/api/v1", tags=["catálogo"])

Sesion = Annotated[AsyncSession, Depends(obtener_sesion)]


@router.get("/municipios", response_model=list[MunicipioResumen])
async def listar_municipios(sesion: Sesion):
    """Lista los municipios activos."""
    return await catalogo.listar_municipios(sesion)


@router.get("/municipios/activos", response_model=list[MunicipioResumen])
async def listar_municipios_activos(sesion: Sesion):
    """Lista todos los municipios activos, incluidos los que no tienen publicaciones."""
    return await catalogo.listar_municipios_activos(sesion)


@router.get("/municipios/{identificador}", response_model=MunicipioDetalle)
async def obtener_municipio(identificador: int, sesion: Sesion):
    """Devuelve un municipio con su catálogo."""
    resultado = await catalogo.obtener_municipio(sesion, identificador)
    if resultado is None:
        raise HTTPException(status_code=404, detail="Municipio no encontrado.")
    return resultado


@router.get("/publicaciones", response_model=list[PublicacionResumen])
async def listar_publicaciones(
    sesion: Sesion,
    municipio_id: Annotated[int | None, Query(ge=1)] = None,
    tipo: Annotated[str | None, Query(pattern="^(atractivo|establecimiento|ruta|evento)$")] = None,
    categoria_id: Annotated[int | None, Query(ge=1)] = None,
    limite: Annotated[int, Query(ge=1, le=100)] = 50,
    desplazamiento: Annotated[int, Query(ge=0)] = 0,
):
    """Lista las publicaciones publicadas con filtros opcionales."""
    return await catalogo.listar_publicaciones(
        sesion,
        municipio_id=municipio_id,
        tipo=tipo,
        categoria_id=categoria_id,
        limite=limite,
        desplazamiento=desplazamiento,
    )


@router.get("/publicaciones/{identificador}", response_model=PublicacionDetalle)
async def obtener_publicacion(identificador: int, sesion: Sesion):
    """Devuelve el detalle de una publicación publicada."""
    resultado = await catalogo.obtener_publicacion(sesion, identificador)
    if resultado is None:
        raise HTTPException(status_code=404, detail="Publicación no encontrada.")
    return resultado


@router.get("/eventos", response_model=list[EventoResumen])
async def listar_eventos(
    sesion: Sesion,
    limite: Annotated[int, Query(ge=1, le=100)] = 50,
):
    """Lista los eventos publicados vigentes o futuros."""
    return await catalogo.listar_eventos(sesion, limite=limite)


@router.get("/categorias", response_model=list[CategoriaResumen])
async def listar_categorias(sesion: Sesion):
    """Lista las categorías activas."""
    return await catalogo.listar_categorias(sesion)
