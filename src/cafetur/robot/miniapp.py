"""Botones que abren las mini aplicaciones de Cafetur."""

from urllib.parse import urlparse

from aiogram.types import InlineKeyboardButton, WebAppInfo

HOSTS_INVALIDOS = frozenset({"localhost", "127.0.0.1", "0.0.0.0", "::1"})


def es_url_miniapp_valida(url_publica: str) -> bool:
    """Indica si la URL puede usarse en un botón de Telegram.

    Telegram rechaza ``localhost`` y direcciones equivalentes. Una dirección
    LAN o pública sí es válida como enlace normal.
    """
    if not url_publica or not url_publica.strip():
        return False
    partes = urlparse(url_publica.strip())
    if partes.scheme not in ("http", "https"):
        return False
    host = (partes.hostname or "").lower().rstrip(".")
    if not host or host in HOSTS_INVALIDOS or host.endswith(".localhost"):
        return False
    return True


def boton_mini(
    texto: str,
    url_publica: str,
    ruta: str,
) -> InlineKeyboardButton | None:
    """Crea el botón de una mini aplicación.

    Con HTTPS se abre dentro de Telegram como ``web_app``. Con una URL HTTP
    válida se devuelve un enlace explícitamente marcado como externo. Las URLs
    locales o inválidas devuelven ``None`` para que el llamador omita el botón.
    """
    if not es_url_miniapp_valida(url_publica):
        return None
    base = url_publica.rstrip("/")
    url = f"{base}/mini/{ruta.lstrip('/')}"
    if base.lower().startswith("https://"):
        return InlineKeyboardButton(text=texto, web_app=WebAppInfo(url=url))
    return InlineKeyboardButton(text=f"🌐 {texto} (externo)", url=url)
