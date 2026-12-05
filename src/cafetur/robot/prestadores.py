"""Solicitud de cuenta de prestador y revisión por el administrador."""

import html
import logging

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    User,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..configuracion import Configuracion
from ..modelos import Municipio, Prestador, Usuario
from ..permisos import PermisoDenegado
from ..servicios import identidad
from . import roles
from .avisos import enviar_aviso
from .comandos import actualizar_comandos

registro = logging.getLogger(__name__)

FabricaSesiones = async_sessionmaker[AsyncSession]
LIMITE_MUNICIPIOS = 20


class EstadosPrestador(StatesGroup):
    """Pasos conversacionales de la solicitud y del rechazo."""

    nombre_negocio = State()
    motivo_rechazo = State()


def _texto(valor: str | None, limite: int = 300) -> str:
    if not valor:
        return ""
    limpio = valor.strip()
    if len(limpio) > limite:
        limpio = limpio[: limite - 1].rstrip() + "…"
    return html.escape(limpio)


def _etiqueta(valor: str | None, limite: int = 60) -> str:
    if not valor:
        return ""
    limpio = " ".join(valor.split())
    if len(limpio) > limite:
        limpio = limpio[: limite - 1].rstrip() + "…"
    return limpio


def _entero(datos: str | None, prefijo: str) -> int | None:
    if not datos or not datos.startswith(prefijo):
        return None
    try:
        return int(datos[len(prefijo) :])
    except ValueError:
        return None


def _destino(evento: Message | CallbackQuery) -> Message | None:
    if isinstance(evento, CallbackQuery):
        return evento.message if isinstance(evento.message, Message) else None
    return evento


def teclado_municipios(municipios: list[Municipio]) -> InlineKeyboardMarkup:
    """Botones con los municipios donde se puede registrar el negocio."""
    filas = [
        [
            InlineKeyboardButton(
                text=_etiqueta(municipio.nombre),
                callback_data=f"prestador:municipio:{municipio.identificador}",
            )
        ]
        for municipio in municipios[:LIMITE_MUNICIPIOS]
    ]
    filas.append([InlineKeyboardButton(text="🏠 Menú principal", callback_data="menu")])
    return InlineKeyboardMarkup(inline_keyboard=filas)


def texto_pedir_nombre(municipio: str) -> str:
    """Pide el nombre del negocio después de elegir el municipio."""
    return (
        f"Municipio: <b>{_texto(municipio)}</b>\n\n"
        "Escribe el nombre del negocio tal como quieres que aparezca en el catálogo.\n"
        "Usa /cancelar para desistir."
    )


def texto_solicitud_registrada(prestador: Prestador) -> str:
    """Confirma al solicitante que la solicitud quedó en revisión."""
    return (
        "✅ <b>Solicitud enviada</b>\n\n"
        f"Negocio: <b>{_texto(prestador.nombre_negocio)}</b>\n"
        f"Municipio: {_texto(prestador.municipio.nombre)}\n\n"
        "Quedó en revisión. Te avisaremos por aquí cuando el administrador la revise."
    )


def texto_aviso_solicitud(prestador: Prestador) -> str:
    """Mensaje que recibe el administrador con la solicitud."""
    return (
        "🛡️ <b>Nueva solicitud de prestador</b>\n\n"
        f"Negocio: <b>{_texto(prestador.nombre_negocio)}</b>\n"
        f"Municipio: {_texto(prestador.municipio.nombre)}\n"
        f"Solicitante: {_texto(prestador.usuario.nombre) or 'Sin nombre'} "
        f"(<code>{prestador.usuario.identificador_telegram}</code>)"
    )


def texto_detalle_solicitud(prestador: Prestador) -> str:
    """Ficha de una solicitud concreta durante la revisión."""
    return (
        "🛡️ <b>Solicitud de prestador</b>\n\n"
        f"Negocio: <b>{_texto(prestador.nombre_negocio)}</b>\n"
        f"Municipio: {_texto(prestador.municipio.nombre)}\n"
        f"Solicitante: {_texto(prestador.usuario.nombre) or 'Sin nombre'} "
        f"(<code>{prestador.usuario.identificador_telegram}</code>)\n\n"
        "¿Apruebas o rechazas esta solicitud?"
    )


