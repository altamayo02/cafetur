"""Servicios de consulta del catálogo público."""

from datetime import date
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, with_polymorphic

from ..esquemas.catalogo import (
    CategoriaResumen,
    ContactoResumen,
    EventoResumen,
    ImagenResumen,
    MunicipioDetalle,
    MunicipioResumen,
    PublicacionDetalle,
    PublicacionResumen,
)
from ..modelos import (
    Atractivo,
    Categoria,
    Establecimiento,
    Evento,
    Municipio,
    Publicacion,
    Ruta,
)


def _imagen_principal(publicacion: Publicacion) -> str | None:
    if not publicacion.imagenes:
        return None
    for imagen in publicacion.imagenes:
        if imagen.principal:
            return imagen.ruta
    return publicacion.imagenes[0].ruta


def _resumen(publicacion: Publicacion, nombre_municipio: str) -> PublicacionResumen:
    return PublicacionResumen(
        identificador=publicacion.identificador,
        tipo=publicacion.tipo,
        nombre=publicacion.nombre,
        descripcion=publicacion.descripcion,
        municipio_id=publicacion.municipio_id,
        municipio=nombre_municipio,
        categoria=publicacion.categoria.nombre if publicacion.categoria else None,
        imagen_principal=_imagen_principal(publicacion),
    )


async def listar_municipios(sesion: AsyncSession) -> list[MunicipioResumen]:
    """Lista los municipios activos con su número de publicaciones publicadas."""
    consulta = (
        select(Municipio, func.count(Publicacion.identificador))
        .outerjoin(
            Publicacion,
            (Publicacion.municipio_id == Municipio.identificador)
            & (Publicacion.estado == "publicado"),
        )
        .where(Municipio.activo.is_(True))
        .group_by(Municipio.identificador)
        .having(func.count(Publicacion.identificador) > 0)
        .order_by(Municipio.nombre)
    )
    filas = (await sesion.execute(consulta)).all()
    return [
        MunicipioResumen(
            identificador=municipio.identificador,
            nombre=municipio.nombre,
            descripcion=municipio.descripcion,
            total_publicaciones=total,
        )
        for municipio, total in filas
    ]


async def listar_municipios_activos(sesion: AsyncSession) -> list[MunicipioResumen]:
    """Lista todos los municipios activos, tengan o no publicaciones.

    Se usa en el formulario de publicación; la lista de destinos sigue
    mostrando solo los municipios con publicaciones publicadas.
    """
    consulta = select(Municipio).where(Municipio.activo.is_(True)).order_by(Municipio.nombre)
    municipios = (await sesion.scalars(consulta)).all()
    return [
        MunicipioResumen(
            identificador=municipio.identificador,
            nombre=municipio.nombre,
            descripcion=municipio.descripcion,
            total_publicaciones=0,
        )
        for municipio in municipios
    ]


async def obtener_municipio(sesion: AsyncSession, identificador: int) -> MunicipioDetalle | None:
    """Devuelve un municipio con sus publicaciones agrupadas por tipo."""
    municipio = await sesion.get(Municipio, identificador)
    if municipio is None or not municipio.activo:
        return None

    consulta = (
        select(Publicacion)
        .where(
            Publicacion.municipio_id == identificador,
            Publicacion.estado == "publicado",
        )
        .options(
            selectinload(Publicacion.categoria),
            selectinload(Publicacion.imagenes),
        )
        .order_by(Publicacion.nombre)
    )
    publicaciones = (await sesion.scalars(consulta)).all()

    agrupadas: dict[str, list[PublicacionResumen]] = {
        "atractivo": [],
        "establecimiento": [],
        "ruta": [],
        "evento": [],
    }
    for publicacion in publicaciones:
        agrupadas.setdefault(publicacion.tipo, []).append(_resumen(publicacion, municipio.nombre))

    return MunicipioDetalle(
        identificador=municipio.identificador,
        nombre=municipio.nombre,
        descripcion=municipio.descripcion,
        publicaciones=agrupadas,
    )


