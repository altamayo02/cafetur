"""Envío de avisos por Telegram con registro de fallos."""

import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import InlineKeyboardMarkup

registro = logging.getLogger(__name__)


async def enviar_aviso(
    bot: Bot,
    identificador_telegram: int,
    texto: str,
    teclado: InlineKeyboardMarkup | None = None,
) -> bool:
    """Envía un aviso y devuelve si se pudo entregar.

    Un usuario puede haber bloqueado el robot o no haberlo iniciado nunca;
    en ese caso se registra el fallo y la operación principal continúa.
    """
    if not identificador_telegram:
        registro.warning("Aviso sin destinatario: no hay identificador de Telegram.")
        return False
    try:
        await bot.send_message(
            identificador_telegram,
            texto,
            reply_markup=teclado,
            disable_web_page_preview=True,
        )
        return True
    except TelegramAPIError as error:
        registro.warning(
            "No se pudo enviar el aviso a %s: %s",
            identificador_telegram,
            error,
        )
        return False