def teclado_decision(prestador: Prestador) -> InlineKeyboardMarkup:
    """Botones de aprobar y rechazar una solicitud concreta."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Aprobar",
                    callback_data=f"admin:aprobar:{prestador.identificador}",
                ),
                InlineKeyboardButton(
                    text="❌ Rechazar",
                    callback_data=f"admin:rechazar:{prestador.identificador}",
                ),
            ]
        ]
    )


def texto_aprobada(prestador: Prestador) -> str:
    """Aviso al solicitante cuando su cuenta es aprobada."""
    return (
        "🎉 <b>¡Tu cuenta de prestador fue aprobada!</b>\n\n"
        f"Negocio: <b>{_texto(prestador.nombre_negocio)}</b>\n"
        f"Municipio: {_texto(prestador.municipio.nombre)}\n\n"
        "Ya tienes el rol de prestador. Usa /inicio para ver tu menú actualizado."
    )


def texto_rechazada(prestador: Prestador) -> str:
    """Aviso al solicitante cuando su cuenta es rechazada."""
    return (
        "❌ <b>Tu solicitud fue rechazada</b>\n\n"
        f"Negocio: <b>{_texto(prestador.nombre_negocio)}</b>\n"
        f"Motivo: {_texto(prestador.motivo_rechazo)}\n\n"
        "Corrige los datos y vuelve a intentarlo con /prestador."
    )


def texto_pendientes(prestadores: list[Prestador]) -> str:
    """Introducción de la bandeja de solicitudes."""
    if not prestadores:
        return "No hay solicitudes pendientes."
    return (
        "🛡️ <b>Solicitudes pendientes</b>\n\n"
        f"Hay {len(prestadores)} solicitudes en revisión. "
        "Elige una para aprobarla o rechazarla."
    )


def teclado_pendientes(prestadores: list[Prestador]) -> InlineKeyboardMarkup:
    """Una entrada por solicitud y el botón de menú."""
    filas = [
        [
            InlineKeyboardButton(
                text=_etiqueta(prestador.nombre_negocio, 50),
                callback_data=f"admin:revisar:{prestador.identificador}",
            )
        ]
        for prestador in prestadores[:20]
    ]
    filas.append([InlineKeyboardButton(text="🏠 Menú principal", callback_data="menu")])
    return InlineKeyboardMarkup(inline_keyboard=filas)


def crear_router_prestadores(
    config: Configuracion,
    fabrica_sesiones: FabricaSesiones,
) -> Router:
    """Crea el router de solicitudes de prestador y su aprobación."""
    router = Router(name="prestadores")

    async def _actor(sesion: AsyncSession, telegram: User) -> Usuario:
        return await identidad.resolver_usuario(
            sesion,
            telegram.id,
            telegram.full_name,
            config.identificador_administrador,
        )

    async def _avisar_admin(bot, prestador: Prestador) -> None:
        if config.identificador_administrador <= 0:
            registro.warning(
                "No hay administrador configurado; la solicitud %s no se notificó.",
                prestador.identificador,
            )
            return
        await enviar_aviso(
            bot,
            config.identificador_administrador,
            texto_aviso_solicitud(prestador),
            teclado_decision(prestador),
        )

    async def _iniciar_solicitud(mensaje: Message, telegram: User) -> None:
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, telegram)
            await sesion.commit()
            if roles.rol_visible(config, actor) != "visitante":
                await mensaje.answer(
                    "Cambia al rol visitante con /rol para solicitar una cuenta de prestador."
                )
                return
            prestador = actor.prestador
            if prestador is not None and prestador.estado == "aprobado":
                await mensaje.answer("Tu cuenta de prestador ya está aprobada.")
                return
            if prestador is not None and prestador.estado == "pendiente":
                await mensaje.answer("Tu solicitud ya está en revisión.")
                return
            municipios = await identidad.listar_municipios_activos(sesion)

        if not municipios:
            await mensaje.answer("No hay municipios disponibles para registrar negocios.")
            return
        await mensaje.answer(
            "🏪 <b>Cuenta de prestador</b>\n\n¿En qué municipio operará tu negocio?",
            reply_markup=teclado_municipios(municipios),
        )

    @router.message(Command("prestador"))
    async def comando_prestador(mensaje: Message) -> None:
        """Inicia la solicitud de cuenta de prestador."""
        if mensaje.from_user is not None:
            await _iniciar_solicitud(mensaje, mensaje.from_user)

    @router.message(Command("cancelar"))
    async def cancelar(mensaje: Message, state: FSMContext) -> None:
        """Cancela un paso conversacional en curso."""
        datos = await state.get_data()
        await state.clear()
        if not datos:
            await mensaje.answer("No hay ninguna solicitud en curso.")
            return
        await mensaje.answer("Solicitud cancelada. No se guardó ningún cambio.")

    @router.message(Command("pendientes"))
    async def comando_pendientes(mensaje: Message) -> None:
        """Lista las solicitudes pendientes; solo para el administrador."""
        if mensaje.from_user is None:
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, mensaje.from_user)
            if roles.rol_visible(config, actor) != "administrador":
                await mensaje.answer(
                    "Cambia al rol administrador con /rol para revisar solicitudes."
                )
                return
            try:
                pendientes = await identidad.listar_pendientes(sesion, actor)
            except PermisoDenegado:
                registro.warning(
                    "Intento denegado de ver pendientes: %s",
                    mensaje.from_user.id,
                )
                await mensaje.answer("Solo el administrador puede revisar solicitudes.")
                return
            await sesion.commit()
            texto = texto_pendientes(pendientes)
            teclado = teclado_pendientes(pendientes) if pendientes else None

        await mensaje.answer(texto, reply_markup=teclado)

    @router.callback_query(F.data == "prestador:solicitar")
    async def callback_solicitar(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        if mensaje is not None:
            await _iniciar_solicitud(mensaje, callback.from_user)

    @router.callback_query(F.data.startswith("prestador:municipio:"))
    async def callback_municipio(callback: CallbackQuery, state: FSMContext) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        identificador = _entero(callback.data, "prestador:municipio:")
        if mensaje is None or identificador is None:
            return

        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            await sesion.commit()
            if roles.rol_visible(config, actor) != "visitante":
                await mensaje.answer(
                    "Cambia al rol visitante con /rol para solicitar una cuenta de prestador."
                )
                return
            municipio = await sesion.get(Municipio, identificador)
            if municipio is None or not municipio.activo:
                await mensaje.answer("Ese municipio no está disponible.")
                return
            nombre = municipio.nombre

        await state.set_state(EstadosPrestador.nombre_negocio)
        await state.set_data({"municipio_id": identificador})
        await mensaje.answer(texto_pedir_nombre(nombre))

    @router.callback_query(F.data == "prestador:pendientes")
    async def callback_pendientes(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        if mensaje is None:
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            if roles.rol_visible(config, actor) != "administrador":
                await mensaje.answer(
                    "Cambia al rol administrador con /rol para revisar solicitudes."
                )
                return
            try:
                pendientes = await identidad.listar_pendientes(sesion, actor)
            except PermisoDenegado:
                registro.warning(
                    "Intento denegado de ver pendientes: %s",
                    callback.from_user.id,
                )
                await mensaje.answer("Solo el administrador puede revisar solicitudes.")
                return
            await sesion.commit()
            texto = texto_pendientes(pendientes)
            teclado = teclado_pendientes(pendientes) if pendientes else None

        await mensaje.answer(texto, reply_markup=teclado)

    @router.callback_query(F.data.startswith("admin:revisar:"))
    async def callback_revisar(callback: CallbackQuery) -> None:
        mensaje = _destino(callback)
        identificador = _entero(callback.data, "admin:revisar:")
        if mensaje is None or identificador is None:
            await callback.answer()
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            if roles.rol_visible(config, actor) != "administrador":
                await callback.answer(
                    "Cambia al rol administrador con /rol para revisar.",
                    show_alert=True,
                )
                return
            try:
                prestador = await identidad.obtener_solicitud(sesion, identificador, actor)
            except PermisoDenegado:
                registro.warning(
                    "Intento denegado de revisar la solicitud %s: %s",
                    identificador,
                    callback.from_user.id,
                )
                await mensaje.answer("Solo el administrador puede revisar solicitudes.")
                return
            except identidad.ErrorIdentidad as error:
                await mensaje.answer(str(error))
                return
            await sesion.commit()
            await callback.answer()
            await mensaje.answer(
                texto_detalle_solicitud(prestador),
                reply_markup=teclado_decision(prestador),
            )

    @router.callback_query(F.data.startswith("admin:aprobar:"))
    async def callback_aprobar(callback: CallbackQuery) -> None:
        identificador = _entero(callback.data, "admin:aprobar:")
        if identificador is None:
            await callback.answer()
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            if roles.rol_visible(config, actor) != "administrador":
                await callback.answer(
                    "Cambia al rol administrador con /rol para aprobar.",
                    show_alert=True,
                )
                return
            try:
                prestador = await identidad.aprobar_prestador(sesion, identificador, actor)
            except PermisoDenegado:
                registro.warning(
                    "Intento denegado de aprobar la solicitud %s: %s",
                    identificador,
                    callback.from_user.id,
                )
                await callback.answer("Solo el administrador puede aprobar.", show_alert=True)
                return
            except identidad.ErrorIdentidad as error:
                await callback.answer(str(error), show_alert=True)
                return
            await sesion.commit()
            texto = texto_detalle_solicitud(prestador)
            destinatario = prestador.usuario.identificador_telegram
            aviso = texto_aprobada(prestador)

        await callback.answer("Solicitud aprobada")
        if isinstance(callback.message, Message):
            try:
                await callback.message.edit_text(
                    f"{texto}\n\n✅ <b>Aprobada</b>",
                    reply_markup=None,
                )
            except TelegramBadRequest:
                registro.debug("No se pudo editar el mensaje de la solicitud aprobada.")
        await enviar_aviso(callback.bot, destinatario, aviso)
        await actualizar_comandos(callback.bot, destinatario, "prestador")

    @router.callback_query(F.data.startswith("admin:rechazar:"))
    async def callback_rechazar(callback: CallbackQuery, state: FSMContext) -> None:
        mensaje = _destino(callback)
        identificador = _entero(callback.data, "admin:rechazar:")
        if mensaje is None or identificador is None:
            await callback.answer()
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            if roles.rol_visible(config, actor) != "administrador":
                await callback.answer(
                    "Cambia al rol administrador con /rol para rechazar.",
                    show_alert=True,
                )
                return
            try:
                prestador = await identidad.obtener_solicitud(sesion, identificador, actor)
            except PermisoDenegado:
                registro.warning(
                    "Intento denegado de rechazar la solicitud %s: %s",
                    identificador,
                    callback.from_user.id,
                )
                await mensaje.answer("Solo el administrador puede rechazar solicitudes.")
                return
            except identidad.ErrorIdentidad as error:
                await mensaje.answer(str(error))
                return
            await sesion.commit()
            nombre = _texto(prestador.nombre_negocio)

        await callback.answer()
        await state.set_state(EstadosPrestador.motivo_rechazo)
        await state.set_data({"prestador_id": identificador})
        await mensaje.answer(
            f"Escribe el motivo del rechazo de <b>{nombre}</b>.\n"
            "Se enviará al solicitante. Usa /cancelar para desistir."
        )

    @router.message(EstadosPrestador.nombre_negocio)
    async def recibir_nombre(mensaje: Message, state: FSMContext) -> None:
        if mensaje.from_user is None:
            return
        datos = await state.get_data()
        municipio_id = datos.get("municipio_id")
        if not isinstance(municipio_id, int):
            await state.clear()
            await mensaje.answer("La solicitud se interrumpió. Vuelve a empezar con /prestador.")
            return

        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, mensaje.from_user)
            if roles.rol_visible(config, actor) != "visitante":
                await mensaje.answer(
                    "Cambia al rol visitante con /rol para solicitar una cuenta de prestador."
                )
                return
            try:
                prestador = await identidad.solicitar_cuenta(
                    sesion,
                    actor,
                    municipio_id,
                    mensaje.text or "",
                )
            except PermisoDenegado as error:
                await mensaje.answer(str(error))
                return
            except identidad.ErrorIdentidad as error:
                await mensaje.answer(str(error))
                return
            await sesion.commit()

        await state.clear()
        await mensaje.answer(texto_solicitud_registrada(prestador))
        await _avisar_admin(mensaje.bot, prestador)

    @router.message(EstadosPrestador.motivo_rechazo)
    async def recibir_motivo(mensaje: Message, state: FSMContext) -> None:
        if mensaje.from_user is None:
            return
        datos = await state.get_data()
        prestador_id = datos.get("prestador_id")
        if not isinstance(prestador_id, int):
            await state.clear()
            await mensaje.answer("La revisión se interrumpió. Abre /pendientes de nuevo.")
            return

        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, mensaje.from_user)
            if roles.rol_visible(config, actor) != "administrador":
                await mensaje.answer(
                    "Cambia al rol administrador con /rol para rechazar solicitudes."
                )
                return
            try:
                prestador = await identidad.rechazar_prestador(
                    sesion,
                    prestador_id,
                    mensaje.text or "",
                    actor,
                )
            except PermisoDenegado as error:
                await mensaje.answer(str(error))
                return
            except identidad.ErrorIdentidad as error:
                await mensaje.answer(str(error))
                return
            await sesion.commit()
            nombre = _texto(prestador.nombre_negocio)
            destinatario = prestador.usuario.identificador_telegram
            aviso = texto_rechazada(prestador)

        await state.clear()
        await mensaje.answer(f"Rechazo registrado para <b>{nombre}</b>. Se avisó al solicitante.")
        await enviar_aviso(mensaje.bot, destinatario, aviso)

    return router
