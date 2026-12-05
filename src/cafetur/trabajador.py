"""Trabajador de Cafetur: vencimientos y entrega de la bandeja de salida."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from .base_datos import crear_fabrica_sesiones, crear_motor
from .configuracion import Configuracion, obtener_configuracion
from .registro import configurar_registro
from .robot.avisos import enviar_aviso
from .servicios import avisos, solicitudes

registro = logging.getLogger(__name__)

FabricaSesiones = async_sessionmaker[AsyncSession]
INTERVALO_SEGUNDOS = 60


async def procesar_una_vez(
    bot: Bot,
    fabrica_sesiones: FabricaSesiones,
    limite: int = 50,
    ahora: datetime | None = None,
    omitir_telegram_id: int | None = None,
) -> tuple[int, int, int]:
    """Marca vencimientos y entrega avisos pendientes.

    Devuelve la cantidad de solicitudes vencidas, avisos enviados y avisos
    fallidos. Está pensado para pruebas y para el bucle del trabajador.
    """

    async def enviar(destinatario: int, texto: str) -> bool:
        return await enviar_aviso(bot, destinatario, texto)

    async with fabrica_sesiones() as sesion:
        vencidas = await solicitudes.marcar_vencidas(sesion, ahora)
        enviados, fallidos = await avisos.despachar_pendientes(
            sesion,
            enviar,
            limite,
            omitir_telegram_id=omitir_telegram_id,
        )
        await sesion.commit()
    return len(vencidas), enviados, fallidos


async def ejecutar_bucle(
    bot: Bot,
    fabrica_sesiones: FabricaSesiones,
    intervalo: int = INTERVALO_SEGUNDOS,
    omitir_telegram_id: int | None = None,
) -> None:
    """Procesa vencimientos y avisos cada cierto intervalo."""
    while True:
        try:
            vencidas, enviados, fallidos = await procesar_una_vez(
                bot,
                fabrica_sesiones,
                omitir_telegram_id=omitir_telegram_id,
            )
            if vencidas or enviados or fallidos:
                registro.info(
                    "Trabajador: %s vencidas, %s avisos enviados, %s fallidos",
                    vencidas,
                    enviados,
                    fallidos,
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            registro.exception("El trabajador falló en un ciclo; se reintentará.")
        await asyncio.sleep(intervalo)


def ejecutar_trabajador() -> None:
    """Punto de entrada del proceso trabajador."""
    config = obtener_configuracion()
    configurar_registro(config.nivel_registro)
    if not config.token_telegram_configurado:
        raise SystemExit("Falta CAFETUR_TOKEN_TELEGRAM para iniciar el trabajador.")
    asyncio.run(_ejecutar(config))


async def _ejecutar(config: Configuracion) -> None:
    motor = crear_motor(config)
    fabrica_sesiones = crear_fabrica_sesiones(motor)
    robot = Bot(
        token=config.token_telegram,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    registro.info("Trabajador iniciado")
    omitir = config.identificador_administrador if config.es_desarrollo else None
    try:
        await ejecutar_bucle(robot, fabrica_sesiones, omitir_telegram_id=omitir)
    finally:
        await robot.session.close()
        await motor.dispose()


if __name__ == "__main__":
    ejecutar_trabajador()
