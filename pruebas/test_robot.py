"""Pruebas de la creación del robot."""

import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from cafetur.configuracion import Configuracion
from cafetur.robot.principal import crear_robot


def _fabrica():
    motor = create_async_engine("sqlite+aiosqlite:///:memory:")
    return motor, async_sessionmaker(motor)


def test_crear_robot_registra_manejadores() -> None:
    config = Configuracion(token_telegram="123456:ABCDEF")
    motor, fabrica_sesiones = _fabrica()
    robot, despachador = crear_robot(config, fabrica_sesiones)

    try:
        nombres = {ruta.name for ruta in despachador.sub_routers}
        assert {"principal", "prestadores", "catalogo"} <= nombres
    finally:

        async def cerrar() -> None:
            await robot.session.close()
            await motor.dispose()

        asyncio.run(cerrar())


def test_crear_robot_registra_catalogo() -> None:
    config = Configuracion(token_telegram="123456:ABCDEF")
    motor, fabrica_sesiones = _fabrica()
    robot, despachador = crear_robot(config, fabrica_sesiones)

    try:
        nombres = {ruta.name for ruta in despachador.sub_routers}
        assert {"principal", "catalogo"} <= nombres
        catalogo_router = next(ruta for ruta in despachador.sub_routers if ruta.name == "catalogo")
        manejadores = {
            manejador.callback.__name__ for manejador in catalogo_router.callback_query.handlers
        }
        assert {
            "callback_destinos",
            "callback_agenda",
            "callback_municipio",
            "callback_publicacion",
        } <= manejadores
    finally:

        async def cerrar() -> None:
            await robot.session.close()
            await motor.dispose()

        asyncio.run(cerrar())
