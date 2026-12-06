"""Asistente conversacional de Cafetur dentro del robot."""

from __future__ import annotations

import html
import logging

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..configuracion import Configuracion
from ..esquemas.asistente import LARGO_MAXIMO_RESPUESTA, AccionAsistente
from ..servicios import asistente as servicio_asistente
from .miniapp import boton_mini

registro = logging.getLogger(__name__)

FabricaSesiones = async_sessionmaker[AsyncSession]
MENSAJE_FALLBACK = (
    "Ahora mismo no puedo responder esa consulta, pero no te preocupes: "
    "usa los botones para explorar destinos o revisar la agenda. 👇"
)


def _texto(valor: str | None, limite: int = LARGO_MAXIMO_RESPUESTA) -> str:
    if not valor:
        return ""
    limpio = " ".join(valor.split())
    if len(limpio) > limite:
        limpio = limpio[: limite - 1].rstrip() + "…"
    return html.escape(limpio)


def teclado_fallback() -> InlineKeyboardMarkup:
    """Botones deterministas cuando el asistente no está disponible."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🏞️ Destinos", callback_data="destinos")],
            [InlineKeyboardButton(text="📅 Agenda", callback_data="agenda")],
        ]
    )


def teclado_acciones(
    config: Configuracion,
    acciones: list[AccionAsistente],
) -> InlineKeyboardMarkup | None:
    """Convierte las acciones validadas en botones con etiquetas del servidor."""
    filas: list[list[InlineKeyboardButton]] = []
    for accion in acciones:
        tipo = accion.tipo
        if tipo == "ver_publicacion" and accion.id is not None:
            texto = f"📄 {accion.etiqueta}" if accion.etiqueta else "📄 Ver ficha"
            filas.append(
                [
                    InlineKeyboardButton(
                        text=texto,
                        callback_data=f"publicacion:{accion.id}",
                    )
                ]
            )
        elif tipo == "ver_municipio" and accion.id is not None:
            texto = f"📍 {accion.etiqueta}" if accion.etiqueta else "📍 Ver municipio"
            filas.append(
                [
                    InlineKeyboardButton(
                        text=texto,
                        callback_data=f"municipio:{accion.id}",
                    )
                ]
            )
        elif tipo == "ver_mapa" and accion.id is not None:
            texto = f"🗺️ {accion.etiqueta}" if accion.etiqueta else "🗺️ Ver mapa"
            boton = boton_mini(
                texto,
                config.url_publica,
                f"mapa.html?id={accion.id}",
            )
            if boton is not None:
                filas.append([boton])
        elif tipo == "ver_galeria" and accion.id is not None:
            texto = f"🖼️ {accion.etiqueta}" if accion.etiqueta else "🖼️ Ver galería"
            boton = boton_mini(
                texto,
                config.url_publica,
                f"galeria.html?id={accion.id}",
            )
            if boton is not None:
                filas.append([boton])
        elif tipo == "ver_eventos":
            filas.append([InlineKeyboardButton(text="📅 Ver eventos", callback_data="agenda")])
        elif tipo == "mis_solicitudes":
            filas.append(
                [InlineKeyboardButton(text="📨 Mis Solicitudes", callback_data="sol:mias")]
            )
        elif tipo == "solicitar_prestador":
            filas.append(
                [
                    InlineKeyboardButton(
                        text="🏪 Solicitar cuenta",
                        callback_data="prestador:solicitar",
                    )
                ]
            )
        elif tipo == "destinos":
            filas.append([InlineKeyboardButton(text="🏞️ Destinos", callback_data="destinos")])
        elif tipo == "agenda":
            filas.append([InlineKeyboardButton(text="📅 Agenda", callback_data="agenda")])
    if not filas:
        return teclado_fallback()
    return InlineKeyboardMarkup(inline_keyboard=filas)


def crear_router_asistente(
    config: Configuracion,
    fabrica_sesiones: FabricaSesiones,
    asistente: servicio_asistente.Asistente | None = None,
) -> Router:
    """Crea el router del asistente para mensajes libres."""
    router = Router(name="asistente")
    servicio = asistente or servicio_asistente.Asistente.desde_config(config)

    async def _fallback(mensaje: Message) -> None:
        await mensaje.answer(MENSAJE_FALLBACK, reply_markup=teclado_fallback())

    @router.message(
        StateFilter(None),
        F.chat.type == "private",
        F.text,
        ~F.text.startswith("/"),
    )
    async def recibir_texto(mensaje: Message) -> None:
        """Responde un mensaje libre con el asistente."""
        if mensaje.from_user is None:
            return
        if mensaje.bot is not None:
            try:
                await mensaje.bot.send_chat_action(chat_id=mensaje.chat.id, action="typing")
            except Exception:  # pragma: no cover - el aviso es best-effort
                pass
        async with fabrica_sesiones() as sesion:
            if not servicio.disponible:
                await _fallback(mensaje)
                return
            try:
                respuesta = await servicio.responder(sesion, mensaje.text or "")
            except servicio_asistente.ErrorAsistente as error:
                registro.warning("Asistente sin respuesta: %s", error)
                await _fallback(mensaje)
                return
            teclado = teclado_acciones(config, respuesta.acciones)
        await mensaje.answer(_texto(respuesta.respuesta), reply_markup=teclado)

    return router
