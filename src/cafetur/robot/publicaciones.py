"""Gestión de publicaciones propias y moderación desde el robot."""

from __future__ import annotations

import html
import logging
from datetime import date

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
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..configuracion import Configuracion
from ..esquemas.publicaciones import ContactoEntrada, PublicacionEntrada
from ..modelos import Categoria, Municipio, Publicacion, Usuario
from ..permisos import PermisoDenegado
from ..servicios import identidad, medios, publicaciones
from . import roles
from .avisos import enviar_aviso
from .miniapp import boton_mini, es_url_miniapp_valida

registro = logging.getLogger(__name__)

FabricaSesiones = async_sessionmaker[AsyncSession]
LIMITE_MUNICIPIOS = 20
LIMITE_CATEGORIAS = 20
LIMITE_LISTA = 15

ETIQUETAS_TIPO = {
    "atractivo": "Atractivo",
    "establecimiento": "Establecimiento",
    "ruta": "Ruta o experiencia",
    "evento": "Evento",
}

ETIQUETAS_ESTADO = {
    "borrador": "Borrador",
    "pendiente": "En revisión",
    "publicado": "Publicada",
    "rechazado": "Rechazada",
    "archivado": "Archivada",
}


class EstadosPublicacion(StatesGroup):
    """Pasos conversacionales para crear, editar y moderar publicaciones."""

    nombre = State()
    descripcion = State()
    fecha_inicio = State()
    contacto = State()
    imagen = State()
    motivo_rechazo = State()


def _texto(valor: str | None, limite: int = 900) -> str:
    if not valor:
        return ""
    limpio = valor.strip()
    if len(limpio) > limite:
        limpio = limpio[: limite - 1].rstrip() + "…"
    return html.escape(limpio)


def _etiqueta(valor: str | None, limite: int = 50) -> str:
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


def _estado(publicacion: Publicacion) -> str:
    return ETIQUETAS_ESTADO.get(publicacion.estado, publicacion.estado)


def teclado_tipos() -> InlineKeyboardMarkup:
    """Tipos de publicación que puede crear el prestador."""
    filas = [
        [
            InlineKeyboardButton(
                text=etiqueta,
                callback_data=f"pub:tipo:{tipo}",
            )
        ]
        for tipo, etiqueta in ETIQUETAS_TIPO.items()
    ]
    filas.append([InlineKeyboardButton(text="🏠 Menú principal", callback_data="menu")])
    return InlineKeyboardMarkup(inline_keyboard=filas)


def teclado_municipios(municipios: list[Municipio], tipo: str) -> InlineKeyboardMarkup:
    filas = [
        [
            InlineKeyboardButton(
                text=_etiqueta(municipio.nombre),
                callback_data=f"pub:municipio:{tipo}:{municipio.identificador}",
            )
        ]
        for municipio in municipios[:LIMITE_MUNICIPIOS]
    ]
    filas.append([InlineKeyboardButton(text="🏠 Menú principal", callback_data="menu")])
    return InlineKeyboardMarkup(inline_keyboard=filas)


def teclado_categorias(
    categorias: list[Categoria],
    tipo: str,
    municipio_id: int,
) -> InlineKeyboardMarkup:
    filas = [
        [
            InlineKeyboardButton(
                text=_etiqueta(categoria.nombre),
                callback_data=(f"pub:categoria:{tipo}:{municipio_id}:{categoria.identificador}"),
            )
        ]
        for categoria in categorias[:LIMITE_CATEGORIAS]
    ]
    filas.append([InlineKeyboardButton(text="🏠 Menú principal", callback_data="menu")])
    return InlineKeyboardMarkup(inline_keyboard=filas)


def texto_lista(propias: list[Publicacion], es_admin: bool) -> str:
    if not propias:
        destino = "todavía no hay publicaciones" if es_admin else "aún no tienes publicaciones"
        return f"🏷️ <b>Publicaciones</b>\n\nEn el sistema {destino}."
    if es_admin:
        return (
            f"🏷️ <b>Publicaciones</b>\n\nHay {len(propias)} publicaciones. Elige una para revisarla."
        )
    return (
        "🏷️ <b>Mis publicaciones</b>\n\n"
        f"Tienes {len(propias)} publicaciones. Elige una para editarla o enviarla a validación."
    )


def teclado_lista(propias: list[Publicacion], es_admin: bool) -> InlineKeyboardMarkup:
    filas = [[InlineKeyboardButton(text="➕ Nueva publicación", callback_data="pub:nueva")]]
    for publicacion in propias[:LIMITE_LISTA]:
        filas.append(
            [
                InlineKeyboardButton(
                    text=_etiqueta(f"{publicacion.nombre} · {_estado(publicacion)}", 60),
                    callback_data=f"pub:ver:{publicacion.identificador}",
                )
            ]
        )
    if es_admin:
        filas.append(
            [
                InlineKeyboardButton(
                    text="🛡️ Pendientes de revisión",
                    callback_data="publicaciones:pendientes",
                )
            ]
        )
    filas.append([InlineKeyboardButton(text="🏠 Menú principal", callback_data="menu")])
    return InlineKeyboardMarkup(inline_keyboard=filas)


