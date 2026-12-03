"""Manejadores de los comandos del robot."""

from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

BIENVENIDA = (
    "¡Bienvenido a Cafetur!\n\n"
    "Descubre destinos, atractivos, establecimientos, rutas y eventos "
    "de Manizales y los municipios del Eje Cafetero.\n\n"
    "Usa /ayuda para ver los comandos disponibles."
)


def teclado_principal() -> InlineKeyboardMarkup:
    """Teclado con las acciones principales del robot."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🏞️ Destinos", callback_data="destinos")],
            [InlineKeyboardButton(text="📅 Agenda de eventos", callback_data="agenda")],
        ]
    )


async def enviar_menu(mensaje: Message) -> None:
    """Envía el mensaje de bienvenida con el menú principal."""
    await mensaje.answer(BIENVENIDA, reply_markup=teclado_principal())


def crear_router_principal() -> Router:
    """Crea el router con los comandos generales del robot."""
    router = Router(name="principal")

    @router.message(CommandStart())
    @router.message(Command("inicio"))
    async def iniciar(mensaje: Message) -> None:
        """Mensaje de bienvenida."""
        await enviar_menu(mensaje)

    @router.message(Command("ayuda"))
    async def ayuda(mensaje: Message) -> None:
        """Lista los comandos disponibles."""
        await mensaje.answer(
            "Comandos disponibles:\n"
            "/inicio — menú principal\n"
            "/destinos — explorar por municipio\n"
            "/agenda — próximos eventos\n"
            "/ayuda — esta ayuda\n"
            "/salud — estado del robot"
        )

    @router.message(Command("salud"))
    async def salud(mensaje: Message) -> None:
        """Confirma que el robot está operativo."""
        await mensaje.answer("El robot está en funcionamiento.")

    return router
