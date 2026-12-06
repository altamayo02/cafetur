"""Asistente conversacional y contacto con el administrador."""

from __future__ import annotations

import html
import logging

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    User,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..configuracion import Configuracion
from ..esquemas.asistente import LARGO_MAXIMO_RESPUESTA, AccionAsistente
from ..modelos import Usuario
from ..servicios import asistente as servicio_asistente
from ..servicios import avisos, identidad
from . import roles
from .miniapp import boton_mini

registro = logging.getLogger(__name__)

FabricaSesiones = async_sessionmaker[AsyncSession]
MENSAJE_FALLBACK = "El asistente no está disponible en este momento."
LARGO_MINIMO_CONSULTA = 10
LARGO_MAXIMO_CONSULTA = 1000


class EstadosAsistente(StatesGroup):
    """Pasos del contacto con el administrador."""

    esperando_consulta = State()
    esperando_respuesta = State()


def _texto(valor: str | None, limite: int = LARGO_MAXIMO_RESPUESTA) -> str:
    if not valor:
        return ""
    limpio = " ".join(valor.split())
    if len(limpio) > limite:
        limpio = limpio[: limite - 1].rstrip() + "…"
    return html.escape(limpio)


def _puede_contactar(config: Configuracion, rol: str) -> bool:
    return bool(config.identificador_administrador) and rol != "administrador"


def teclado_fallback(config: Configuracion, rol: str) -> InlineKeyboardMarkup:
    """Botones deterministas cuando el asistente no está disponible."""
    filas = [
        [InlineKeyboardButton(text="🏞️ Destinos", callback_data="destinos")],
        [InlineKeyboardButton(text="📅 Agenda", callback_data="agenda")],
    ]
    if _puede_contactar(config, rol):
        filas.append(
            [InlineKeyboardButton(text="📩 Contactar admin", callback_data="asistente:admin")]
        )
    return InlineKeyboardMarkup(inline_keyboard=filas)


