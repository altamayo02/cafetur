"""Reportes operativos agregados por rango de fechas."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..configuracion import obtener_configuracion
from ..esquemas.reportes import ReporteOperativo
from ..modelos import Prestador, Publicacion, Solicitud, Usuario
from ..permisos import exigir

DIAS_POR_DEFECTO = 30
MAXIMO_DIAS = 366


class ErrorReporte(Exception):
    """El rango solicitado no es válido."""


def _hoy() -> date:
    return datetime.now(obtener_configuracion().zona).date()


async def generar_reporte(
    sesion: AsyncSession,
    actor: Usuario,
    desde: date | None = None,
    hasta: date | None = None,
) -> ReporteOperativo:
    """Genera el resumen operativo para el administrador.

    Las publicaciones y los prestadores son conteos actuales; las solicitudes
    se cuentan por su fecha de creación dentro del rango indicado.
    """
    exigir(actor.rol, "consultar_reportes")
    fecha_final = hasta or _hoy()
    fecha_inicial = desde or fecha_final - timedelta(days=DIAS_POR_DEFECTO - 1)
    if fecha_inicial > fecha_final:
        raise ErrorReporte("La fecha inicial no puede ser posterior a la fecha final.")
    if (fecha_final - fecha_inicial).days > MAXIMO_DIAS:
        raise ErrorReporte(f"El rango no puede superar {MAXIMO_DIAS} días.")

    zona = obtener_configuracion().zona
    inicio = datetime.combine(fecha_inicial, time.min, tzinfo=zona)
    fin = datetime.combine(fecha_final, time.max, tzinfo=zona)

    pendientes = await sesion.scalar(
        select(func.count()).select_from(Publicacion).where(Publicacion.estado == "pendiente")
    )
    publicadas = await sesion.scalar(
        select(func.count()).select_from(Publicacion).where(Publicacion.estado == "publicado")
    )
    prestadores = await sesion.scalar(
        select(func.count())
        .select_from(Prestador)
        .join(Prestador.usuario)
        .where(
            Prestador.estado == "aprobado",
            Usuario.estado == "activo",
        )
    )
    recibidas = await sesion.scalar(
        select(func.count())
        .select_from(Solicitud)
        .where(Solicitud.creado_en >= inicio, Solicitud.creado_en <= fin)
    )
    filas = (
        await sesion.execute(
            select(Solicitud.estado, func.count())
            .where(Solicitud.creado_en >= inicio, Solicitud.creado_en <= fin)
            .group_by(Solicitud.estado)
            .order_by(Solicitud.estado)
        )
    ).all()

    return ReporteOperativo(
        desde=fecha_inicial,
        hasta=fecha_final,
        publicaciones_pendientes=pendientes or 0,
        publicaciones_publicadas=publicadas or 0,
        prestadores_activos=prestadores or 0,
        solicitudes_recibidas=recibidas or 0,
        solicitudes_por_estado={estado: total for estado, total in filas},
    )
