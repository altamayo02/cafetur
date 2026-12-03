"""Manejadores de los comandos del robot."""

from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

router = Router(name="principal")


@router.message(CommandStart())
@router.message(Command("inicio"))
async def iniciar(mensaje: Message) -> None:
    """Mensaje de bienvenida."""
    await mensaje.answer(
        "¡Bienvenido a Cafetur!\n\n"
        "Descubre destinos, atractivos, establecimientos, rutas y eventos "
        "de Manizales y los municipios del Eje Cafetero.\n\n"
        "Usa /ayuda para ver los comandos disponibles."
    )


@router.message(Command("ayuda"))
async def ayuda(mensaje: Message) -> None:
    """Lista los comandos disponibles."""
    await mensaje.answer(
        "Comandos disponibles:\n/inicio — comenzar\n/ayuda — esta ayuda\n/salud — estado del robot"
    )


@router.message(Command("salud"))
async def salud(mensaje: Message) -> None:
    """Confirma que el robot está operativo."""
    await mensaje.answer("El robot está en funcionamiento.")
