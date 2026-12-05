"""Botones que abren las mini aplicaciones de Cafetur."""

from aiogram.types import InlineKeyboardButton, WebAppInfo


def boton_mini(texto: str, url_publica: str, ruta: str) -> InlineKeyboardButton:
    """Crea un botón web para una página de la mini aplicación.

    Telegram exige HTTPS para los botones ``web_app``. En desarrollo con una
    URL HTTP se usa un botón de enlace normal para no romper el mensaje.
    """
    base = url_publica.rstrip("/")
    url = f"{base}/mini/{ruta.lstrip('/')}"
    if base.lower().startswith("https://"):
        return InlineKeyboardButton(text=texto, web_app=WebAppInfo(url=url))
    return InlineKeyboardButton(text=texto, url=url)
