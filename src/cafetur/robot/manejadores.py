"""Comandos generales, menú principal y cuenta del usuario en el robot."""

import html

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    User,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..configuracion import Configuracion
from ..modelos import Usuario
from ..servicios import identidad
from ..servicios import publicaciones as servicio_publicaciones
from ..servicios import solicitudes as servicio_solicitudes
from .comandos import sincronizar_comandos

FabricaSesiones = async_sessionmaker[AsyncSession]

ETIQUETAS_ROL = {
    "visitante": "Visitante",
    "prestador": "Prestador",
    "administrador": "Administrador",
}

ETIQUETAS_ESTADO = {
    "pendiente": "En revisión",
    "aprobado": "Aprobada",
    "rechazado": "Rechazada",
}


def _texto(valor: str | None) -> str:
    return html.escape(valor) if valor else ""


def puede_solicitar_cuenta(usuario: Usuario) -> bool:
    """La solicitud solo la hace quien no tiene una cuenta vigente."""
    if usuario.rol not in ("visitante", "administrador"):
        return False
    return usuario.prestador is None or usuario.prestador.estado == "rechazado"


def teclado_principal(
    usuario: Usuario,
    pendientes: int = 0,
    publicaciones_pendientes: int = 0,
    solicitudes_abiertas: int = 0,
    autoaceptadas: int = 0,
) -> InlineKeyboardMarkup:
    """Teclado del menú principal según el rol del usuario."""
    filas = [
        [InlineKeyboardButton(text="🏞️ Destinos", callback_data="destinos")],
        [InlineKeyboardButton(text="📅 Agenda de eventos", callback_data="agenda")],
        [InlineKeyboardButton(text="📨 Mis solicitudes", callback_data="sol:mias")],
    ]
    if puede_solicitar_cuenta(usuario):
        filas.append(
            [
                InlineKeyboardButton(
                    text="🏪 Quiero ser prestador",
                    callback_data="prestador:solicitar",
                )
            ]
        )
    if usuario.rol in ("prestador", "administrador"):
        filas.append(
            [InlineKeyboardButton(text="🏷️ Mis publicaciones", callback_data="publicaciones:lista")]
        )
    if usuario.prestador is not None and usuario.rol in ("prestador", "administrador"):
        etiqueta_bandeja = "📥 Bandeja de solicitudes"
        if solicitudes_abiertas:
            etiqueta_bandeja += f" ({solicitudes_abiertas})"
        filas.append([InlineKeyboardButton(text=etiqueta_bandeja, callback_data="sol:bandeja")])
    filas.append([InlineKeyboardButton(text="👤 Mi cuenta", callback_data="cuenta")])
    if usuario.rol == "administrador":
        etiqueta = "🛡️ Solicitudes pendientes"
        if pendientes:
            etiqueta += f" ({pendientes})"
        filas.append([InlineKeyboardButton(text=etiqueta, callback_data="prestador:pendientes")])
        etiqueta_publicaciones = "🛡️ Publicaciones pendientes"
        if publicaciones_pendientes:
            etiqueta_publicaciones += f" ({publicaciones_pendientes})"
        filas.append(
            [
                InlineKeyboardButton(
                    text=etiqueta_publicaciones,
                    callback_data="publicaciones:pendientes",
                )
            ]
        )
        etiqueta_auto = "🛡️ Solicitudes autoaceptadas"
        if autoaceptadas:
            etiqueta_auto += f" ({autoaceptadas})"
        filas.append([InlineKeyboardButton(text=etiqueta_auto, callback_data="sol:auto")])
        filas.append(
            [InlineKeyboardButton(text="📋 Todas las solicitudes", callback_data="sol:todas")]
        )
    return InlineKeyboardMarkup(inline_keyboard=filas)


def texto_bienvenida(usuario: Usuario) -> str:
    """Mensaje de bienvenida con el nombre del usuario."""
    saludo = f"¡Bienvenido a Cafetur, <b>{_texto(usuario.nombre)}</b>!"
    if not usuario.nombre:
        saludo = "¡Bienvenido a Cafetur!"
    return (
        f"{saludo}\n\n"
        "Descubre destinos, atractivos, establecimientos, rutas y eventos "
        "de Manizales y los municipios del Eje Cafetero.\n\n"
        "Usa /ayuda para ver los comandos disponibles."
    )


def texto_cuenta(usuario: Usuario) -> str:
    """Ficha de la cuenta: rol, identificador y estado de prestador."""
    lineas = [
        "<b>👤 Mi cuenta</b>",
        "",
        f"Nombre: {_texto(usuario.nombre) or 'Sin nombre'}",
        f"Identificador de Telegram: <code>{usuario.identificador_telegram}</code>",
        f"Rol: {ETIQUETAS_ROL.get(usuario.rol, usuario.rol)}",
    ]

    prestador = usuario.prestador
    if prestador is None:
        lineas.append("Cuenta de prestador: sin solicitudes.")
        if puede_solicitar_cuenta(usuario):
            lineas.append("Usa /prestador para solicitar una cuenta.")
    else:
        estado = ETIQUETAS_ESTADO.get(prestador.estado, prestador.estado)
        lineas.append(
            f"Cuenta de prestador: {estado} — "
            f"<b>{_texto(prestador.nombre_negocio)}</b> ({_texto(prestador.municipio.nombre)})"
        )
        if prestador.estado == "rechazado" and prestador.motivo_rechazo:
            lineas.append(f"Motivo: {_texto(prestador.motivo_rechazo)}")
            lineas.append("Puedes corregir los datos y volver a intentarlo con /prestador.")

    if usuario.rol == "administrador":
        lineas.extend(
            [
                "",
                "Guarda este identificador en CAFETUR_IDENTIFICADOR_ADMINISTRADOR "
                "para conservar el rol.",
            ]
        )
    return "\n".join(lineas)