def texto_detalle(publicacion: Publicacion) -> str:
    lineas = [
        f"🏷️ <b>{_texto(publicacion.nombre)}</b>",
        "",
        f"Estado: <b>{_estado(publicacion)}</b>",
        f"Tipo: {ETIQUETAS_TIPO.get(publicacion.tipo, publicacion.tipo)}",
        f"Municipio: {_texto(publicacion.municipio.nombre)}",
        f"Categoría: {_texto(publicacion.categoria.nombre)}",
        "",
        _texto(publicacion.descripcion, 600),
    ]
    if publicacion.contactos:
        lineas.append("")
        lineas.append("<b>Contactos</b>")
        lineas.extend(
            f"• {_texto(contacto.tipo)}: {_texto(contacto.valor)}"
            for contacto in publicacion.contactos
        )
    if publicacion.imagenes:
        lineas.append("")
        lineas.append(f"🖼️ Imágenes: {len(publicacion.imagenes)}")
    if publicacion.motivo_rechazo:
        lineas.extend(
            [
                "",
                f"❌ <b>Motivo del rechazo:</b> {_texto(publicacion.motivo_rechazo, 300)}",
            ]
        )
    return "\n".join(lineas)


def teclado_detalle(publicacion: Publicacion, es_admin: bool) -> InlineKeyboardMarkup:
    filas: list[list[InlineKeyboardButton]] = []
    identificador = publicacion.identificador
    if publicacion.estado in ("borrador", "rechazado"):
        filas.append(
            [
                InlineKeyboardButton(
                    text="📤 Enviar a validación",
                    callback_data=f"pub:enviar:{identificador}",
                )
            ]
        )
    if publicacion.estado != "archivado":
        filas.append(
            [
                InlineKeyboardButton(
                    text="✏️ Editar datos",
                    callback_data=f"pub:editar:{identificador}",
                ),
                InlineKeyboardButton(
                    text="🖼️ Agregar imagen",
                    callback_data=f"pub:imagen:{identificador}",
                ),
            ]
        )
    if publicacion.imagenes and publicacion.estado != "archivado":
        filas.append(
            [
                InlineKeyboardButton(
                    text="🗑️ Retirar imágenes",
                    callback_data=f"pub:imagenes:{identificador}",
                )
            ]
        )
    if es_admin and publicacion.estado == "publicado":
        filas.append(
            [
                InlineKeyboardButton(
                    text="📦 Archivar",
                    callback_data=f"pub:archivar:{identificador}",
                )
            ]
        )
    filas.append(
        [
            InlineKeyboardButton(
                text="⬅️ Mis publicaciones",
                callback_data="publicaciones:lista",
            ),
            InlineKeyboardButton(text="🏠 Menú", callback_data="menu"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=filas)


def texto_aviso_publicacion(publicacion: Publicacion) -> str:
    return (
        "🛡️ <b>Publicación pendiente de revisión</b>\n\n"
        f"Nombre: <b>{_texto(publicacion.nombre)}</b>\n"
        f"Tipo: {ETIQUETAS_TIPO.get(publicacion.tipo, publicacion.tipo)}\n"
        f"Municipio: {_texto(publicacion.municipio.nombre)}\n"
        f"Prestador: {_texto(_nombre_prestador(publicacion)) or 'Sin prestador'}"
    )


def texto_aprobada_publicacion(publicacion: Publicacion) -> str:
    return (
        "✅ <b>Tu publicación fue aprobada</b>\n\n"
        f"Nombre: <b>{_texto(publicacion.nombre)}</b>\n\n"
        "Ya aparece en el catálogo público."
    )


def texto_rechazada_publicacion(publicacion: Publicacion) -> str:
    return (
        "❌ <b>Tu publicación fue rechazada</b>\n\n"
        f"Nombre: <b>{_texto(publicacion.nombre)}</b>\n"
        f"Motivo: {_texto(publicacion.motivo_rechazo)}\n\n"
        "Corrige los datos desde /publicaciones y vuelve a enviarla."
    )


def texto_archivada_publicacion(publicacion: Publicacion) -> str:
    return (
        "📦 <b>Tu publicación fue archivada</b>\n\n"
        f"Nombre: <b>{_texto(publicacion.nombre)}</b>\n\n"
        "Ya no aparece en el catálogo público."
    )


def texto_pendientes(publicaciones_pendientes: list[Publicacion]) -> str:
    if not publicaciones_pendientes:
        return "No hay publicaciones pendientes de revisión."
    return (
        "🛡️ <b>Publicaciones pendientes</b>\n\n"
        f"Hay {len(publicaciones_pendientes)} en revisión. "
        "Elige una para aprobarla o rechazarla."
    )


def teclado_pendientes(publicaciones_pendientes: list[Publicacion]) -> InlineKeyboardMarkup:
    filas = [
        [
            InlineKeyboardButton(
                text=_etiqueta(
                    f"{publicacion.nombre} · {publicacion.municipio.nombre}",
                    60,
                ),
                callback_data=f"admin:pub:revisar:{publicacion.identificador}",
            )
        ]
        for publicacion in publicaciones_pendientes[:LIMITE_LISTA]
    ]
    filas.append([InlineKeyboardButton(text="🏠 Menú principal", callback_data="menu")])
    return InlineKeyboardMarkup(inline_keyboard=filas)


def teclado_revision(publicacion: Publicacion) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Aprobar",
                    callback_data=f"admin:pub:aprobar:{publicacion.identificador}",
                ),
                InlineKeyboardButton(
                    text="❌ Rechazar",
                    callback_data=f"admin:pub:rechazar:{publicacion.identificador}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="⬅️ Pendientes",
                    callback_data="publicaciones:pendientes",
                )
            ],
        ]
    )


