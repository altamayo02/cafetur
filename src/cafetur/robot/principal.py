"""Robot de Telegram: creación, sondeo y registro del webhook."""

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from ..configuracion import Configuracion, obtener_configuracion
from ..registro import configurar_registro
from .manejadores import router as router_principal

registro = logging.getLogger(__name__)


def crear_robot(config: Configuracion) -> tuple[Bot, Dispatcher]:
    """Crea el robot y el despachador con los manejadores registrados."""
    robot = Bot(
        token=config.token_telegram,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    despachador = Dispatcher()
    despachador.include_router(router_principal)
    return robot, despachador


def ejecutar_sondeo() -> None:
    """Punto de entrada para desarrollo: recibe actualizaciones por sondeo."""
    config = obtener_configuracion()
    configurar_registro(config.nivel_registro)

    if not config.token_telegram_configurado:
        raise SystemExit("Falta CAFETUR_TOKEN_TELEGRAM para iniciar el robot.")

    asyncio.run(_ejecutar_sondeo(config))


async def _ejecutar_sondeo(config: Configuracion) -> None:
    robot, despachador = crear_robot(config)
    try:
        registro.info("Robot iniciado en modo sondeo")
        await despachador.start_polling(robot)
    finally:
        await robot.session.close()


def configurar_webhook() -> None:
    """Registra el webhook del robot ante Telegram."""
    config = obtener_configuracion()
    configurar_registro(config.nivel_registro)

    if not config.token_telegram_configurado:
        raise SystemExit("Falta CAFETUR_TOKEN_TELEGRAM.")
    if not config.secreto_webhook:
        raise SystemExit("Falta CAFETUR_SECRETO_WEBHOOK.")

    asyncio.run(_registrar_webhook(config))


async def _registrar_webhook(config: Configuracion) -> None:
    robot, _ = crear_robot(config)
    try:
        direccion = f"{config.url_publica.rstrip('/')}/telegram/webhook"
        await robot.set_webhook(direccion, secret_token=config.secreto_webhook)
        registro.info("Webhook registrado en %s", direccion)
    finally:
        await robot.session.close()
