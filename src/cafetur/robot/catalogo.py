"""Exploración del catálogo público desde el robot de Telegram."""

import html
import logging
from datetime import date

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    ErrorEvent,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..configuracion import Configuracion
from ..esquemas.catalogo import EventoResumen, MunicipioDetalle, PublicacionDetalle
from ..servicios import catalogo, medios
from .miniapp import boton_mini, es_url_miniapp_valida

registro = logging.getLogger(__name__)

ETIQUETAS_TIPO = {
    "atractivo": "Atractivo",
    "establecimiento": "Establecimiento",
    "ruta": "Ruta",
    "evento": "Evento",
}

ETIQUETAS_GRUPO = {
    "atractivo": "Atractivos",
    "establecimiento": "Establecimientos",
    "ruta": "Rutas",
    "evento": "Eventos",
}

ETIQUETAS_CONTACTO = {
    "telefono": "Teléfono",
    "correo": "Correo",
    "sitio_web": "Sitio web",
    "red_social": "Red social",
}

LIMITE_BOTONES = 20
FabricaSesiones = async_sessionmaker[AsyncSession]
Origen = Message | CallbackQuery


def _destino(evento: Origen) -> Message | None:
    """Devuelve el mensaje sobre el que se puede responder."""
    if isinstance(evento, CallbackQuery):
        return evento.message if isinstance(evento.message, Message) else None
    return evento


def _texto(valor: str | None, limite: int = 600) -> str:
    """Recorta y escapa un texto para usarlo en HTML de Telegram."""
    if not valor:
        return ""
    limpio = valor.strip()
    if len(limpio) > limite:
        limpio = limpio[:limite].rstrip() + "…"
    return html.escape(limpio)


def _fecha(valor: str | None) -> str:
    """Convierte una fecha ISO en formato legible."""
    if not valor:
        return ""
    try:
        return date.fromisoformat(valor).strftime("%d/%m/%Y")
    except ValueError:
        return html.escape(valor)


def _precio(valor: float) -> str:
    """Formatea un precio en pesos colombianos."""
    return "$ " + f"{valor:,.0f}".replace(",", ".")


def _identificador(datos: str | None, prefijo: str) -> int | None:
    """Extrae el identificador numérico de los datos de un botón."""
    if not datos or not datos.startswith(f"{prefijo}:"):
        return None
    try:
        return int(datos.split(":", 1)[1])
    except ValueError:
        return None


def _etiqueta(valor: str | None, limite: int = 64) -> str:
    """Recorta el texto de un botón; Telegram no interpreta HTML en la etiqueta."""
    if not valor:
        return ""
    limpio = " ".join(valor.split())
    if len(limpio) > limite:
        limpio = limpio[: limite - 1].rstrip() + "…"
    return limpio


def _boton_volver(destino: str, texto: str) -> list[InlineKeyboardButton]:
    return [InlineKeyboardButton(text=texto, callback_data=destino)]


def _vista_municipio(detalle: MunicipioDetalle) -> tuple[str, InlineKeyboardMarkup]:
    """Construye el texto y los botones de un municipio."""
    lineas = [f"<b>{html.escape(detalle.nombre)}</b>"]
    if detalle.descripcion:
        lineas.append(_texto(detalle.descripcion, 300))

    botones: list[list[InlineKeyboardButton]] = []
    total = 0
    disponibles = sum(len(publicaciones) for publicaciones in detalle.publicaciones.values())
    for tipo in ("atractivo", "establecimiento", "ruta", "evento"):
        if total >= LIMITE_BOTONES:
            break
        publicaciones = detalle.publicaciones.get(tipo, [])
        if not publicaciones:
            continue
        lineas.append(f"\n<b>{ETIQUETAS_GRUPO[tipo]}</b>")
        for publicacion in publicaciones:
            if total >= LIMITE_BOTONES:
                break
            lineas.append(f"• {_texto(publicacion.nombre, 120)}")
            botones.append(
                [
                    InlineKeyboardButton(
                        text=_etiqueta(publicacion.nombre, 60),
                        callback_data=f"publicacion:{publicacion.identificador}",
                    )
                ]
            )
            total += 1

    if total == 0:
        lineas.append("\nEste municipio todavía no tiene publicaciones publicadas.")
    elif disponibles > total:
        lineas.append("\nHay más publicaciones disponibles en este municipio.")

    botones.append(_boton_volver("destinos", "⬅️ Destinos"))
    botones.append(_boton_volver("menu", "🏠 Menú principal"))
    return "\n".join(lineas), InlineKeyboardMarkup(inline_keyboard=botones)


