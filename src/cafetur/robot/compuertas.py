"""Compuerta de rol simulado para las actualizaciones del robot."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from ..configuracion import Configuracion
from . import roles

ETIQUETAS_ROL = {
    "visitante": "Visitante",
    "prestador": "Prestador",
    "administrador": "Administrador",
}

COMANDOS_COMUNES = frozenset(
    {
        "inicio",
        "start",
        "destinos",
        "agenda",
        "eventos",
        "cuenta",
        "ayuda",
        "salud",
        "cancelar",
        "solicitudes",
        "bandeja",
        "rol",
    }
)
COMANDOS_POR_ROL: dict[str, frozenset[str]] = {
    "visitante": frozenset({"prestador"}),
    "prestador": frozenset({"publicaciones", "formulario"}),
    "administrador": frozenset({"pendientes", "moderar", "autoaceptadas", "reportes", "responder"}),
}

CALLBACKS_COMUNES = (
    "menu",
    "cuenta",
    "destinos",
    "agenda",
    "municipio:",
    "publicacion:",
    "rol:",
    "sol:ver:",
    "sol:mias",
    "asistente:admin",
)
CALLBACKS_POR_ROL: dict[str, tuple[str, ...]] = {
    "visitante": (
        "prestador:solicitar",
        "prestador:municipio:",
        "sol:info:",
        "sol:reserva:",
        "sol:cancelar:",
    ),
    "prestador": (
        "publicaciones:lista",
        "pub:",
        "sol:bandeja",
        "sol:tomar:",
        "sol:aceptar:",
        "sol:rechazar:",
        "sol:responder_info:",
    ),
    "administrador": (
        "prestador:pendientes",
        "publicaciones:pendientes",
        "admin:",
        "sol:auto",
        "sol:todas",
        "sol:aprobar:",
        "sol:anular:",
        "pub:archivar",
        "reporte:",
    ),
}


def _rol_de_comando(comando: str) -> str | None:
    for rol, comandos in COMANDOS_POR_ROL.items():
        if comando in comandos:
            return rol
    return None


def _rol_de_callback(datos: str) -> str | None:
    for rol, prefijos in CALLBACKS_POR_ROL.items():
        if datos.startswith(prefijos):
            return rol
    return None


def _texto_denegado(rol: str | None) -> str:
    if rol is None:
        return "Ese comando no está disponible en este rol. Usa /rol para cambiar."
    return f"Ese comando pertenece al rol {ETIQUETAS_ROL[rol]}. Cambia al rol {rol} con /rol."


def _comando(texto: str) -> str:
    return texto[1:].split()[0].split("@")[0].lower()


def _callback_permitido(datos: str, rol: str) -> bool:
    if datos.startswith(CALLBACKS_COMUNES):
        return True
    if datos.startswith(CALLBACKS_POR_ROL[rol]):
        return True
    return _rol_de_callback(datos) is None


class CompuertaRol(BaseMiddleware):
    """Bloquea comandos y botones que no corresponden al rol simulado."""

    def __init__(self, config: Configuracion) -> None:
        self.config = config

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        usuario = data.get("event_from_user")
        if usuario is None:
            return await handler(event, data)
        rol = roles.rol_simulado(self.config, usuario.id)
        if rol is None:
            return await handler(event, data)

        if isinstance(event, Message) and event.text and event.text.startswith("/"):
            comando = _comando(event.text)
            if comando not in COMANDOS_COMUNES and comando not in COMANDOS_POR_ROL[rol]:
                await event.answer(_texto_denegado(_rol_de_comando(comando)))
                return None

        if isinstance(event, CallbackQuery):
            datos = event.data or ""
            if not _callback_permitido(datos, rol):
                await event.answer(
                    _texto_denegado(_rol_de_callback(datos)),
                    show_alert=True,
                )
                return None

        return await handler(event, data)