def _nombre_prestador(publicacion: Publicacion) -> str | None:
    if publicacion.prestador is None or publicacion.prestador.usuario is None:
        return None
    return publicacion.prestador.usuario.nombre


def _parsear_contacto(texto: str) -> tuple[str, str]:
    limpio = " ".join(texto.split())
    if ":" in limpio:
        tipo, valor = limpio.split(":", 1)
        tipo = tipo.strip().lower()
        alias = {
            "tel": "telefono",
            "teléfono": "telefono",
            "telefono": "telefono",
            "email": "correo",
            "correo electrónico": "correo",
            "correo electronico": "correo",
            "web": "sitio_web",
            "sitio": "sitio_web",
            "sitio web": "sitio_web",
            "red": "red_social",
            "red social": "red_social",
        }
        return alias.get(tipo, tipo), valor.strip()
    if "@" in limpio and "." in limpio:
        return "correo", limpio
    if limpio.lower().startswith(("http://", "https://")):
        return "sitio_web", limpio
    if sum(caracter.isdigit() for caracter in limpio) >= 7:
        return "telefono", limpio
    return "red_social", limpio


def _fecha(texto: str) -> date | None:
    for formato in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            from datetime import datetime

            return datetime.strptime(texto.strip(), formato).date()
        except ValueError:
            continue
    return None


