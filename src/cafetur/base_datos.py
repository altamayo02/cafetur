"""Motor, fábrica de sesiones y dependencia de sesión para la base de datos."""

from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from .configuracion import Configuracion


def crear_motor(config: Configuracion) -> AsyncEngine:
    """Crea el motor asíncrono según la dirección configurada."""
    opciones: dict = {"echo": False, "pool_pre_ping": True}

    if config.base_datos.startswith("sqlite"):
        opciones["connect_args"] = {"check_same_thread": False}
        if ":memory:" in config.base_datos:
            opciones["poolclass"] = StaticPool

    return create_async_engine(config.base_datos, **opciones)


def crear_fabrica_sesiones(motor: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Crea la fábrica de sesiones asociada al motor."""
    return async_sessionmaker(motor, expire_on_commit=False)


async def obtener_sesion(request: Request) -> AsyncIterator[AsyncSession]:
    """Dependencia que entrega una sesión por petición."""
    fabrica: async_sessionmaker[AsyncSession] = request.app.state.fabrica_sesiones
    async with fabrica() as sesion:
        yield sesion
