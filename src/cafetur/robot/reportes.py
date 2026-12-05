"""Reporte operativo desde el robot para el administrador."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    User,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..configuracion import Configuracion
from ..esquemas.reportes import ReporteOperativo
from ..permisos import PermisoDenegado
from ..servicios import identidad, reportes
from .miniapp import boton_mini

FabricaSesiones = async_sessionmaker[AsyncSession]
PERIODOS = (7, 30, 90)

ETIQUETAS_ESTADO = {
    "recibida": "Recibida",
    "en_revision": "En revisión",
    "respondida": "Respondida",
    "aceptada": "Aceptada",
    "aceptada_auto": "Aceptada automáticamente",
    "rechazada": "Rechazada",
    "cancelada": "Cancelada",
    "anulada": "Anulada",
    "vencida": "Vencida",
}


def _fecha(valor: date) -> str:
    return valor.strftime("%d/%m/%Y")


def texto_reporte(reporte: ReporteOperativo) -> str:
    """Resume los conteos del reporte."""
    lineas = [
        "📊 <b>Reporte operativo</b>",
        f"Del {_fecha(reporte.desde)} al {_fecha(reporte.hasta)}",
        "",
        f"Publicaciones pendientes: <b>{reporte.publicaciones_pendientes}</b>",
        f"Publicaciones publicadas: <b>{reporte.publicaciones_publicadas}</b>",
        f"Prestadores activos: <b>{reporte.prestadores_activos}</b>",
        f"Solicitudes recibidas: <b>{reporte.solicitudes_recibidas}</b>",
    ]
    if reporte.solicitudes_por_estado:
        lineas.extend(["", "<b>Solicitudes por estado</b>"])
        for estado, total in sorted(reporte.solicitudes_por_estado.items()):
            lineas.append(f"• {ETIQUETAS_ESTADO.get(estado, estado)}: {total}")
    return "\n".join(lineas)


def teclado_reportes(periodo: int, url_publica: str = "") -> InlineKeyboardMarkup:
    """Botones del reporte y acceso a la mini app visual."""
    filas = []
    boton = boton_mini("📊 Reporte visual", url_publica, "reportes.html")
    if boton is not None:
        filas.append([boton])
    for dias in PERIODOS:
        marca = "✅ " if dias == periodo else ""
        filas.append(
            [
                InlineKeyboardButton(
                    text=f"{marca}{dias} días",
                    callback_data=f"reporte:{dias}",
                )
            ]
        )
    filas.append([InlineKeyboardButton(text="🏠 Menú principal", callback_data="menu")])
    return InlineKeyboardMarkup(inline_keyboard=filas)


def crear_router_reportes(
    config: Configuracion,
    fabrica_sesiones: FabricaSesiones,
) -> Router:
    """Crea el router del reporte operativo."""
    router = Router(name="reportes")

    async def _actor(sesion: AsyncSession, telegram: User):
        return await identidad.resolver_usuario(
            sesion,
            telegram.id,
            telegram.full_name,
            config.identificador_administrador,
        )

    async def _mostrar(mensaje: Message, telegram: User, periodo: int) -> None:
        hasta = datetime.now(config.zona).date()
        desde = hasta - timedelta(days=periodo - 1)
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, telegram)
            try:
                reporte = await reportes.generar_reporte(
                    sesion,
                    actor,
                    desde=desde,
                    hasta=hasta,
                )
            except PermisoDenegado:
                await mensaje.answer("Solo el administrador puede consultar reportes.")
                return
            except reportes.ErrorReporte as error:
                await mensaje.answer(str(error))
                return
            await sesion.commit()
        await mensaje.answer(
            texto_reporte(reporte),
            reply_markup=teclado_reportes(periodo, config.url_publica),
        )

    @router.message(Command("reportes"))
    async def comando_reportes(mensaje: Message) -> None:
        """Muestra el reporte de los últimos 30 días."""
        if mensaje.from_user is not None:
            await _mostrar(mensaje, mensaje.from_user, 30)

    @router.callback_query(F.data.startswith("reporte:"))
    async def callback_reporte(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = callback.message if isinstance(callback.message, Message) else None
        try:
            periodo = int((callback.data or "").removeprefix("reporte:"))
        except ValueError:
            return
        if mensaje is not None and periodo in PERIODOS:
            await _mostrar(mensaje, callback.from_user, periodo)

    return router