def texto_ayuda(usuario: Usuario) -> str:
    """Lista de comandos disponible según el rol."""
    lineas = [
        "Comandos disponibles:",
        "/inicio — menú principal",
        "/destinos — explorar por municipio",
        "/agenda — próximos eventos",
        "/solicitudes — consultar solicitudes",
        "/cuenta — tu cuenta y tu rol",
    ]
    if puede_solicitar_cuenta(usuario):
        lineas.append("/prestador — solicitar cuenta de prestador")
    if usuario.rol in ("prestador", "administrador"):
        lineas.append("/publicaciones — gestionar tus publicaciones")
        lineas.append("/bandeja — atender solicitudes recibidas")
    if usuario.rol == "administrador":
        lineas.append("/pendientes — revisar solicitudes de prestador")
        lineas.append("/moderar — moderar publicaciones en revisión")
        lineas.append("/autoaceptadas — moderar solicitudes autoaceptadas")
    lineas.extend(
        [
            "/cancelar — cancelar una solicitud en curso",
            "/ayuda — esta ayuda",
            "/salud — estado del robot",
        ]
    )
    return "\n".join(lineas)


def _destino(evento: Message | CallbackQuery) -> Message | None:
    """Devuelve el mensaje sobre el que se puede responder."""
    if isinstance(evento, CallbackQuery):
        return evento.message if isinstance(evento.message, Message) else None
    return evento


def crear_router_principal(config: Configuracion, fabrica_sesiones: FabricaSesiones) -> Router:
    """Crea el router con los comandos generales y el menú por rol."""
    router = Router(name="principal")

    async def _actor(sesion: AsyncSession, telegram: User) -> Usuario:
        return await identidad.resolver_usuario(
            sesion,
            telegram.id,
            telegram.full_name,
            config.identificador_administrador,
        )

    async def _mostrar_menu(mensaje: Message, telegram: User) -> None:
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, telegram)
            await sesion.commit()
            pendientes = (
                await identidad.contar_pendientes(sesion, actor)
                if actor.rol == "administrador"
                else 0
            )
            publicaciones_pendientes = (
                await servicio_publicaciones.contar_pendientes(sesion, actor)
                if actor.rol == "administrador"
                else 0
            )
            solicitudes_abiertas = (
                await servicio_solicitudes.contar_abiertas_prestador(sesion, actor)
                if actor.rol in ("prestador", "administrador")
                else 0
            )
            autoaceptadas = (
                await servicio_solicitudes.contar_autoaceptadas(sesion, actor)
                if actor.rol == "administrador"
                else 0
            )
            texto = texto_bienvenida(actor)
            teclado = teclado_principal(
                actor,
                pendientes,
                publicaciones_pendientes,
                solicitudes_abiertas,
                autoaceptadas,
            )
        if mensaje.bot is not None:
            await sincronizar_comandos(mensaje.bot, telegram.id, actor.rol)
        await mensaje.answer(texto, reply_markup=teclado)

    async def _mostrar_cuenta(mensaje: Message, telegram: User) -> None:
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, telegram)
            await sesion.commit()
            texto = texto_cuenta(actor)
        if mensaje.bot is not None:
            await sincronizar_comandos(mensaje.bot, telegram.id, actor.rol)
        await mensaje.answer(texto)

    @router.message(CommandStart())
    @router.message(Command("inicio"))
    async def iniciar(mensaje: Message) -> None:
        """Mensaje de bienvenida con el menú principal."""
        if mensaje.from_user is not None:
            await _mostrar_menu(mensaje, mensaje.from_user)

    @router.message(Command("cuenta"))
    async def cuenta(mensaje: Message) -> None:
        """Muestra el rol y la cuenta de prestador del usuario."""
        if mensaje.from_user is not None:
            await _mostrar_cuenta(mensaje, mensaje.from_user)

    @router.message(Command("ayuda"))
    async def ayuda(mensaje: Message) -> None:
        """Lista los comandos disponibles."""
        if mensaje.from_user is None:
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, mensaje.from_user)
            await sesion.commit()
            texto = texto_ayuda(actor)
        await mensaje.answer(texto)

    @router.message(Command("salud"))
    async def salud(mensaje: Message) -> None:
        """Confirma que el robot está operativo."""
        await mensaje.answer("El robot está en funcionamiento.")

    @router.callback_query(F.data == "menu")
    async def callback_menu(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        if mensaje is not None:
            await _mostrar_menu(mensaje, callback.from_user)

    @router.callback_query(F.data == "cuenta")
    async def callback_cuenta(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        if mensaje is not None:
            await _mostrar_cuenta(mensaje, callback.from_user)

    return router
