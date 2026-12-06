"""Comandos generales, menú principal y cuenta del usuario en el robot."""

import html

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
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
from . import entrega, roles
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
    rol: str,
    pendientes: int = 0,
    publicaciones_pendientes: int = 0,
    solicitudes_abiertas: int = 0,
    autoaceptadas: int = 0,
    cambiar_rol: bool = False,
) -> InlineKeyboardMarkup | None:
    """Teclado del menú principal según el rol visible.

    El visitante no tiene menú inline: los botones aparecen en la respuesta del
    asistente. Prestador y administrador conservan sus accesos operativos.
    """
    if rol == "visitante":
        return None
    filas = [
        [InlineKeyboardButton(text="🏞️ Destinos", callback_data="destinos")],
        [InlineKeyboardButton(text="📅 Agenda de eventos", callback_data="agenda")],
    ]
    if rol == "prestador":
        filas.append(
            [InlineKeyboardButton(text="🏷️ Mis publicaciones", callback_data="publicaciones:lista")]
        )
        filas.append([InlineKeyboardButton(text="📨 Mis Solicitudes", callback_data="sol:mias")])
        if usuario.prestador is not None:
            etiqueta_bandeja = "📥 Bandeja de solicitudes"
            if solicitudes_abiertas:
                etiqueta_bandeja += f" ({solicitudes_abiertas})"
            filas.append([InlineKeyboardButton(text=etiqueta_bandeja, callback_data="sol:bandeja")])
    elif rol == "administrador":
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
        filas.append([InlineKeyboardButton(text="📥 Bandeja", callback_data="sol:todas")])
        filas.append([InlineKeyboardButton(text="📨 Mis Solicitudes", callback_data="sol:mias")])
        filas.append([InlineKeyboardButton(text="📊 Reportes", callback_data="reporte:30")])
    filas.append([InlineKeyboardButton(text="👤 Mi cuenta", callback_data="cuenta")])
    if cambiar_rol:
        filas.append([InlineKeyboardButton(text="🔁 Cambiar rol", callback_data="rol:menu")])
    return InlineKeyboardMarkup(inline_keyboard=filas)


def texto_bienvenida(usuario: Usuario, rol: str = "visitante") -> str:
    """Mensaje de bienvenida con el nombre del usuario."""
    saludo = f"¡Bienvenido a Cafetur, <b>{_texto(usuario.nombre)}</b>!"
    if not usuario.nombre:
        saludo = "¡Bienvenido a Cafetur!"
    if rol == "visitante":
        return (
            f"{saludo}\n\n"
            "Soy el asistente de turismo del Eje Cafetero.\n"
            "Cuéntame qué buscas:\n\n"
            "• «¿Qué hacer en Salento?»\n"
            "• «Eventos este fin de semana»\n"
            "• «Quiero reservar en un hotel»\n\n"
            "También puedes usar /destinos, /agenda o /ayuda."
        )
    return (
        f"{saludo}\n\n"
        "Descubre destinos, atractivos, establecimientos, rutas y eventos "
        "de Manizales y los municipios del Eje Cafetero.\n\n"
        "Usa /ayuda para ver los comandos disponibles."
    )


def texto_cuenta(usuario: Usuario, rol: str) -> str:
    """Ficha de la cuenta: rol visible, identificador y estado de prestador."""
    lineas = [
        "<b>👤 Mi cuenta</b>",
        "",
        f"Nombre: {_texto(usuario.nombre) or 'Sin nombre'}",
        f"Identificador de Telegram: <code>{usuario.identificador_telegram}</code>",
        f"Rol en el robot: {ETIQUETAS_ROL.get(rol, rol)}",
    ]
    if rol != usuario.rol:
        lineas.append(f"Rol real de permisos: {ETIQUETAS_ROL.get(usuario.rol, usuario.rol)}")

    prestador = usuario.prestador
    if prestador is None:
        lineas.append("Cuenta de prestador: sin solicitudes.")
        if rol == "visitante" and puede_solicitar_cuenta(usuario):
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


def texto_ayuda(usuario: Usuario, rol: str, cambiar_rol: bool = False) -> str:
    """Lista de comandos disponible según el rol visible."""
    lineas = [
        "Comandos disponibles:",
        "/inicio — menú principal",
        "/destinos — explorar por municipio",
        "/agenda — próximos eventos",
    ]
    if rol == "visitante":
        lineas.extend(
            [
                "/solicitudes — Mis Solicitudes",
                "/cuenta — tu cuenta y tu rol",
            ]
        )
        if puede_solicitar_cuenta(usuario):
            lineas.append("/prestador — solicitar cuenta de prestador")
    elif rol == "prestador":
        lineas.extend(
            [
                "/publicaciones — gestionar tus publicaciones",
                "/formulario — formulario completo de publicación",
                "/solicitudes — Mis Solicitudes",
                "/bandeja — bandeja de solicitudes recibidas",
                "/cuenta — tu cuenta y tu rol",
            ]
        )
    elif rol == "administrador":
        lineas.extend(
            [
                "/pendientes — revisar solicitudes de prestador",
                "/moderar — moderar publicaciones en revisión",
                "/autoaceptadas — moderar solicitudes autoaceptadas",
                "/solicitudes — Mis Solicitudes",
                "/bandeja — bandeja con todas las solicitudes",
                "/responder — responder una consulta del asistente",
                "/reportes — reporte operativo",
                "/cuenta — tu cuenta y tu rol",
            ]
        )
    lineas.extend(
        [
            "/cancelar — cancelar una conversación en curso",
            "/ayuda — esta ayuda",
            "/salud — estado del robot",
        ]
    )
    if cambiar_rol:
        lineas.append("/rol — cambiar el rol visible del robot")
    return "\n".join(lineas)


