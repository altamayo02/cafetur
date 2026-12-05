"""Solicitudes de información y reserva desde el robot de Telegram."""

from __future__ import annotations

import html
import logging
from datetime import date, datetime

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
from ..esquemas.solicitudes import SolicitudEntrada
from ..modelos import Solicitud, Usuario
from ..permisos import PermisoDenegado
from ..servicios import avisos, identidad, solicitudes
from . import roles
from .avisos import enviar_aviso

registro = logging.getLogger(__name__)

FabricaSesiones = async_sessionmaker[AsyncSession]
LIMITE_LISTA = 15

ETIQUETAS_TIPO = {
    "informacion": "Información",
    "reserva": "Reserva",
}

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

FILTROS_ADMIN = (
    (None, "Todas"),
    ("recibida", "Recibidas"),
    ("en_revision", "En revisión"),
    ("aceptada_auto", "Autoaceptadas"),
    ("aceptada", "Aceptadas"),
    ("rechazada", "Rechazadas"),
    ("cancelada", "Canceladas"),
    ("vencida", "Vencidas"),
)


class EstadosSolicitud(StatesGroup):
    """Pasos conversacionales para crear y responder solicitudes."""

    observaciones = State()
    fecha_deseada = State()
    cantidad_personas = State()
    respuesta_informacion = State()
    motivo_rechazo = State()
    motivo_anulacion = State()


def _texto(valor: str | None, limite: int = 600) -> str:
    if not valor:
        return ""
    limpio = valor.strip()
    if len(limpio) > limite:
        limpio = limpio[: limite - 1].rstrip() + "…"
    return html.escape(limpio)


def _etiqueta(valor: str | None, limite: int = 55) -> str:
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


def _fecha_hora(valor: datetime | None) -> str:
    if valor is None:
        return ""
    return valor.strftime("%d/%m/%Y %H:%M")


def _fecha(valor: date | None) -> str:
    return valor.strftime("%d/%m/%Y") if valor is not None else ""


def _parsear_fecha(texto: str) -> date | None:
    limpio = texto.strip()
    for formato in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(limpio, formato).date()
        except ValueError:
            continue
    return None


def _lineas_detalle(solicitud: Solicitud, actor: Usuario) -> list[str]:
    lineas = [
        f"<b>Solicitud {html.escape(solicitud.radicado)}</b>",
        "",
        f"Estado: <b>{ETIQUETAS_ESTADO.get(solicitud.estado, solicitud.estado)}</b>",
        f"Tipo: {ETIQUETAS_TIPO.get(solicitud.tipo, solicitud.tipo)}",
        f"Publicación: <b>{_texto(solicitud.publicacion.nombre, 160)}</b>",
        f"Municipio: {_texto(solicitud.publicacion.municipio.nombre, 120)}",
    ]
    prestador = solicitud.publicacion.prestador
    if prestador is not None:
        lineas.append(f"Prestador: {_texto(prestador.nombre_negocio, 160)}")
    if solicitud.tipo == "reserva":
        lineas.append(f"Fecha deseada: {_fecha(solicitud.fecha_deseada)}")
        lineas.append(f"Personas: {solicitud.cantidad_personas}")
        if solicitud.vence_en is not None:
            lineas.append(f"Vence: {_fecha_hora(solicitud.vence_en)}")
    if solicitud.observaciones:
        lineas.extend(["", f"Observaciones: {_texto(solicitud.observaciones, 700)}"])
    if solicitud.respuesta:
        lineas.extend(["", f"Respuesta: {_texto(solicitud.respuesta, 900)}"])
    if actor.rol == "administrador" or actor.identificador == solicitud.usuario_id:
        lineas.append(
            f"Visitante: {_texto(solicitud.usuario.nombre) or 'Sin nombre'} "
            f"(<code>{solicitud.usuario.identificador_telegram}</code>)"
        )
    if solicitud.motivo:
        lineas.append(f"Motivo: {_texto(solicitud.motivo, 300)}")
    lineas.extend(["", f"Creada: {_fecha_hora(solicitud.creado_en)}"])
    if solicitud.historial:
        lineas.append("\n<b>Historial</b>")
        for entrada in solicitud.historial[-6:]:
            anterior = ETIQUETAS_ESTADO.get(
                entrada.estado_anterior or "", entrada.estado_anterior or "Inicio"
            )
            nuevo = ETIQUETAS_ESTADO.get(entrada.estado_nuevo, entrada.estado_nuevo)
            responsable = (
                f" · {_texto(entrada.responsable.nombre, 60)}"
                if entrada.responsable is not None
                else ""
            )
            lineas.append(f"• {_fecha_hora(entrada.creado_en)} — {anterior} → {nuevo}{responsable}")
    return lineas


