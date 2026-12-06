"""Robot de Telegram: creación, sondeo y registro del webhook."""

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..base_datos import crear_fabrica_sesiones, crear_motor
from ..configuracion import Configuracion, obtener_configuracion
from ..registro import configurar_registro
from ..servicios.asistente import Asistente
from .asistente import crear_router_asistente
from .catalogo import crear_router_catalogo
from .comandos import identificadores_prestadores, publicar_comandos
from .compuertas import CompuertaRol
from .manejadores import crear_router_principal
from .prestadores import crear_router_prestadores
from .publicaciones import crear_router_publicaciones
from .reportes import crear_router_reportes
from .solicitudes import crear_router_solicitudes

registro = logging.getLogger(__name__)


def crear_robot(
    config: Configuracion,
    fabrica_sesiones: async_sessionmaker[AsyncSession],
    asistente: Asistente | None = None,
) -> tuple[Bot, Dispatcher]:
    """Crea el robot y el despachador con los manejadores registrados."""
    robot = Bot(
        token=config.token_telegram,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    despachador = Dispatcher()
    despachador.include_router(crear_router_principal(config, fabrica_sesiones))
    despachador.include_router(crear_router_prestadores(config, fabrica_sesiones))
    despachador.include_router(crear_router_publicaciones(config, fabrica_sesiones))
    despachador.include_router(crear_router_solicitudes(config, fabrica_sesiones))
    despachador.include_router(crear_router_reportes(config, fabrica_sesiones))
    despachador.include_router(crear_router_catalogo(config, fabrica_sesiones))
    despachador.include_router(
        crear_router_asistente(config, fabrica_sesiones, asistente=asistente)
    )

    compuerta = CompuertaRol(config)
    despachador.message.outer_middleware(compuerta)
    despachador.callback_query.outer_middleware(compuerta)
    return robot, despachador


def ejecutar_sondeo() -> None:
    """Punto de entrada para desarrollo: recibe actualizaciones por sondeo."""
    config = obtener_configuracion()
    configurar_registro(config.nivel_registro)

    if not config.token_telegram_configurado:
        raise SystemExit("Falta CAFETUR_TOKEN_TELEGRAM para iniciar el robot.")

    asyncio.run(_ejecutar_sondeo(config))


async def _ejecutar_sondeo(config: Configuracion) -> None:
    motor = crear_motor(config)
    fabrica_sesiones = crear_fabrica_sesiones(motor)
    robot, despachador = crear_robot(config, fabrica_sesiones)
    try:
        prestadores = await identificadores_prestadores(fabrica_sesiones)
        await publicar_comandos(robot, config, prestadores)
        registro.info("Robot iniciado en modo sondeo")
        await despachador.start_polling(robot)
    finally:
        await robot.session.close()
        await motor.dispose()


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
    motor = crear_motor(config)
    fabrica_sesiones = crear_fabrica_sesiones(motor)
    robot = Bot(
        token=config.token_telegram,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    try:
        direccion = f"{config.url_publica.rstrip('/')}/telegram/webhook"
        await robot.set_webhook(direccion, secret_token=config.secreto_webhook)
        prestadores = await identificadores_prestadores(fabrica_sesiones)
        await publicar_comandos(robot, config, prestadores)
        registro.info("Webhook registrado en %s", direccion)
    finally:
        await robot.session.close()
        await motor.dispose()
