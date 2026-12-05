"""Almacenamiento local de imágenes para las publicaciones.

Cumple la decisión DA-08: los medios quedan detrás de un adaptador. En el
curso se guardan en disco y se sirven bajo `/medios`; el adaptador puede
sustituirse por un servicio externo sin cambiar el dominio.
"""

from __future__ import annotations

import logging
from pathlib import Path
from uuid import uuid4

from aiogram import Bot
from aiogram.types import PhotoSize

from ..configuracion import Configuracion

registro = logging.getLogger(__name__)

TIPOS_PERMITIDOS = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
TAMANO_MAXIMO = 5 * 1024 * 1024
PREFIJO_PUBLICO = "/medios/"


class ErrorMedio(Exception):
    """La imagen no se pudo validar o guardar."""


def directorio(config: Configuracion) -> Path:
    """Devuelve el directorio de medios, creándolo si hace falta."""
    ruta = Path(config.directorio_medios)
    ruta.mkdir(parents=True, exist_ok=True)
    return ruta


def ruta_absoluta(ruta_publica: str, config: Configuracion) -> Path | None:
    """Traduce `/medios/archivo` a una ruta del disco, sin permitir escapes."""
    if not ruta_publica.startswith(PREFIJO_PUBLICO):
        return None
    nombre = ruta_publica[len(PREFIJO_PUBLICO) :]
    if not nombre or "/" in nombre or "\\" in nombre or nombre in (".", ".."):
        return None
    return directorio(config) / nombre


async def guardar_foto_telegram(bot: Bot, foto: PhotoSize, config: Configuracion) -> str:
    """Descarga una foto de Telegram y devuelve su ruta pública."""
    try:
        archivo = await bot.get_file(foto.file_id)
    except Exception as error:  # La sesión de Telegram puede fallar de muchas formas.
        registro.warning("No se pudo consultar la foto %s: %s", foto.file_id, error)
        raise ErrorMedio("No pude descargar la imagen. Intenta de nuevo.") from error

    if archivo.file_size is not None and archivo.file_size > TAMANO_MAXIMO:
        raise ErrorMedio("La imagen supera el máximo de 5 MB.")

    extension = Path(archivo.file_path or "").suffix.lower()
    if extension not in TIPOS_PERMITIDOS:
        raise ErrorMedio("Formato no admitido. Usa una imagen JPG, PNG o WebP.")

    nombre = f"{uuid4().hex}{extension}"
    destino = directorio(config) / nombre
    try:
        await bot.download(archivo, destination=destino)
    except Exception as error:
        registro.warning("No se pudo guardar la foto %s: %s", foto.file_id, error)
        destino.unlink(missing_ok=True)
        raise ErrorMedio("No pude guardar la imagen. Intenta de nuevo.") from error
    return f"{PREFIJO_PUBLICO}{nombre}"


def eliminar(ruta_publica: str, config: Configuracion) -> None:
    """Elimina un archivo de medios si existe."""
    ruta = ruta_absoluta(ruta_publica, config)
    if ruta is not None:
        ruta.unlink(missing_ok=True)
