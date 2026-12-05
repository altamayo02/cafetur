"""Entrega de avisos respetando el rol simulado del administrador."""

from __future__ import annotations

from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..configuracion import Configuracion
from ..servicios import avisos
from . import roles
from .avisos import enviar_aviso

FabricaSesiones = async_sessionmaker[AsyncSession]


async def despachar_avisos(
    bot: Bot,
    config: Configuracion,
    fabrica_sesiones: FabricaSesiones,
    limite: int = 50,
) -> tuple[int, int]:
    """Entrega los avisos aplicables al rol simulado actual."""
    roles_por_telegram: dict[int, str] = {}
    rol_admin = roles.rol_simulado(config, config.identificador_administrador)
    if rol_admin is not None and config.identificador_administrador:
        roles_por_telegram[config.identificador_administrador] = rol_admin

    async def enviar(destinatario: int, texto: str) -> bool:
        return await enviar_aviso(bot, destinatario, texto)

    async with fabrica_sesiones() as sesion:
        resultado = await avisos.despachar_pendientes(
            sesion,
            enviar,
            limite,
            roles_por_telegram=roles_por_telegram or None,
        )
        await sesion.commit()
        return resultado