def teclado_acciones(
    config: Configuracion,
    acciones: list[AccionAsistente],
    rol: str,
) -> InlineKeyboardMarkup | None:
    """Convierte las acciones validadas en botones con etiquetas del servidor."""
    filas: list[list[InlineKeyboardButton]] = []
    for accion in acciones:
        tipo = accion.tipo
        if tipo == "ver_publicacion" and accion.id is not None:
            filas.append(
                [
                    InlineKeyboardButton(
                        text="📄 Ver ficha",
                        callback_data=f"publicacion:{accion.id}",
                    )
                ]
            )
        elif tipo == "ver_municipio" and accion.id is not None:
            filas.append(
                [
                    InlineKeyboardButton(
                        text="📍 Ver municipio",
                        callback_data=f"municipio:{accion.id}",
                    )
                ]
            )
        elif tipo == "ver_mapa" and accion.id is not None:
            boton = boton_mini(
                "🗺️ Ver mapa",
                config.url_publica,
                f"mapa.html?id={accion.id}",
            )
            if boton is not None:
                filas.append([boton])
        elif tipo == "ver_galeria" and accion.id is not None:
            boton = boton_mini(
                "🖼️ Ver galería",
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
        elif tipo == "contactar_admin" and _puede_contactar(config, rol):
            filas.append(
                [InlineKeyboardButton(text="📩 Contactar admin", callback_data="asistente:admin")]
            )
        elif tipo == "destinos":
            filas.append([InlineKeyboardButton(text="🏞️ Destinos", callback_data="destinos")])
        elif tipo == "agenda":
            filas.append([InlineKeyboardButton(text="📅 Agenda", callback_data="agenda")])
    if not filas:
        return teclado_fallback(config, rol)
    return InlineKeyboardMarkup(inline_keyboard=filas)


def crear_router_asistente(
    config: Configuracion,
    fabrica_sesiones: FabricaSesiones,
    asistente: servicio_asistente.Asistente | None = None,
) -> Router:
    """Crea el router del asistente y del contacto con el administrador."""
    router = Router(name="asistente")
    servicio = asistente or servicio_asistente.Asistente.desde_config(config)

    async def _actor(sesion: AsyncSession, telegram: User) -> Usuario:
        return await identidad.resolver_usuario(
            sesion,
            telegram.id,
            telegram.full_name,
            config.identificador_administrador,
        )

    async def _fallback(mensaje: Message, rol: str) -> None:
        await mensaje.answer(
            MENSAJE_FALLBACK,
            reply_markup=teclado_fallback(config, rol),
        )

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
            actor = await _actor(sesion, mensaje.from_user)
            await sesion.commit()
            rol = roles.rol_visible(config, actor)
            if not servicio.disponible:
                await _fallback(mensaje, rol)
                return
            try:
                respuesta = await servicio.responder(sesion, mensaje.text or "")
            except servicio_asistente.ErrorAsistente as error:
                registro.warning("Asistente sin respuesta: %s", error)
                await _fallback(mensaje, rol)
                return
            teclado = teclado_acciones(config, respuesta.acciones, rol)
        await mensaje.answer(_texto(respuesta.respuesta), reply_markup=teclado)

    @router.callback_query(F.data == "asistente:admin")
    async def iniciar_contacto(callback: CallbackQuery, state: FSMContext) -> None:
        """Pide la consulta que se enviará al administrador."""
        if callback.from_user is None:
            await callback.answer()
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            await sesion.commit()
            rol = roles.rol_visible(config, actor)
        if not _puede_contactar(config, rol):
            await callback.answer(
                "El contacto con el administrador no está disponible.",
                show_alert=True,
            )
            return
        await callback.answer()
        mensaje = callback.message if isinstance(callback.message, Message) else None
        if mensaje is None:
            return
        await state.set_state(EstadosAsistente.esperando_consulta)
        await mensaje.answer(
            "Escribe tu consulta y la enviaré al administrador. "
            "No incluyas datos personales sensibles. Usa /cancelar para salir."
        )

    @router.message(EstadosAsistente.esperando_consulta, F.text)
    async def recibir_consulta(mensaje: Message, state: FSMContext) -> None:
        """Valida la consulta y la encola para el administrador."""
        texto = " ".join((mensaje.text or "").split())
        if len(texto) < LARGO_MINIMO_CONSULTA:
            await mensaje.answer("La consulta es demasiado corta. Escribe al menos 10 caracteres.")
            return
        if len(texto) > LARGO_MAXIMO_CONSULTA:
            await mensaje.answer("La consulta es demasiado larga. Usa máximo 1.000 caracteres.")
            return
        if mensaje.from_user is None:
            return
        if not config.identificador_administrador:
            await state.clear()
            await mensaje.answer("El contacto con el administrador no está disponible.")
            return
        nombre = html.escape(mensaje.from_user.full_name)
        usuario = (
            f"@{html.escape(mensaje.from_user.username)}"
            if mensaje.from_user.username
            else "sin usuario público"
        )
        aviso = (
            "📩 <b>Consulta para el asistente</b>\n"
            f"De: <b>{nombre}</b> ({usuario})\n"
            f"Responde con <code>/responder {mensaje.from_user.id}</code>\n\n"
            f"{html.escape(texto)}"
        )
        async with fabrica_sesiones() as sesion:
            administrador = await identidad.resolver_usuario(
                sesion,
                config.identificador_administrador,
                "Administrador",
                config.identificador_administrador,
            )
            avisos.encolar(
                sesion,
                usuario_id=administrador.identificador,
                texto=aviso,
                rol_destino="administrador",
            )
            await sesion.commit()
        await state.clear()
        await mensaje.answer(
            "Tu consulta fue enviada al administrador. "
            "Te responderá por este chat cuando esté disponible."
        )

    @router.message(Command("responder"))
    async def responder_consulta(mensaje: Message, state: FSMContext) -> None:
        """Permite al administrador responder a la consulta de un usuario."""
        if mensaje.from_user is None:
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, mensaje.from_user)
            await sesion.commit()
            rol = roles.rol_visible(config, actor)
        if rol != "administrador":
            await mensaje.answer("Solo el administrador puede responder consultas.")
            return
        partes = (mensaje.text or "").split(maxsplit=1)
        if len(partes) < 2 or not partes[1].strip().isdigit():
            await mensaje.answer(
                "Uso: /responder <identificador de Telegram>. "
                "El identificador aparece en la consulta recibida."
            )
            return
        telegram_id = int(partes[1].strip())
        async with fabrica_sesiones() as sesion:
            destinatario = await sesion.scalar(
                select(Usuario).where(Usuario.identificador_telegram == telegram_id)
            )
        if destinatario is None:
            await mensaje.answer("No encontré a ese usuario.")
            return
        await state.set_data(
            {
                "usuario_destino": destinatario.identificador,
                "telegram_destino": telegram_id,
            }
        )
        await state.set_state(EstadosAsistente.esperando_respuesta)
        await mensaje.answer(
            f"Escribe la respuesta para el usuario {telegram_id}. Usa /cancelar para salir."
        )

    @router.message(EstadosAsistente.esperando_respuesta, F.text)
    async def recibir_respuesta(mensaje: Message, state: FSMContext) -> None:
        """Encuela la respuesta del administrador para el usuario."""
        datos = await state.get_data()
        usuario_id = datos.get("usuario_destino")
        if not usuario_id:
            await state.clear()
            await mensaje.answer("No hay un destinatario pendiente. Usa /responder de nuevo.")
            return
        texto = " ".join((mensaje.text or "").split())
        if not texto or len(texto) > LARGO_MAXIMO_CONSULTA:
            await mensaje.answer("La respuesta debe tener entre 1 y 1.000 caracteres.")
            return
        async with fabrica_sesiones() as sesion:
            avisos.encolar(
                sesion,
                usuario_id=int(usuario_id),
                texto=f"📩 <b>Respuesta del administrador</b>\n\n{html.escape(texto)}",
            )
            await sesion.commit()
        await state.clear()
        await mensaje.answer("Respuesta enviada al usuario.")

    return router