async def listar_publicaciones(
    sesion: AsyncSession,
    municipio_id: int | None = None,
    tipo: str | None = None,
    categoria_id: int | None = None,
    limite: int = 50,
    desplazamiento: int = 0,
) -> list[PublicacionResumen]:
    """Lista las publicaciones publicadas con filtros opcionales."""
    consulta = (
        select(Publicacion)
        .join(Publicacion.municipio)
        .where(
            Publicacion.estado == "publicado",
            Municipio.activo.is_(True),
        )
    )

    if municipio_id is not None:
        consulta = consulta.where(Publicacion.municipio_id == municipio_id)
    if tipo is not None:
        consulta = consulta.where(Publicacion.tipo == tipo)
    if categoria_id is not None:
        consulta = consulta.where(Publicacion.categoria_id == categoria_id)

    consulta = (
        consulta.options(
            selectinload(Publicacion.municipio),
            selectinload(Publicacion.categoria),
            selectinload(Publicacion.imagenes),
        )
        .order_by(Publicacion.nombre)
        .limit(limite)
        .offset(desplazamiento)
    )
    publicaciones = (await sesion.scalars(consulta)).all()
    return [_resumen(publicacion, publicacion.municipio.nombre) for publicacion in publicaciones]


async def obtener_publicacion(
    sesion: AsyncSession, identificador: int
) -> PublicacionDetalle | None:
    """Devuelve el detalle completo de una publicación publicada."""
    completa = with_polymorphic(Publicacion, "*")
    consulta = (
        select(completa)
        .where(
            completa.identificador == identificador,
            completa.estado == "publicado",
        )
        .options(
            selectinload(completa.municipio),
            selectinload(completa.categoria),
            selectinload(completa.imagenes),
            selectinload(completa.contactos),
        )
    )
    publicacion = await sesion.scalar(consulta)
    if publicacion is None:
        return None
    if not publicacion.municipio.activo:
        return None

    detalle: dict[str, Any] = {}
    if isinstance(publicacion, Atractivo):
        detalle = {"tipo_atractivo": publicacion.tipo_atractivo}
    elif isinstance(publicacion, Establecimiento):
        detalle = {
            "tipo_establecimiento": publicacion.tipo_establecimiento,
            "horario": publicacion.horario,
            "servicios": publicacion.servicios,
        }
    elif isinstance(publicacion, Ruta):
        detalle = {
            "duracion": publicacion.duracion,
            "dificultad": publicacion.dificultad,
            "precio_referencia": (
                float(publicacion.precio_referencia)
                if publicacion.precio_referencia is not None
                else None
            ),
        }
    elif isinstance(publicacion, Evento):
        detalle = {
            "fecha_inicio": publicacion.fecha_inicio.isoformat(),
            "fecha_fin": (
                publicacion.fecha_fin.isoformat() if publicacion.fecha_fin is not None else None
            ),
            "lugar": publicacion.lugar,
        }

    resumen = _resumen(publicacion, publicacion.municipio.nombre)
    return PublicacionDetalle(
        **resumen.model_dump(),
        prestador_id=publicacion.prestador_id,
        direccion=publicacion.direccion,
        latitud=float(publicacion.latitud) if publicacion.latitud is not None else None,
        longitud=float(publicacion.longitud) if publicacion.longitud is not None else None,
        imagenes=[
            ImagenResumen(
                ruta=imagen.ruta,
                texto_alternativo=imagen.texto_alternativo,
                principal=imagen.principal,
            )
            for imagen in publicacion.imagenes
        ],
        contactos=[
            ContactoResumen(tipo=contacto.tipo, valor=contacto.valor)
            for contacto in publicacion.contactos
        ],
        detalle=detalle,
    )


async def listar_eventos(sesion: AsyncSession, limite: int = 50) -> list[EventoResumen]:
    """Lista los eventos publicados vigentes o futuros."""
    hoy = date.today()
    consulta = (
        select(Evento)
        .join(Evento.municipio)
        .where(
            Evento.estado == "publicado",
            Municipio.activo.is_(True),
            or_(Evento.fecha_fin >= hoy, Evento.fecha_inicio >= hoy),
        )
        .options(
            selectinload(Evento.municipio),
            selectinload(Evento.categoria),
            selectinload(Evento.imagenes),
        )
        .order_by(Evento.fecha_inicio)
        .limit(limite)
    )
    eventos = (await sesion.scalars(consulta)).all()
    return [
        EventoResumen(
            **_resumen(evento, evento.municipio.nombre).model_dump(),
            fecha_inicio=evento.fecha_inicio,
            fecha_fin=evento.fecha_fin,
            lugar=evento.lugar,
        )
        for evento in eventos
    ]


async def listar_categorias(sesion: AsyncSession) -> list[CategoriaResumen]:
    """Lista las categorías activas."""
    consulta = select(Categoria).where(Categoria.activo.is_(True)).order_by(Categoria.nombre)
    categorias = (await sesion.scalars(consulta)).all()
    return [
        CategoriaResumen(
            identificador=categoria.identificador,
            nombre=categoria.nombre,
            tipo=categoria.tipo,
        )
        for categoria in categorias
    ]