def _vista_publicacion(
    publicacion: PublicacionDetalle,
    url_publica: str | None = None,
) -> tuple[str, InlineKeyboardMarkup]:
    """Construye el texto y los botones de una ficha de detalle."""
    lineas = [
        f"<b>{_texto(publicacion.nombre, 160)}</b>",
        f"{ETIQUETAS_TIPO.get(publicacion.tipo, publicacion.tipo)} "
        f"en {_texto(publicacion.municipio, 120)}",
    ]
    if publicacion.categoria:
        lineas.append(f"Categoría: {_texto(publicacion.categoria, 80)}")
    if publicacion.descripcion:
        lineas.extend(["", _texto(publicacion.descripcion, 700)])

    detalle = publicacion.detalle
    if publicacion.tipo == "atractivo" and detalle.get("tipo_atractivo"):
        lineas.append(f"Tipo de atractivo: {_texto(detalle['tipo_atractivo'], 60)}")
    if publicacion.tipo == "establecimiento":
        if detalle.get("tipo_establecimiento"):
            lineas.append(f"Tipo de establecimiento: {_texto(detalle['tipo_establecimiento'], 60)}")
        if detalle.get("horario"):
            lineas.append(f"Horario: {_texto(detalle['horario'], 160)}")
        if detalle.get("servicios"):
            lineas.append(f"Servicios: {_texto(detalle['servicios'], 300)}")
    if publicacion.tipo == "ruta":
        if detalle.get("duracion"):
            lineas.append(f"Duración: {_texto(detalle['duracion'], 60)}")
        if detalle.get("dificultad"):
            lineas.append(f"Dificultad: {_texto(detalle['dificultad'], 40)}")
        if detalle.get("precio_referencia") is not None:
            lineas.append(f"Precio de referencia: {_precio(detalle['precio_referencia'])}")
    if publicacion.tipo == "evento":
        if detalle.get("fecha_inicio"):
            cuando = f"📅 {_fecha(detalle['fecha_inicio'])}"
            if detalle.get("fecha_fin"):
                cuando += f" al {_fecha(detalle['fecha_fin'])}"
            lineas.append(cuando)
        if detalle.get("lugar"):
            lineas.append(f"Lugar: {_texto(detalle['lugar'], 160)}")

    if publicacion.direccion:
        lineas.append(f"📍 {_texto(publicacion.direccion, 200)}")
    if publicacion.latitud is not None and publicacion.longitud is not None:
        latitud = f"{publicacion.latitud:.6f}"
        longitud = f"{publicacion.longitud:.6f}"
        lineas.append(
            f'🗺️ <a href="https://www.openstreetmap.org/?mlat={latitud}'
            f'&amp;mlon={longitud}#map=16/{latitud}/{longitud}">Ver en el mapa</a>'
        )

    if publicacion.contactos:
        lineas.extend(["", "<b>Contacto</b>"])
        for contacto in publicacion.contactos:
            etiqueta = ETIQUETAS_CONTACTO.get(contacto.tipo, contacto.tipo)
            lineas.append(f"{etiqueta}: {_texto(contacto.valor, 200)}")

    botones: list[list[InlineKeyboardButton]] = []
    if url_publica and es_url_miniapp_valida(url_publica):
        if publicacion.imagenes or publicacion.imagen_principal:
            botones.append(
                [
                    boton_mini(
                        "🖼️ Galería",
                        url_publica,
                        f"galeria.html?id={publicacion.identificador}",
                    )
                ]
            )
        if publicacion.latitud is not None and publicacion.longitud is not None:
            botones.append(
                [
                    boton_mini(
                        "🗺️ Ver mapa",
                        url_publica,
                        f"mapa.html?id={publicacion.identificador}",
                    )
                ]
            )
    if publicacion.prestador_id is not None:
        botones.append(
            [
                InlineKeyboardButton(
                    text="✉️ Pedir información",
                    callback_data=f"sol:info:{publicacion.identificador}",
                )
            ]
        )
        if publicacion.tipo in ("establecimiento", "ruta", "evento"):
            botones.append(
                [
                    InlineKeyboardButton(
                        text="📅 Reservar",
                        callback_data=f"sol:reserva:{publicacion.identificador}",
                    )
                ]
            )
    botones.append(
        _boton_volver(
            f"municipio:{publicacion.municipio_id}",
            "⬅️ Volver al municipio",
        )
    )
    if publicacion.tipo == "evento":
        botones.append(_boton_volver("agenda", "📅 Agenda de eventos"))
    botones.append(_boton_volver("menu", "🏠 Menú principal"))
    return "\n".join(lineas), InlineKeyboardMarkup(inline_keyboard=botones)


def _vista_agenda(eventos: list[EventoResumen]) -> tuple[str, InlineKeyboardMarkup]:
    """Construye el texto y los botones de la agenda de eventos."""
    lineas = ["<b>Agenda de eventos</b>"]
    botones: list[list[InlineKeyboardButton]] = []
    for evento in eventos[:LIMITE_BOTONES]:
        cuando = _fecha(evento.fecha_inicio.isoformat())
        if evento.fecha_fin:
            cuando += f" al {_fecha(evento.fecha_fin.isoformat())}"
        lineas.append(f"\n<b>{_texto(evento.nombre, 160)}</b>")
        lineas.append(f"📅 {cuando} · {_texto(evento.municipio, 120)}")
        if evento.lugar:
            lineas.append(f"📍 {_texto(evento.lugar, 160)}")
        botones.append(
            [
                InlineKeyboardButton(
                    text=_etiqueta(evento.nombre),
                    callback_data=f"publicacion:{evento.identificador}",
                )
            ]
        )

    if len(eventos) > LIMITE_BOTONES:
        lineas.append("\nHay más eventos próximos publicados.")

    botones.append(_boton_volver("menu", "🏠 Menú principal"))
    return "\n".join(lineas), InlineKeyboardMarkup(inline_keyboard=botones)


