"""Pruebas de la creación del robot."""

import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from cafetur.configuracion import Configuracion
from cafetur.robot import comandos as modulo_comandos
from cafetur.robot.comandos import comandos_para, publicar_comandos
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


def test_crear_robot_registra_publicaciones() -> None:
    config = Configuracion(token_telegram="123456:ABCDEF")
    motor, fabrica_sesiones = _fabrica()
    robot, despachador = crear_robot(config, fabrica_sesiones)

    try:
        publicaciones_router = next(
            ruta for ruta in despachador.sub_routers if ruta.name == "publicaciones"
        )
        manejadores = {
            manejador.callback.__name__ for manejador in publicaciones_router.message.handlers
        }
        assert {"comando_publicaciones", "comando_moderar"} <= manejadores
    finally:

        async def cerrar() -> None:
            await robot.session.close()
            await motor.dispose()

        asyncio.run(cerrar())


def test_comandos_por_rol() -> None:
    visitante = {comando.command for comando in comandos_para("visitante")}
    prestador = {comando.command for comando in comandos_para("prestador")}
    administrador = {comando.command for comando in comandos_para("administrador")}

    assert "publicaciones" not in visitante
    assert "publicaciones" in prestador
    assert "bandeja" in prestador
    assert "formulario" in prestador
    assert "pendientes" not in prestador
    assert "publicaciones" not in administrador
    assert "formulario" not in administrador
    assert {"pendientes", "moderar", "autoaceptadas", "solicitudes", "reportes"} <= administrador
    assert "rol" not in administrador


def test_comandos_sin_guiones() -> None:
    for rol in ("visitante", "prestador", "administrador"):
        for comando in comandos_para(rol):
            assert "-" not in comando.command
            assert comando.command.islower()
            assert 1 <= len(comando.command) <= 32


class RobotFalso:
    """Robot mínimo que registra las llamadas a set_my_commands."""

    def __init__(self) -> None:
        self.llamadas: list[tuple[list, object | None]] = []

    async def set_my_commands(self, comandos: list, scope: object | None = None) -> None:
        self.llamadas.append((comandos, scope))


def test_publicar_comandos_registra_alcances() -> None:
    config = Configuracion(
        token_telegram="123456:ABCDEF",
        identificador_administrador=1703608460,
    )
    robot = RobotFalso()
    modulo_comandos._sincronizados.clear()

    asyncio.run(publicar_comandos(robot, config, [555, 555, 1703608460]))

    assert len(robot.llamadas) == 3
    por_defecto, administrador, prestador = robot.llamadas
    assert por_defecto[1] is None
    assert administrador[1].chat_id == 1703608460
    assert prestador[1].chat_id == 555

    nombres_admin = {comando.command for comando in administrador[0]}
    assert {"pendientes", "moderar", "autoaceptadas", "rol"} <= nombres_admin
    assert "publicaciones" not in nombres_admin
    nombres_prestador = {comando.command for comando in prestador[0]}
    assert "publicaciones" in nombres_prestador
    assert "moderar" not in nombres_prestador
    assert "rol" not in nombres_prestador
