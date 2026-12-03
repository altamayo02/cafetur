"""Pruebas de la creación del robot."""

import asyncio

from cafetur.configuracion import Configuracion
from cafetur.robot.principal import crear_robot


def test_crear_robot_registra_manejadores() -> None:
    config = Configuracion(token_telegram="123456:ABCDEF")
    robot, despachador = crear_robot(config)

    try:
        nombres = {ruta.name for ruta in despachador.sub_routers}
        assert "principal" in nombres
    finally:
        asyncio.run(robot.session.close())