def texto_selector_rol(actual: str) -> str:
    """Explica el selector de rol visible."""
    return (
        "🔁 <b>Rol visible del robot</b>\n\n"
        f"Ahora estás actuando como <b>{ETIQUETAS_ROL.get(actual, actual)}</b>.\n"
        "Elige el flujo que quieres ver. Los permisos reales no cambian."
    )


def teclado_roles(actual: str) -> InlineKeyboardMarkup:
    """Botones para cambiar el rol visible."""
    filas = []
    for rol in roles.ROLES_VISIBLES:
        marca = "✅ " if rol == actual else ""
        filas.append(
            [
                InlineKeyboardButton(
                    text=f"{marca}{ETIQUETAS_ROL[rol]}",
                    callback_data=f"rol:{rol}",
                )
            ]
        )
    filas.append([InlineKeyboardButton(text="🏠 Menú principal", callback_data="menu")])
    return InlineKeyboardMarkup(inline_keyboard=filas)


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
            rol = roles.rol_visible(config, actor)
            pendientes = (
                await identidad.contar_pendientes(sesion, actor) if rol == "administrador" else 0
            )
            publicaciones_pendientes = (
                await servicio_publicaciones.contar_pendientes(sesion, actor)
                if rol == "administrador"
                else 0
            )
            solicitudes_abiertas = (
                await servicio_solicitudes.contar_abiertas_prestador(sesion, actor)
                if rol == "prestador"
                else 0
            )
            autoaceptadas = (
                await servicio_solicitudes.contar_autoaceptadas(sesion, actor)
                if rol == "administrador"
                else 0
            )
            texto = texto_bienvenida(actor, rol)
            teclado = teclado_principal(
                actor,
                rol,
                pendientes,
                publicaciones_pendientes,
                solicitudes_abiertas,
                autoaceptadas,
                cambiar_rol=roles.puede_cambiar_rol(config, actor),
            )
        if mensaje.bot is not None:
            await sincronizar_comandos(
                mensaje.bot,
                telegram.id,
                rol,
                incluir_rol=roles.puede_cambiar_rol(config, actor),
            )
        await mensaje.answer(texto, reply_markup=teclado)

    async def _mostrar_cuenta(mensaje: Message, telegram: User) -> None:
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, telegram)
            await sesion.commit()
            rol = roles.rol_visible(config, actor)
            texto = texto_cuenta(actor, rol)
        if mensaje.bot is not None:
            await sincronizar_comandos(
                mensaje.bot,
                telegram.id,
                rol,
                incluir_rol=roles.puede_cambiar_rol(config, actor),
            )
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
            rol = roles.rol_visible(config, actor)
            texto = texto_ayuda(
                actor,
                rol,
                cambiar_rol=roles.puede_cambiar_rol(config, actor),
            )
        await mensaje.answer(texto)

    @router.message(Command("rol"))
    async def comando_rol(mensaje: Message) -> None:
        """Muestra el selector de rol visible; solo en desarrollo."""
        if mensaje.from_user is None:
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, mensaje.from_user)
            await sesion.commit()
            if not roles.puede_cambiar_rol(config, actor):
                await mensaje.answer(
                    "Solo el administrador puede cambiar el rol visible en desarrollo."
                )
                return
            actual = roles.rol_visible(config, actor)
        await mensaje.answer(texto_selector_rol(actual), reply_markup=teclado_roles(actual))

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

    @router.callback_query(F.data == "rol:menu")
    async def callback_rol_menu(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        if mensaje is None:
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            await sesion.commit()
            if not roles.puede_cambiar_rol(config, actor):
                await mensaje.answer("Solo el administrador puede cambiar el rol visible.")
                return
            actual = roles.rol_visible(config, actor)
        await mensaje.answer(texto_selector_rol(actual), reply_markup=teclado_roles(actual))

    @router.callback_query(F.data.startswith("rol:"))
    async def callback_rol(callback: CallbackQuery, state: FSMContext) -> None:
        mensaje = _destino(callback)
        valor = (callback.data or "").removeprefix("rol:")
        if mensaje is None or valor not in roles.ROLES_VISIBLES:
            await callback.answer()
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            await sesion.commit()
            if not roles.puede_cambiar_rol(config, actor):
                await callback.answer(
                    "Solo el administrador puede cambiar el rol visible.",
                    show_alert=True,
                )
                return
            roles.fijar_rol_visible(callback.from_user.id, valor)
            nuevo = roles.rol_visible(config, actor)
        await state.clear()
        await callback.answer(f"Rol visible: {ETIQUETAS_ROL[nuevo]}")
        if callback.bot is not None:
            await sincronizar_comandos(
                callback.bot,
                callback.from_user.id,
                nuevo,
                incluir_rol=True,
            )
            await entrega.despachar_avisos(callback.bot, config, fabrica_sesiones)
        await mensaje.answer(f"Ahora estás actuando como <b>{ETIQUETAS_ROL[nuevo]}</b>.")
        await _mostrar_menu(mensaje, callback.from_user)

    return router