def crear_router_publicaciones(
    config: Configuracion,
    fabrica_sesiones: FabricaSesiones,
) -> Router:
    """Crea el router de publicaciones propias y moderación."""
    router = Router(name="publicaciones")

    async def _actor(sesion: AsyncSession, telegram: User) -> Usuario:
        return await identidad.resolver_usuario(
            sesion,
            telegram.id,
            telegram.full_name,
            config.identificador_administrador,
        )

    async def _puede_gestionar(actor: Usuario) -> bool:
        if actor.rol == "administrador":
            return True
        return (
            actor.rol == "prestador"
            and actor.prestador is not None
            and actor.prestador.estado == "aprobado"
        )

    async def _mostrar_lista(mensaje: Message, telegram: User) -> None:
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, telegram)
            if roles.rol_visible(config, actor) != "prestador":
                await mensaje.answer(
                    "Cambia al rol prestador con /rol para gestionar tus publicaciones."
                )
                return
            try:
                propias = await publicaciones.listar_propias(sesion, actor)
            except PermisoDenegado:
                await mensaje.answer(
                    "Solo los prestadores aprobados pueden gestionar publicaciones."
                )
                return
            except publicaciones.ErrorPublicacion as error:
                await mensaje.answer(str(error))
                return
            await sesion.commit()
            es_admin = actor.rol == "administrador"
            texto = texto_lista(propias, es_admin)
            teclado = teclado_lista(propias, es_admin)
            if config.url_publica and es_url_miniapp_valida(config.url_publica):
                teclado.inline_keyboard.insert(
                    0,
                    [
                        boton_mini(
                            "🧾 Formulario completo",
                            config.url_publica,
                            "formulario.html",
                        )
                    ],
                )
        await mensaje.answer(texto, reply_markup=teclado)

    async def _mostrar_detalle(mensaje: Message, telegram: User, identificador: int) -> None:
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, telegram)
            try:
                publicacion = await publicaciones.obtener_propia(sesion, actor, identificador)
            except PermisoDenegado:
                await mensaje.answer("No tienes permiso para ver esa publicación.")
                return
            except publicaciones.ErrorPublicacion as error:
                await mensaje.answer(str(error))
                return
            await sesion.commit()
            texto = texto_detalle(publicacion)
            teclado = teclado_detalle(publicacion, actor.rol == "administrador")
        await mensaje.answer(texto, reply_markup=teclado)

    async def _avisar_admin(bot, publicacion: Publicacion) -> None:
        if config.identificador_administrador <= 0:
            registro.warning(
                "No hay administrador configurado; la publicación %s no se notificó.",
                publicacion.identificador,
            )
            return
        await enviar_aviso(
            bot,
            config.identificador_administrador,
            texto_aviso_publicacion(publicacion),
            teclado_revision(publicacion),
        )

    async def _avisar_prestador(bot, publicacion: Publicacion, texto: str) -> None:
        if publicacion.prestador is None or publicacion.prestador.usuario is None:
            return
        await enviar_aviso(
            bot,
            publicacion.prestador.usuario.identificador_telegram,
            texto,
        )

    async def _mostrar_pendientes(mensaje: Message, telegram: User) -> None:
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, telegram)
            if roles.rol_visible(config, actor) != "administrador":
                await mensaje.answer(
                    "Cambia al rol administrador con /rol para moderar publicaciones."
                )
                return
            try:
                pendientes = await publicaciones.listar_pendientes(sesion, actor)
            except PermisoDenegado:
                registro.warning(
                    "Intento denegado de ver publicaciones pendientes: %s",
                    telegram.id,
                )
                await mensaje.answer("Solo el administrador puede revisar publicaciones.")
                return
            await sesion.commit()
            texto = texto_pendientes(pendientes)
            teclado = teclado_pendientes(pendientes) if pendientes else None
        await mensaje.answer(texto, reply_markup=teclado)

    @router.message(Command("publicaciones"))
    async def comando_publicaciones(mensaje: Message) -> None:
        """Lista las publicaciones propias o todas, si es administrador."""
        if mensaje.from_user is not None:
            await _mostrar_lista(mensaje, mensaje.from_user)

    @router.message(Command("formulario"))
    async def comando_formulario(mensaje: Message) -> None:
        """Abre el formulario largo de publicación en la mini aplicación."""
        if mensaje.from_user is None:
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, mensaje.from_user)
            await sesion.commit()
            if roles.rol_visible(config, actor) != "prestador":
                await mensaje.answer("Cambia al rol prestador con /rol para usar el formulario.")
                return
            if not await _puede_gestionar(actor):
                await mensaje.answer("Tu cuenta de prestador debe estar aprobada para publicar.")
                return
        if not es_url_miniapp_valida(config.url_publica):
            await mensaje.answer(
                "El formulario web no está disponible: configura CAFETUR_URL_PUBLICA "
                "con una dirección alcanzable desde Telegram."
            )
            return
        await mensaje.answer(
            "🧾 <b>Formulario completo</b>\n\n"
            "Abre la mini aplicación para registrar la publicación por pasos.",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        boton_mini(
                            "Abrir formulario",
                            config.url_publica,
                            "formulario.html",
                        )
                    ]
                ]
            ),
        )

    @router.message(Command("moderar"))
    async def comando_moderar(mensaje: Message) -> None:
        """Lista las publicaciones pendientes; solo para el administrador."""
        if mensaje.from_user is not None:
            await _mostrar_pendientes(mensaje, mensaje.from_user)

    @router.callback_query(F.data == "publicaciones:lista")
    async def callback_lista(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        if mensaje is not None:
            await _mostrar_lista(mensaje, callback.from_user)

    @router.callback_query(F.data == "publicaciones:pendientes")
    async def callback_pendientes(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        if mensaje is not None:
            await _mostrar_pendientes(mensaje, callback.from_user)

    @router.callback_query(F.data == "pub:nueva")
    async def callback_nueva(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        if mensaje is None:
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            await sesion.commit()
            if roles.rol_visible(config, actor) != "prestador":
                await mensaje.answer("Cambia al rol prestador con /rol para crear publicaciones.")
                return
            if not await _puede_gestionar(actor):
                await mensaje.answer(
                    "Tu cuenta de prestador debe estar aprobada para crear publicaciones."
                )
                return
        await mensaje.answer(
            "🏷️ <b>Nueva publicación</b>\n\n¿Qué tipo de publicación quieres crear?",
            reply_markup=teclado_tipos(),
        )

    @router.callback_query(F.data.startswith("pub:tipo:"))
    async def callback_tipo(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        tipo = (callback.data or "").removeprefix("pub:tipo:")
        if mensaje is None or tipo not in ETIQUETAS_TIPO:
            return
        async with fabrica_sesiones() as sesion:
            municipios = await identidad.listar_municipios_activos(sesion)
        if not municipios:
            await mensaje.answer("No hay municipios disponibles para publicar.")
            return
        await mensaje.answer(
            f"Tipo: <b>{ETIQUETAS_TIPO[tipo]}</b>\n\n¿En qué municipio estará la publicación?",
            reply_markup=teclado_municipios(municipios, tipo),
        )

    @router.callback_query(F.data.startswith("pub:municipio:"))
    async def callback_municipio(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        if mensaje is None:
            return
        partes = (callback.data or "").split(":")
        if len(partes) != 4:
            return
        _, _, tipo, identificador = partes
        if tipo not in ETIQUETAS_TIPO or not identificador.isdigit():
            return
        municipio_id = int(identificador)
        async with fabrica_sesiones() as sesion:
            municipio = await sesion.get(Municipio, municipio_id)
            if municipio is None or not municipio.activo:
                await mensaje.answer("Ese municipio no está disponible.")
                return
            consulta = (
                select(Categoria)
                .where(
                    Categoria.activo.is_(True),
                    or_(Categoria.tipo == tipo, Categoria.tipo.is_(None)),
                )
                .order_by(Categoria.nombre)
            )
            categorias = list((await sesion.scalars(consulta)).all())
            nombre = municipio.nombre
        if not categorias:
            await mensaje.answer("No hay categorías disponibles para ese tipo de publicación.")
            return
        await mensaje.answer(
            f"Municipio: <b>{_texto(nombre)}</b>\n\n¿Qué categoría corresponde?",
            reply_markup=teclado_categorias(categorias, tipo, municipio_id),
        )

    @router.callback_query(F.data.startswith("pub:categoria:"))
    async def callback_categoria(callback: CallbackQuery, state: FSMContext) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        if mensaje is None:
            return
        partes = (callback.data or "").split(":")
        if len(partes) != 5:
            return
        _, _, tipo, municipio, categoria = partes
        if tipo not in ETIQUETAS_TIPO or not municipio.isdigit() or not categoria.isdigit():
            return
        await state.set_state(EstadosPublicacion.nombre)
        await state.set_data(
            {
                "modo": "crear",
                "tipo": tipo,
                "municipio_id": int(municipio),
                "categoria_id": int(categoria),
            }
        )
        await mensaje.answer(
            "Escribe el <b>nombre</b> de la publicación.\n"
            "Debe ser único en el municipio. Usa /cancelar para desistir."
        )

    @router.message(EstadosPublicacion.nombre)
    async def recibir_nombre(mensaje: Message, state: FSMContext) -> None:
        if mensaje.from_user is None:
            return
        nombre = " ".join((mensaje.text or "").split())
        if len(nombre) < 3:
            await mensaje.answer("El nombre debe tener al menos 3 caracteres. Intenta de nuevo.")
            return
        datos = await state.get_data()
        await state.update_data(nombre=nombre)
        await state.set_state(EstadosPublicacion.descripcion)
        if datos.get("modo") == "editar":
            await mensaje.answer("Escribe la nueva <b>descripción</b> (mínimo 10 caracteres).")
        else:
            await mensaje.answer("Escribe una <b>descripción</b> de al menos 10 caracteres.")

    @router.message(EstadosPublicacion.descripcion)
    async def recibir_descripcion(mensaje: Message, state: FSMContext) -> None:
        if mensaje.from_user is None:
            return
        descripcion = " ".join((mensaje.text or "").split())
        if len(descripcion) < 10:
            await mensaje.answer(
                "La descripción debe tener al menos 10 caracteres. Intenta de nuevo."
            )
            return
        datos = await state.get_data()
        await state.update_data(descripcion=descripcion)
        if (
            datos.get("modo") == "crear"
            and datos.get("tipo") == "evento"
            and not datos.get("fecha_inicio")
        ):
            await state.set_state(EstadosPublicacion.fecha_inicio)
            await mensaje.answer(
                "Escribe la <b>fecha de inicio</b> del evento en formato DD/MM/AAAA."
            )
            return
        await state.set_state(EstadosPublicacion.contacto)
        await mensaje.answer(
            "Escribe un <b>canal de contacto</b> con el formato <code>tipo: valor</code>.\n"
            "Ejemplos: <code>telefono: +57 300 123 4567</code>, "
            "<code>correo: hola@negocio.com</code> o "
            "<code>sitio_web: https://minegocio.com</code>."
        )

    @router.message(EstadosPublicacion.fecha_inicio)
    async def recibir_fecha_inicio(mensaje: Message, state: FSMContext) -> None:
        if mensaje.from_user is None:
            return
        fecha = _fecha(mensaje.text or "")
        if fecha is None:
            await mensaje.answer(
                "No entendí la fecha. Usa el formato DD/MM/AAAA, por ejemplo 25/12/2026."
            )
            return
        await state.update_data(fecha_inicio=fecha.isoformat())
        await state.set_state(EstadosPublicacion.contacto)
        await mensaje.answer(
            "Escribe un <b>canal de contacto</b> con el formato <code>tipo: valor</code>.\n"
            "Ejemplos: <code>telefono: +57 300 123 4567</code> o "
            "<code>correo: hola@negocio.com</code>."
        )

    async def _crear_o_editar(
        mensaje: Message,
        state: FSMContext,
        datos: dict,
        contacto_texto: str,
    ) -> None:
        if mensaje.from_user is None:
            return
        tipo_contacto, valor = _parsear_contacto(contacto_texto)
        contacto = ContactoEntrada(tipo=tipo_contacto, valor=valor)

        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, mensaje.from_user)
            try:
                if datos.get("modo") == "editar":
                    publicacion_id = datos.get("publicacion_id")
                    if not isinstance(publicacion_id, int):
                        await mensaje.answer(
                            "La edición se interrumpió. Abre /publicaciones de nuevo."
                        )
                        await state.clear()
                        return
                    actual = await publicaciones.obtener_propia(sesion, actor, publicacion_id)
                    entrada = publicaciones.entrada_desde(actual)
                    entrada.nombre = datos.get("nombre", entrada.nombre)
                    entrada.descripcion = datos.get("descripcion", entrada.descripcion)
                    if contacto_texto.strip().lower() in ("mantener", "conservar", "-"):
                        pass
                    else:
                        entrada.contactos = [contacto]
                    publicacion = await publicaciones.editar_publicacion(
                        sesion, actor, publicacion_id, entrada
                    )
                    aviso_admin = publicacion.estado == "pendiente"
                else:
                    fecha_inicio = datos.get("fecha_inicio")
                    publicacion = await publicaciones.crear_publicacion(
                        sesion,
                        actor,
                        PublicacionEntrada(
                            tipo=datos["tipo"],
                            nombre=datos["nombre"],
                            descripcion=datos["descripcion"],
                            municipio_id=datos["municipio_id"],
                            categoria_id=datos["categoria_id"],
                            contactos=[contacto],
                            fecha_inicio=fecha_inicio,
                        ),
                    )
                    aviso_admin = False
            except PermisoDenegado as error:
                await mensaje.answer(str(error))
                await state.clear()
                return
            except publicaciones.ErrorConflictoPublicacion as error:
                await state.clear()
                await mensaje.answer(f"{error}\n\nAbre /publicaciones para intentar de nuevo.")
                return
            except publicaciones.ErrorPublicacion as error:
                await mensaje.answer(f"{error}\n\nIntenta con otro contacto.")
                return
            await sesion.commit()
            texto = texto_detalle(publicacion)
            teclado = teclado_detalle(publicacion, actor.rol == "administrador")
            if aviso_admin:
                await _avisar_admin(mensaje.bot, publicacion)

        await state.clear()
        await mensaje.answer(texto, reply_markup=teclado)
        if datos.get("modo") == "editar":
            await mensaje.answer(
                "Cambios guardados. Si la publicación estaba publicada, quedó en revisión."
            )

    @router.message(EstadosPublicacion.contacto)
    async def recibir_contacto(mensaje: Message, state: FSMContext) -> None:
        datos = await state.get_data()
        await _crear_o_editar(mensaje, state, datos, mensaje.text or "")

    @router.callback_query(F.data.startswith("pub:ver:"))
    async def callback_ver(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        identificador = _entero(callback.data, "pub:ver:")
        if mensaje is not None and identificador is not None:
            await _mostrar_detalle(mensaje, callback.from_user, identificador)

    @router.callback_query(F.data.startswith("pub:enviar:"))
    async def callback_enviar(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        identificador = _entero(callback.data, "pub:enviar:")
        if mensaje is None or identificador is None:
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            try:
                publicacion = await publicaciones.enviar_a_validacion(sesion, actor, identificador)
            except PermisoDenegado as error:
                await mensaje.answer(str(error))
                return
            except publicaciones.ErrorPublicacion as error:
                await mensaje.answer(str(error))
                return
            await sesion.commit()
            texto = texto_detalle(publicacion)
            teclado = teclado_detalle(publicacion, actor.rol == "administrador")
            await _avisar_admin(callback.bot, publicacion)
        await callback.answer("Publicación enviada a validación")
        await mensaje.answer(texto, reply_markup=teclado)

    @router.callback_query(F.data.startswith("pub:editar:"))
    async def callback_editar(callback: CallbackQuery, state: FSMContext) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        identificador = _entero(callback.data, "pub:editar:")
        if mensaje is None or identificador is None:
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            try:
                publicacion = await publicaciones.obtener_propia(sesion, actor, identificador)
            except PermisoDenegado as error:
                await mensaje.answer(str(error))
                return
            except publicaciones.ErrorPublicacion as error:
                await mensaje.answer(str(error))
                return
            await sesion.commit()
            actual = publicacion.nombre
            if publicacion.estado == "archivado":
                await mensaje.answer("Una publicación archivada no se puede editar.")
                return
        await state.set_state(EstadosPublicacion.nombre)
        await state.set_data({"modo": "editar", "publicacion_id": identificador})
        await mensaje.answer(f"Nombre actual: <b>{_texto(actual)}</b>\n\nEscribe el nuevo nombre.")

    @router.callback_query(F.data.startswith("pub:imagen:"))
    async def callback_imagen(callback: CallbackQuery, state: FSMContext) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        identificador = _entero(callback.data, "pub:imagen:")
        if mensaje is None or identificador is None:
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            try:
                await publicaciones.obtener_propia(sesion, actor, identificador)
            except PermisoDenegado as error:
                await mensaje.answer(str(error))
                return
            except publicaciones.ErrorPublicacion as error:
                await mensaje.answer(str(error))
                return
            await sesion.commit()
        await state.set_state(EstadosPublicacion.imagen)
        await state.set_data({"publicacion_id": identificador})
        await mensaje.answer(
            "Envía una <b>foto</b> en formato JPG, PNG o WebP de máximo 5 MB.\n"
            "Usa /cancelar para desistir."
        )

    @router.message(EstadosPublicacion.imagen, F.photo)
    async def recibir_imagen(mensaje: Message, state: FSMContext) -> None:
        if mensaje.from_user is None or not mensaje.photo:
            return
        datos = await state.get_data()
        identificador = datos.get("publicacion_id")
        if not isinstance(identificador, int):
            await state.clear()
            await mensaje.answer("La carga se interrumpió. Abre /publicaciones de nuevo.")
            return

        try:
            ruta = await medios.guardar_foto_telegram(mensaje.bot, mensaje.photo[-1], config)
        except medios.ErrorMedio as error:
            await mensaje.answer(str(error))
            return

        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, mensaje.from_user)
            try:
                publicacion = await publicaciones.agregar_imagen(sesion, actor, identificador, ruta)
            except (PermisoDenegado, publicaciones.ErrorPublicacion) as error:
                medios.eliminar(ruta, config)
                await mensaje.answer(str(error))
                await state.clear()
                return
            await sesion.commit()
            texto = texto_detalle(publicacion)
            teclado = teclado_detalle(publicacion, actor.rol == "administrador")

        await state.clear()
        await mensaje.answer("🖼️ Imagen agregada.")
        await mensaje.answer(texto, reply_markup=teclado)

    @router.message(EstadosPublicacion.imagen)
    async def recibir_imagen_invalida(mensaje: Message) -> None:
        await mensaje.answer("Envía una foto como archivo de imagen o usa /cancelar.")

    @router.callback_query(F.data.startswith("pub:imagenes:"))
    async def callback_imagenes(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        identificador = _entero(callback.data, "pub:imagenes:")
        if mensaje is None or identificador is None:
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            try:
                publicacion = await publicaciones.obtener_propia(sesion, actor, identificador)
            except (PermisoDenegado, publicaciones.ErrorPublicacion) as error:
                await mensaje.answer(str(error))
                return
            await sesion.commit()
            filas = [
                [
                    InlineKeyboardButton(
                        text=_etiqueta(f"Retirar imagen {imagen.orden + 1}", 40),
                        callback_data=(f"pub:retirar:{identificador}:{imagen.identificador}"),
                    )
                ]
                for imagen in publicacion.imagenes
            ]
            filas.append(
                [InlineKeyboardButton(text="⬅️ Volver", callback_data=f"pub:ver:{identificador}")]
            )
            teclado = InlineKeyboardMarkup(inline_keyboard=filas)
        await mensaje.answer("Elige la imagen que quieres retirar.", reply_markup=teclado)

    @router.callback_query(F.data.startswith("pub:retirar:"))
    async def callback_retirar(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        if mensaje is None:
            return
        partes = (callback.data or "").split(":")
        if len(partes) != 4 or not partes[2].isdigit() or not partes[3].isdigit():
            return
        publicacion_id, imagen_id = int(partes[2]), int(partes[3])
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            try:
                actual = await publicaciones.obtener_propia(sesion, actor, publicacion_id)
                ruta = next(
                    (
                        imagen.ruta
                        for imagen in actual.imagenes
                        if imagen.identificador == imagen_id
                    ),
                    None,
                )
                publicacion = await publicaciones.retirar_imagen(
                    sesion, actor, publicacion_id, imagen_id
                )
            except (PermisoDenegado, publicaciones.ErrorPublicacion) as error:
                await mensaje.answer(str(error))
                return
            await sesion.commit()
            if ruta:
                medios.eliminar(ruta, config)
            texto = texto_detalle(publicacion)
            teclado = teclado_detalle(publicacion, actor.rol == "administrador")
        await mensaje.answer("Imagen retirada.")
        await mensaje.answer(texto, reply_markup=teclado)

    @router.callback_query(F.data.startswith("admin:pub:revisar:"))
    async def callback_revisar(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        identificador = _entero(callback.data, "admin:pub:revisar:")
        if mensaje is None or identificador is None:
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            try:
                publicacion = await publicaciones.obtener_propia(sesion, actor, identificador)
            except PermisoDenegado:
                await mensaje.answer("Solo el administrador puede revisar publicaciones.")
                return
            except publicaciones.ErrorPublicacion as error:
                await mensaje.answer(str(error))
                return
            await sesion.commit()
            if publicacion.estado != "pendiente":
                await mensaje.answer("Esa publicación ya no está pendiente de revisión.")
                return
            texto = texto_detalle(publicacion)
            teclado = teclado_revision(publicacion)
        await mensaje.answer(texto, reply_markup=teclado)

    @router.callback_query(F.data.startswith("admin:pub:aprobar:"))
    async def callback_aprobar(callback: CallbackQuery) -> None:
        identificador = _entero(callback.data, "admin:pub:aprobar:")
        if identificador is None:
            await callback.answer()
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            try:
                publicacion = await publicaciones.aprobar_publicacion(sesion, actor, identificador)
            except PermisoDenegado:
                await callback.answer("Solo el administrador puede aprobar.", show_alert=True)
                return
            except publicaciones.ErrorPublicacion as error:
                await callback.answer(str(error), show_alert=True)
                return
            await sesion.commit()
            texto = texto_detalle(publicacion)
            await _avisar_prestador(
                callback.bot,
                publicacion,
                texto_aprobada_publicacion(publicacion),
            )
        await callback.answer("Publicación aprobada")
        if isinstance(callback.message, Message):
            try:
                await callback.message.edit_text(
                    f"{texto}\n\n✅ <b>Publicada</b>",
                    reply_markup=None,
                )
            except TelegramBadRequest:
                registro.debug("No se pudo editar el mensaje de la publicación aprobada.")

    @router.callback_query(F.data.startswith("admin:pub:rechazar:"))
    async def callback_rechazar(callback: CallbackQuery, state: FSMContext) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        identificador = _entero(callback.data, "admin:pub:rechazar:")
        if mensaje is None or identificador is None:
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            try:
                publicacion = await publicaciones.obtener_propia(sesion, actor, identificador)
            except PermisoDenegado:
                await mensaje.answer("Solo el administrador puede rechazar publicaciones.")
                return
            except publicaciones.ErrorPublicacion as error:
                await mensaje.answer(str(error))
                return
            await sesion.commit()
            if publicacion.estado != "pendiente":
                await mensaje.answer("Esa publicación ya no está pendiente de revisión.")
                return
            nombre = _texto(publicacion.nombre)
        await state.set_state(EstadosPublicacion.motivo_rechazo)
        await state.set_data({"publicacion_id": identificador})
        await mensaje.answer(
            f"Escribe el motivo del rechazo de <b>{nombre}</b>.\n"
            "Se enviará al prestador. Usa /cancelar para desistir."
        )

    @router.message(EstadosPublicacion.motivo_rechazo)
    async def recibir_motivo(mensaje: Message, state: FSMContext) -> None:
        if mensaje.from_user is None:
            return
        datos = await state.get_data()
        identificador = datos.get("publicacion_id")
        if not isinstance(identificador, int):
            await state.clear()
            await mensaje.answer("La revisión se interrumpió. Abre /moderar.")
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, mensaje.from_user)
            try:
                publicacion = await publicaciones.rechazar_publicacion(
                    sesion,
                    actor,
                    identificador,
                    mensaje.text or "",
                )
            except PermisoDenegado as error:
                await mensaje.answer(str(error))
                return
            except publicaciones.ErrorPublicacion as error:
                await mensaje.answer(f"{error}\n\nEscribe el motivo de nuevo.")
                return
            await sesion.commit()
            nombre = _texto(publicacion.nombre)
            await _avisar_prestador(
                mensaje.bot,
                publicacion,
                texto_rechazada_publicacion(publicacion),
            )
        await state.clear()
        await mensaje.answer(f"Rechazo registrado para <b>{nombre}</b>. Se avisó al prestador.")

    @router.callback_query(F.data.startswith("pub:archivar:"))
    async def callback_archivar(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        identificador = _entero(callback.data, "pub:archivar:")
        if mensaje is None or identificador is None:
            return
        teclado = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="📦 Sí, archivar",
                        callback_data=f"pub:archivar_confirmar:{identificador}",
                    ),
                    InlineKeyboardButton(
                        text="Cancelar",
                        callback_data=f"pub:ver:{identificador}",
                    ),
                ]
            ]
        )
        await mensaje.answer(
            "📦 <b>Archivar publicación</b>\n\n"
            "Dejará de aparecer en el catálogo público. ¿Confirmas la operación?",
            reply_markup=teclado,
        )

    @router.callback_query(F.data.startswith("pub:archivar_confirmar:"))
    async def callback_archivar_confirmar(callback: CallbackQuery) -> None:
        identificador = _entero(callback.data, "pub:archivar_confirmar:")
        if identificador is None:
            await callback.answer()
            return
        async with fabrica_sesiones() as sesion:
            actor = await _actor(sesion, callback.from_user)
            try:
                publicacion = await publicaciones.archivar_publicacion(sesion, actor, identificador)
            except PermisoDenegado:
                await callback.answer("Solo el administrador puede archivar.", show_alert=True)
                return
            except publicaciones.ErrorPublicacion as error:
                await callback.answer(str(error), show_alert=True)
                return
            await sesion.commit()
            texto = texto_detalle(publicacion)
            await _avisar_prestador(
                callback.bot,
                publicacion,
                texto_archivada_publicacion(publicacion),
            )
        await callback.answer("Publicación archivada")
        if isinstance(callback.message, Message):
            try:
                await callback.message.edit_text(
                    f"{texto}\n\n📦 <b>Archivada</b>",
                    reply_markup=None,
                )
            except TelegramBadRequest:
                registro.debug("No se pudo editar el mensaje de la publicación archivada.")

    return router