def texto_detalle(solicitud: Solicitud, actor: Usuario) -> str:
    """Ficha completa de una solicitud con sus acciones disponibles."""
    return "\n".join(_lineas_detalle(solicitud, actor))


def teclado_detalle(
    solicitud: Solicitud,
    actor: Usuario,
    rol: str,
) -> InlineKeyboardMarkup:
    """Acciones válidas según el estado, el rol visible y la propiedad."""
    filas: list[list[InlineKeyboardButton]] = []
    identificador = solicitud.identificador
    es_prestador = rol == "prestador" and (
        actor.prestador is not None
        and solicitud.publicacion.prestador_id == actor.prestador.identificador
    )
    abierta = solicitud.estado in ("recibida", "en_revision")

    if solicitud.tipo == "informacion" and abierta and es_prestador:
        filas.append(
            [
                InlineKeyboardButton(
                    text="✉️ Responder",
                    callback_data=f"sol:responder_info:{identificador}",
                ),
                InlineKeyboardButton(
                    text="❌ Rechazar",
                    callback_data=f"sol:rechazar:{identificador}",
                ),
            ]
        )
    elif solicitud.tipo == "reserva" and es_prestador:
        if solicitud.estado == "recibida":
            filas.append(
                [
                    InlineKeyboardButton(
                        text="🔎 Tomar solicitud",
                        callback_data=f"sol:tomar:{identificador}",
                    )
                ]
            )
        elif solicitud.estado == "en_revision":
            filas.append(
                [
                    InlineKeyboardButton(
                        text="✅ Aceptar",
                        callback_data=f"sol:aceptar:{identificador}",
                    ),
                    InlineKeyboardButton(
                        text="❌ Rechazar",
                        callback_data=f"sol:rechazar:{identificador}",
                    ),
                ]
            )

    if solicitud.estado == "aceptada_auto" and rol == "administrador":
        filas.append(
            [
                InlineKeyboardButton(
                    text="✅ Confirmar",
                    callback_data=f"sol:aprobar:{identificador}",
                ),
                InlineKeyboardButton(
                    text="⚠️ Anular",
                    callback_data=f"sol:anular:{identificador}",
                ),
            ]
        )
    if rol == "visitante" and actor.identificador == solicitud.usuario_id and abierta:
        filas.append(
            [
                InlineKeyboardButton(
                    text="🚫 Cancelar solicitud",
                    callback_data=f"sol:cancelar:{identificador}",
                )
            ]
        )
    filas.append([InlineKeyboardButton(text="🏠 Menú principal", callback_data="menu")])
    return InlineKeyboardMarkup(inline_keyboard=filas)


def texto_lista(
    elementos: list[Solicitud],
    actor: Usuario,
    titulo: str,
) -> str:
    """Introducción de una bandeja de solicitudes."""
    if not elementos:
        return f"{titulo}\n\nNo hay solicitudes para mostrar."
    lineas = [titulo, "", f"Hay {len(elementos)} solicitudes. Elige una para verla."]
    return "\n".join(lineas)