def crear_router_catalogo(
    config: Configuracion,
    fabrica_sesiones: FabricaSesiones,
) -> Router:
    """Crea el router que permite explorar el catálogo desde Telegram."""
    router = Router(name="catalogo")

    async def mostrar_destinos(mensaje: Message) -> None:
        async with fabrica_sesiones() as sesion:
            municipios = await catalogo.listar_municipios(sesion)

        if not municipios:
            await mensaje.answer("Todavía no hay destinos publicados.")
            return

        botones = [
            [
                InlineKeyboardButton(
                    text=f"{municipio.nombre} ({municipio.total_publicaciones})"[:64],
                    callback_data=f"municipio:{municipio.identificador}",
                )
            ]
            for municipio in municipios[:LIMITE_BOTONES]
        ]
        botones.append(_boton_volver("menu", "🏠 Menú principal"))
        await mensaje.answer(
            "<b>Destinos del Eje Cafetero</b>\n\nElige un municipio para explorar su catálogo.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=botones),
        )

    async def mostrar_agenda(mensaje: Message) -> None:
        async with fabrica_sesiones() as sesion:
            eventos = await catalogo.listar_eventos(sesion)

        if not eventos:
            await mensaje.answer(
                "No hay eventos próximos publicados en este momento.",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[_boton_volver("menu", "🏠 Menú principal")]
                ),
            )
            return

        texto, teclado = _vista_agenda(eventos)
        await mensaje.answer(texto, reply_markup=teclado)

    async def mostrar_municipio(mensaje: Message, identificador: int) -> None:
        async with fabrica_sesiones() as sesion:
            detalle = await catalogo.obtener_municipio(sesion, identificador)

        if detalle is None:
            await mensaje.answer("Ese municipio ya no está disponible.")
            return

        texto, teclado = _vista_municipio(detalle)
        await mensaje.answer(texto, reply_markup=teclado)

    async def mostrar_publicacion(mensaje: Message, identificador: int) -> None:
        async with fabrica_sesiones() as sesion:
            detalle = await catalogo.obtener_publicacion(sesion, identificador)

        if detalle is None:
            await mensaje.answer("Esa publicación ya no está disponible.")
            return

        texto, teclado = _vista_publicacion(detalle, config.url_publica)
        imagen = detalle.imagen_principal
        foto: str | FSInputFile | None = None
        if imagen and imagen.startswith(("http://", "https://")):
            foto = imagen
        elif imagen and imagen.startswith("/medios/"):
            ruta = medios.ruta_absoluta(imagen, config)
            if ruta is not None and ruta.exists():
                foto = FSInputFile(ruta)
        if foto is not None:
            try:
                await mensaje.answer_photo(
                    photo=foto,
                    caption=texto[:1000],
                    reply_markup=teclado,
                )
                return
            except TelegramBadRequest:
                registro.warning("No se pudo enviar la imagen %s", imagen)

        await mensaje.answer(texto, reply_markup=teclado)

    @router.message(Command("destinos"))
    async def comando_destinos(mensaje: Message) -> None:
        await mostrar_destinos(mensaje)

    @router.message(Command("agenda"))
    @router.message(Command("eventos"))
    async def comando_agenda(mensaje: Message) -> None:
        await mostrar_agenda(mensaje)

    @router.callback_query(F.data == "destinos")
    async def callback_destinos(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        if mensaje is not None:
            await mostrar_destinos(mensaje)

    @router.callback_query(F.data == "agenda")
    async def callback_agenda(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        if mensaje is not None:
            await mostrar_agenda(mensaje)

    @router.callback_query(F.data.startswith("municipio:"))
    async def callback_municipio(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        identificador = _identificador(callback.data, "municipio")
        if mensaje is not None and identificador is not None:
            await mostrar_municipio(mensaje, identificador)

    @router.callback_query(F.data.startswith("publicacion:"))
    async def callback_publicacion(callback: CallbackQuery) -> None:
        await callback.answer()
        mensaje = _destino(callback)
        identificador = _identificador(callback.data, "publicacion")
        if mensaje is not None and identificador is not None:
            await mostrar_publicacion(mensaje, identificador)

    @router.errors()
    async def manejar_error(evento: ErrorEvent) -> None:
        registro.error(
            "Falló una consulta del catálogo desde el robot",
            exc_info=evento.exception,
        )
        actualizacion = evento.update
        if isinstance(actualizacion, CallbackQuery):
            destino = _destino(actualizacion)
        elif isinstance(actualizacion, Message):
            destino = actualizacion
        else:
            destino = None

        if destino is not None:
            await destino.answer(
                "No pude consultar el catálogo en este momento. Intenta de nuevo en unos segundos."
            )

    return router