def teclado_lista(elementos: list[Solicitud], actor: Usuario) -> InlineKeyboardMarkup:
    """Un botón por solicitud con su radicado y estado."""
    filas = []
    for solicitud in elementos[:LIMITE_LISTA]:
        filas.append(
            [
                InlineKeyboardButton(
                    text=_etiqueta(
                        f"{solicitud.radicado} · {solicitud.publicacion.nombre} · "
                        f"{ETIQUETAS_ESTADO.get(solicitud.estado, solicitud.estado)}"
                    ),
                    callback_data=f"sol:ver:{solicitud.identificador}",
                )
            ]
        )
    filas.append([InlineKeyboardButton(text="🏠 Menú principal", callback_data="menu")])
    return InlineKeyboardMarkup(inline_keyboard=filas)


def teclado_filtros(estado_actual: str | None) -> InlineKeyboardMarkup:
    """Filtros por estado para la consulta administrativa."""
    filas: list[list[InlineKeyboardButton]] = []
    fila: list[InlineKeyboardButton] = []
    for estado, etiqueta in FILTROS_ADMIN:
        marca = "✅ " if estado == estado_actual else ""
        fila.append(
            InlineKeyboardButton(
                text=f"{marca}{etiqueta}",
                callback_data="sol:todas" if estado is None else f"sol:todas:estado:{estado}",
            )
        )
        if len(fila) == 3:
            filas.append(fila)
            fila = []
    if fila:
        filas.append(fila)
    filas.append([InlineKeyboardButton(text="🏠 Menú principal", callback_data="menu")])
    return InlineKeyboardMarkup(inline_keyboard=filas)


def crear_router_solicitudes(
    config: Configuracion,
    fabrica_sesiones: FabricaSesiones,
) -> Router:
    """Crea el router de solicitudes para visitantes, prestadores y admin."""
    router = Router(name="solicitudes")

    async def _actor(sesion: AsyncSession, telegram: User) -> Usuario:
        return await identidad.resolver_usuario(
            sesion,
            telegram.id,
            telegram.full_name,
            config.identificador_administrador,
        )

    async def _despachar(bot) -> None:
        """Entrega los avisos encolados por la última acción."""

        async def enviar(destinatario: int, texto: str) -> bool:
            return await enviar_aviso(bot, destinatario, texto)

        async with fabrica_sesiones() as sesion:
            await avisos.despachar_pendientes(sesion, enviar)
            await sesion.commit()

    def _aviso_rol(esperado: str) -> str:
        return f"Cambia al rol {esperado} con /rol para realizar esta acción."

    async def _mostrar_mias(mensaje: Message, telegram: User) -> None:
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, telegram)
            elementos = await solicitudes.listar_enviadas(sesion, actor)
            await sesion.commit()
            texto = texto_lista(elementos, actor, "📨 <b>Mis solicitudes</b>")
            teclado = teclado_lista(elementos, actor) if elementos else None
        await mensaje.answer(texto, reply_markup=teclado)

    async def _mostrar_bandeja(mensaje: Message, telegram: User) -> None:
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, telegram)
            rol = roles.rol_visible(config, actor)
            if rol != "prestador":
                await mensaje.answer("Cambia al rol prestador con /rol para ver la bandeja.")
                return
            try:
                elementos = await solicitudes.bandeja_prestador(sesion, actor)
            except PermisoDenegado:
                await mensaje.answer("Solo los prestadores aprobados tienen bandeja.")
                return
            except solicitudes.ErrorSolicitud as error:
                await mensaje.answer(str(error))
                return
            await sesion.commit()
            texto = texto_lista(elementos, actor, "📥 <b>Bandeja de solicitudes</b>")
            teclado = teclado_lista(elementos, actor) if elementos else None
        await mensaje.answer(texto, reply_markup=teclado)

    async def _mostrar_todas(
        mensaje: Message,
        telegram: User,
        estado: str | None = None,
    ) -> None:
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, telegram)
            rol = roles.rol_visible(config, actor)
            if rol != "administrador":
                await mensaje.answer(
                    "Cambia al rol administrador con /rol para consultar todas las solicitudes."
                )
                return
            try:
                elementos = await solicitudes.listar_todas(sesion, actor, estado=estado)
            except PermisoDenegado:
                await mensaje.answer("Solo el administrador puede consultar todas las solicitudes.")
                return
            except solicitudes.ErrorSolicitud as error:
                await mensaje.answer(str(error))
                return
            await sesion.commit()
            etiqueta = dict(FILTROS_ADMIN).get(estado, "Todas")
            texto = texto_lista(
                elementos,
                actor,
                f"📋 <b>Solicitudes · {html.escape(etiqueta)}</b>",
            )
            teclado = teclado_lista(elementos, actor) if elementos else None
        await mensaje.answer(texto, reply_markup=teclado)
        await mensaje.answer(
            "Filtra por estado:",
            reply_markup=teclado_filtros(estado),
        )

    async def _mostrar_auto(mensaje: Message, telegram: User) -> None:
        await _mostrar_todas(mensaje, telegram, "aceptada_auto")

    async def _mostrar_detalle(
        mensaje: Message,
        telegram: User,
        identificador: int,
    ) -> None:
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, telegram)
            try:
                solicitud = await solicitudes.obtener_solicitud(sesion, actor, identificador)
            except PermisoDenegado:
                await mensaje.answer("No tienes permiso para ver esa solicitud.")
                return
            except solicitudes.ErrorSolicitud as error:
                await mensaje.answer(str(error))
                return
            await sesion.commit()
            rol = roles.rol_visible(config, actor)
            texto = texto_detalle(solicitud, actor)
            teclado = teclado_detalle(solicitud, actor, rol)
        await mensaje.answer(texto, reply_markup=teclado)

    async def _crear(
        mensaje: Message,
        telegram: User,
        state: FSMContext,
        datos: dict,
        observaciones: str | None,
    ) -> None:
        publicacion_id = datos.get("publicacion_id")
        tipo = datos.get("tipo")
        if not isinstance(publicacion_id, int) or tipo not in ETIQUETAS_TIPO:
            await state.clear()
            await mensaje.answer(
                "La solicitud se interrumpió. Vuelve a intentarlo desde el catálogo."
            )
            return
        try:
            entrada = SolicitudEntrada(
                tipo=tipo,
                publicacion_id=publicacion_id,
                observaciones=observaciones,
                fecha_deseada=(
                    date.fromisoformat(datos["fecha_deseada"])
                    if datos.get("fecha_deseada")
                    else None
                ),
                cantidad_personas=datos.get("cantidad_personas"),
            )
        except ValueError as error:
            await mensaje.answer(f"Revisa los datos: {error}")
            return

        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, telegram)
            try:
                solicitud = await solicitudes.crear_solicitud(sesion, actor, entrada)
            except PermisoDenegado as error:
                await mensaje.answer(str(error))
                return
            except solicitudes.ErrorSolicitud as error:
                await mensaje.answer(str(error))
                return
            await sesion.commit()
            texto = solicitudes.texto_creacion_visitante(solicitud)
        await state.clear()
        await mensaje.answer(texto)
        await _despachar(mensaje.bot)

    @router.message(Command("solicitudes"))
    async def comando_solicitudes(mensaje: Message) -> None:
        """Abre la vista de solicitudes adecuada para el rol."""
        if mensaje.from_user is None:
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, mensaje.from_user)
            await sesion.commit()
            rol = roles.rol_visible(config, actor)
        if rol == "administrador":
            await _mostrar_todas(mensaje, mensaje.from_user)
        elif rol == "prestador":
            await _mostrar_bandeja(mensaje, mensaje.from_user)
        else:
            await _mostrar_mias(mensaje, mensaje.from_user)

    @router.message(Command("misolicitudes"))
    async def comando_misolicitudes(mensaje: Message) -> None:
        """Lista las solicitudes enviadas por el usuario."""
        if mensaje.from_user is not None:
            await _mostrar_mias(mensaje, mensaje.from_user)

    @router.message(Command("bandeja"))
    async def comando_bandeja(mensaje: Message) -> None:
        """Lista las solicitudes recibidas por el prestador."""
        if mensaje.from_user is not None:
            await _mostrar_bandeja(mensaje, mensaje.from_user)

    @router.message(Command("autoaceptadas"))
    async def comando_autoaceptadas(mensaje: Message) -> None:
        """Lista las solicitudes pendientes de moderación."""
        if mensaje.from_user is not None:
            await _mostrar_auto(mensaje, mensaje.from_user)

    @router.callback_query(F.data == "sol:mias")
    async def callback_mias(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        if mensaje is not None:
            await _mostrar_mias(mensaje, callback.from_user)

    @router.callback_query(F.data == "sol:bandeja")
    async def callback_bandeja(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        if mensaje is not None:
            await _mostrar_bandeja(mensaje, callback.from_user)

    @router.callback_query(F.data == "sol:todas")
    async def callback_todas(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        if mensaje is not None:
            await _mostrar_todas(mensaje, callback.from_user)

    @router.callback_query(F.data.startswith("sol:todas:estado:"))
    async def callback_todas_estado(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        estado = (callback.data or "").removeprefix("sol:todas:estado:")
        if mensaje is not None and estado in solicitudes.ESTADOS:
            await _mostrar_todas(mensaje, callback.from_user, estado)

    @router.callback_query(F.data == "sol:auto")
    async def callback_auto(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        if mensaje is not None:
            await _mostrar_auto(mensaje, callback.from_user)

    @router.callback_query(F.data.startswith("sol:info:"))
    async def callback_info(callback: CallbackQuery, state: FSMContext) -> None:
        mensaje = _destino(callback)
        identificador = _entero(callback.data, "sol:info:")
        if mensaje is None or identificador is None:
            await callback.answer()
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            await sesion.commit()
            rol = roles.rol_visible(config, actor)
        if rol != "visitante":
            await callback.answer(_aviso_rol("visitante"), show_alert=True)
            return
        await callback.answer()
        await state.set_data({"tipo": "informacion", "publicacion_id": identificador})
        await state.set_state(EstadosSolicitud.observaciones)
        await mensaje.answer(
            "✉️ <b>Solicitud de información</b>\n\n"
            "Escribe tu mensaje para el prestador. Usa /cancelar para desistir."
        )

    @router.callback_query(F.data.startswith("sol:reserva:"))
    async def callback_reserva(callback: CallbackQuery, state: FSMContext) -> None:
        mensaje = _destino(callback)
        identificador = _entero(callback.data, "sol:reserva:")
        if mensaje is None or identificador is None:
            await callback.answer()
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            await sesion.commit()
            rol = roles.rol_visible(config, actor)
        if rol != "visitante":
            await callback.answer(_aviso_rol("visitante"), show_alert=True)
            return
        await callback.answer()
        await state.set_data({"tipo": "reserva", "publicacion_id": identificador})
        await state.set_state(EstadosSolicitud.fecha_deseada)
        minima = solicitudes.fecha_minima_reserva()
        await mensaje.answer(
            "📅 <b>Nueva reserva</b>\n\n"
            "Escribe la fecha deseada con formato <b>DD/MM/AAAA</b>.\n"
            f"La fecha más próxima disponible es <b>{minima.strftime('%d/%m/%Y')}</b>.\n"
            "Usa /cancelar para desistir."
        )

    @router.message(EstadosSolicitud.fecha_deseada)
    async def recibir_fecha(mensaje: Message, state: FSMContext) -> None:
        fecha = _parsear_fecha(mensaje.text or "")
        if fecha is None:
            await mensaje.answer(
                "No entendí la fecha. Escríbela como <b>DD/MM/AAAA</b>, por ejemplo 24/12/2026."
            )
            return
        minima = solicitudes.fecha_minima_reserva()
        if fecha < minima:
            await mensaje.answer(
                "La reserva necesita al menos 48 horas de anticipación. "
                f"La fecha más próxima disponible es <b>{minima.strftime('%d/%m/%Y')}</b>."
            )
            return
        datos = await state.get_data()
        datos["fecha_deseada"] = fecha.isoformat()
        await state.set_data(datos)
        await state.set_state(EstadosSolicitud.cantidad_personas)
        await mensaje.answer("¿Cuántas personas viajan? Escribe un número mayor que cero.")

    @router.message(EstadosSolicitud.cantidad_personas)
    async def recibir_cantidad(mensaje: Message, state: FSMContext) -> None:
        try:
            cantidad = int((mensaje.text or "").strip())
        except ValueError:
            await mensaje.answer("Escribe la cantidad de personas como un número entero.")
            return
        if cantidad <= 0 or cantidad > 100:
            await mensaje.answer("La cantidad debe estar entre 1 y 100 personas.")
            return
        datos = await state.get_data()
        datos["cantidad_personas"] = cantidad
        await state.set_data(datos)
        await state.set_state(EstadosSolicitud.observaciones)
        await mensaje.answer(
            "Escribe observaciones para el prestador o envía <b>-</b> para omitirlas.\n"
            "Usa /cancelar para desistir."
        )

    @router.message(EstadosSolicitud.observaciones)
    async def recibir_observaciones(mensaje: Message, state: FSMContext) -> None:
        if mensaje.from_user is None:
            return
        datos = await state.get_data()
        texto = (mensaje.text or "").strip()
        observaciones = None if texto == "-" else texto
        await _crear(mensaje, mensaje.from_user, state, datos, observaciones)

    @router.callback_query(F.data.startswith("sol:ver:"))
    async def callback_ver(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        identificador = _entero(callback.data, "sol:ver:")
        if mensaje is not None and identificador is not None:
            await _mostrar_detalle(mensaje, callback.from_user, identificador)

    @router.callback_query(F.data.startswith("sol:tomar:"))
    async def callback_tomar(callback: CallbackQuery) -> None:
        mensaje = _destino(callback)
        identificador = _entero(callback.data, "sol:tomar:")
        if mensaje is None or identificador is None:
            await callback.answer()
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            rol = roles.rol_visible(config, actor)
            if rol != "prestador":
                await callback.answer(_aviso_rol("prestador"), show_alert=True)
                return
            try:
                solicitud = await solicitudes.tomar_solicitud(sesion, actor, identificador)
            except PermisoDenegado as error:
                await callback.answer(str(error), show_alert=True)
                return
            except solicitudes.ErrorSolicitud as error:
                await callback.answer(str(error), show_alert=True)
                return
            await sesion.commit()
            texto = texto_detalle(solicitud, actor)
            teclado = teclado_detalle(solicitud, actor, rol)
        await callback.answer()
        await _editar(callback, texto, teclado)
        await _despachar(callback.bot)

    @router.callback_query(F.data.startswith("sol:aceptar:"))
    async def callback_aceptar(callback: CallbackQuery) -> None:
        mensaje = _destino(callback)
        identificador = _entero(callback.data, "sol:aceptar:")
        if mensaje is None or identificador is None:
            await callback.answer()
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            rol = roles.rol_visible(config, actor)
            if rol != "prestador":
                await callback.answer(_aviso_rol("prestador"), show_alert=True)
                return
            try:
                solicitud = await solicitudes.responder_solicitud(
                    sesion, actor, identificador, True
                )
            except PermisoDenegado as error:
                await callback.answer(str(error), show_alert=True)
                return
            except solicitudes.ErrorSolicitud as error:
                await callback.answer(str(error), show_alert=True)
                return
            await sesion.commit()
            texto = texto_detalle(solicitud, actor)
            teclado = teclado_detalle(solicitud, actor, rol)
        await callback.answer()
        await _editar(callback, texto, teclado)
        await _despachar(callback.bot)

    @router.callback_query(F.data.startswith("sol:responder_info:"))
    async def callback_responder_info(callback: CallbackQuery, state: FSMContext) -> None:
        mensaje = _destino(callback)
        identificador = _entero(callback.data, "sol:responder_info:")
        if mensaje is None or identificador is None:
            await callback.answer()
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            await sesion.commit()
            rol = roles.rol_visible(config, actor)
        if rol != "prestador":
            await callback.answer(_aviso_rol("prestador"), show_alert=True)
            return
        await callback.answer()
        await state.set_data({"solicitud_id": identificador})
        await state.set_state(EstadosSolicitud.respuesta_informacion)
        await mensaje.answer(
            "✉️ Escribe la respuesta para el visitante.\nUsa /cancelar para desistir."
        )

    @router.callback_query(F.data.startswith("sol:rechazar:"))
    async def callback_rechazar(callback: CallbackQuery, state: FSMContext) -> None:
        mensaje = _destino(callback)
        identificador = _entero(callback.data, "sol:rechazar:")
        if mensaje is None or identificador is None:
            await callback.answer()
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            await sesion.commit()
            rol = roles.rol_visible(config, actor)
        if rol != "prestador":
            await callback.answer(_aviso_rol("prestador"), show_alert=True)
            return
        await callback.answer()
        await state.set_data({"solicitud_id": identificador})
        await state.set_state(EstadosSolicitud.motivo_rechazo)
        await mensaje.answer(
            "Escribe el motivo del rechazo. Se enviará al visitante.\nUsa /cancelar para desistir."
        )

    @router.callback_query(F.data.startswith("sol:cancelar:"))
    async def callback_cancelar(callback: CallbackQuery) -> None:
        mensaje = _destino(callback)
        identificador = _entero(callback.data, "sol:cancelar:")
        if mensaje is None or identificador is None:
            await callback.answer()
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            rol = roles.rol_visible(config, actor)
            if rol != "visitante":
                await callback.answer(_aviso_rol("visitante"), show_alert=True)
                return
            try:
                solicitud = await solicitudes.cancelar_solicitud(sesion, actor, identificador)
            except PermisoDenegado as error:
                await callback.answer(str(error), show_alert=True)
                return
            except solicitudes.ErrorSolicitud as error:
                await callback.answer(str(error), show_alert=True)
                return
            await sesion.commit()
            texto = texto_detalle(solicitud, actor)
            teclado = teclado_detalle(solicitud, actor, rol)
        await callback.answer()
        await _editar(callback, texto, teclado)
        await _despachar(callback.bot)

    @router.callback_query(F.data.startswith("sol:aprobar:"))
    async def callback_aprobar(callback: CallbackQuery) -> None:
        mensaje = _destino(callback)
        identificador = _entero(callback.data, "sol:aprobar:")
        if mensaje is None or identificador is None:
            await callback.answer()
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            rol = roles.rol_visible(config, actor)
            if rol != "administrador":
                await callback.answer(_aviso_rol("administrador"), show_alert=True)
                return
            try:
                solicitud = await solicitudes.moderar_solicitud(sesion, actor, identificador, True)
            except PermisoDenegado as error:
                await callback.answer(str(error), show_alert=True)
                return
            except solicitudes.ErrorSolicitud as error:
                await callback.answer(str(error), show_alert=True)
                return
            await sesion.commit()
            texto = texto_detalle(solicitud, actor)
            teclado = teclado_detalle(solicitud, actor, rol)
        await callback.answer()
        await _editar(callback, texto, teclado)
        await _despachar(callback.bot)

    @router.callback_query(F.data.startswith("sol:anular:"))
    async def callback_anular(callback: CallbackQuery, state: FSMContext) -> None:
        mensaje = _destino(callback)
        identificador = _entero(callback.data, "sol:anular:")
        if mensaje is None or identificador is None:
            await callback.answer()
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            await sesion.commit()
            rol = roles.rol_visible(config, actor)
        if rol != "administrador":
            await callback.answer(_aviso_rol("administrador"), show_alert=True)
            return
        await callback.answer()
        await state.set_data({"solicitud_id": identificador})
        await state.set_state(EstadosSolicitud.motivo_anulacion)
        await mensaje.answer(
            "Escribe el motivo de la anulación. Se enviará al visitante y al prestador.\n"
            "Usa /cancelar para desistir."
        )

    @router.message(EstadosSolicitud.respuesta_informacion)
    async def recibir_respuesta_informacion(mensaje: Message, state: FSMContext) -> None:
        if mensaje.from_user is None:
            return
        datos = await state.get_data()
        identificador = datos.get("solicitud_id")
        if not isinstance(identificador, int):
            await state.clear()
            await mensaje.answer("La respuesta se interrumpió. Abre la solicitud de nuevo.")
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, mensaje.from_user)
            rol = roles.rol_visible(config, actor)
            if rol != "prestador":
                await mensaje.answer(_aviso_rol("prestador"))
                return
            try:
                solicitud = await solicitudes.responder_informacion(
                    sesion, actor, identificador, mensaje.text or ""
                )
            except PermisoDenegado as error:
                await mensaje.answer(str(error))
                return
            except solicitudes.ErrorSolicitud as error:
                await mensaje.answer(str(error))
                return
            await sesion.commit()
            texto = texto_detalle(solicitud, actor)
            teclado = teclado_detalle(solicitud, actor, rol)
        await state.clear()
        await mensaje.answer(texto, reply_markup=teclado)
        await _despachar(mensaje.bot)

    @router.message(EstadosSolicitud.motivo_rechazo)
    async def recibir_motivo_rechazo(mensaje: Message, state: FSMContext) -> None:
        if mensaje.from_user is None:
            return
        datos = await state.get_data()
        identificador = datos.get("solicitud_id")
        if not isinstance(identificador, int):
            await state.clear()
            await mensaje.answer("La revisión se interrumpió. Abre la solicitud de nuevo.")
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, mensaje.from_user)
            rol = roles.rol_visible(config, actor)
            if rol != "prestador":
                await mensaje.answer(_aviso_rol("prestador"))
                return
            try:
                solicitud = await solicitudes.rechazar_solicitud(
                    sesion, actor, identificador, mensaje.text or ""
                )
            except PermisoDenegado as error:
                await mensaje.answer(str(error))
                return
            except solicitudes.ErrorSolicitud as error:
                await mensaje.answer(str(error))
                return
            await sesion.commit()
            texto = texto_detalle(solicitud, actor)
            teclado = teclado_detalle(solicitud, actor, rol)
        await state.clear()
        await mensaje.answer(texto, reply_markup=teclado)
        await _despachar(mensaje.bot)

    @router.message(EstadosSolicitud.motivo_anulacion)
    async def recibir_motivo_anulacion(mensaje: Message, state: FSMContext) -> None:
        if mensaje.from_user is None:
            return
        datos = await state.get_data()
        identificador = datos.get("solicitud_id")
        if not isinstance(identificador, int):
            await state.clear()
            await mensaje.answer("La moderación se interrumpió. Abre la solicitud de nuevo.")
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, mensaje.from_user)
            rol = roles.rol_visible(config, actor)
            if rol != "administrador":
                await mensaje.answer(_aviso_rol("administrador"))
                return
            try:
                solicitud = await solicitudes.moderar_solicitud(
                    sesion, actor, identificador, False, mensaje.text or ""
                )
            except PermisoDenegado as error:
                await mensaje.answer(str(error))
                return
            except solicitudes.ErrorSolicitud as error:
                await mensaje.answer(str(error))
                return
            await sesion.commit()
            texto = texto_detalle(solicitud, actor)
            teclado = teclado_detalle(solicitud, actor, rol)
        await state.clear()
        await mensaje.answer(texto, reply_markup=teclado)
        await _despachar(mensaje.bot)

    return router


async def _editar(
    callback: CallbackQuery,
    texto: str,
    teclado: InlineKeyboardMarkup | None,
) -> None:
    """Edita el mensaje de la solicitud si es posible."""
    if not isinstance(callback.message, Message):
        return
    try:
        await callback.message.edit_text(texto, reply_markup=teclado)
    except TelegramBadRequest:
        registro.debug("No se pudo editar el mensaje de la solicitud.")
