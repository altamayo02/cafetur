"""Menú de comandos del robot publicado en Telegram."""

import logging
from collections.abc import Iterable

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BotCommand, BotCommandScopeChat
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..configuracion import Configuracion
from ..modelos import Usuario

registro = logging.getLogger(__name__)

FabricaSesiones = async_sessionmaker[AsyncSession]

# Telegram solo admite letras minúsculas, dígitos y guion bajo en los comandos.
COMANDO_ROL = BotCommand(command="rol", description="Cambiar el rol visible del robot")

COMANDOS_VISITANTE = (
    BotCommand(command="inicio", description="Menú principal"),
    BotCommand(command="destinos", description="Explorar destinos por municipio"),
    BotCommand(command="agenda", description="Próximos eventos"),
    BotCommand(command="solicitudes", description="Tus solicitudes enviadas"),
    BotCommand(command="prestador", description="Solicitar una cuenta de prestador"),
    BotCommand(command="cuenta", description="Tu cuenta y tu rol"),
    BotCommand(command="cancelar", description="Cancelar una conversación en curso"),
    BotCommand(command="ayuda", description="Ver los comandos disponibles"),
    BotCommand(command="salud", description="Estado del robot"),
)

COMANDOS_PRESTADOR = (
    BotCommand(command="inicio", description="Menú principal"),
    BotCommand(command="destinos", description="Explorar destinos por municipio"),
    BotCommand(command="agenda", description="Próximos eventos"),
    BotCommand(command="publicaciones", description="Gestionar tus publicaciones"),
    BotCommand(command="formulario", description="Formulario completo de publicación"),
    BotCommand(command="bandeja", description="Atender solicitudes recibidas"),
    BotCommand(command="solicitudes", description="Bandeja de solicitudes recibidas"),
    BotCommand(command="misolicitudes", description="Solicitudes que enviaste"),
    BotCommand(command="cuenta", description="Tu cuenta y tu rol"),
    BotCommand(command="cancelar", description="Cancelar una conversación en curso"),
    BotCommand(command="ayuda", description="Ver los comandos disponibles"),
    BotCommand(command="salud", description="Estado del robot"),
)

COMANDOS_ADMINISTRADOR = (
    BotCommand(command="inicio", description="Menú principal"),
    BotCommand(command="destinos", description="Explorar destinos por municipio"),
    BotCommand(command="agenda", description="Próximos eventos"),
    BotCommand(command="pendientes", description="Revisar solicitudes de prestador"),
    BotCommand(command="moderar", description="Moderar publicaciones en revisión"),
    BotCommand(command="autoaceptadas", description="Moderar solicitudes autoaceptadas"),
    BotCommand(command="solicitudes", description="Consultar todas las solicitudes"),
    BotCommand(command="reportes", description="Reporte operativo"),
    BotCommand(command="misolicitudes", description="Solicitudes que enviaste"),
    BotCommand(command="cuenta", description="Tu cuenta y tu rol"),
    BotCommand(command="cancelar", description="Cancelar una conversación en curso"),
    BotCommand(command="ayuda", description="Ver los comandos disponibles"),
    BotCommand(command="salud", description="Estado del robot"),
)

_sincronizados: set[tuple[int, str, bool]] = set()


def comandos_para(rol: str, incluir_rol: bool = False) -> tuple[BotCommand, ...]:
    """Comandos visibles según el rol visible del usuario."""
    if rol == "administrador":
        comandos = COMANDOS_ADMINISTRADOR
    elif rol == "prestador":
        comandos = COMANDOS_PRESTADOR
    else:
        comandos = COMANDOS_VISITANTE
    if incluir_rol:
        return (*comandos, COMANDO_ROL)
    return comandos


async def identificadores_prestadores(fabrica_sesiones: FabricaSesiones) -> list[int]:
    """Identificadores de Telegram de los prestadores activos."""
    try:
        async with fabrica_sesiones() as sesion:
            resultado = await sesion.scalars(
                select(Usuario.identificador_telegram).where(
                    Usuario.rol == "prestador",
                    Usuario.estado == "activo",
                )
            )
            return list(resultado)
    except SQLAlchemyError:
        registro.exception("No se pudieron leer los prestadores para el menú de comandos.")
        return []


async def publicar_comandos(
    robot: Bot,
    config: Configuracion,
    prestadores: Iterable[int] = (),
) -> None:
    """Publica los comandos por defecto y los específicos por chat."""
    await _publicar(robot, COMANDOS_VISITANTE, None, "todos")
    if config.identificador_administrador:
        rol = config.rol_visible or "administrador"
        await sincronizar_comandos(
            robot,
            config.identificador_administrador,
            rol,
            incluir_rol=config.es_desarrollo,
        )
    for identificador in dict.fromkeys(prestadores):
        if identificador == config.identificador_administrador:
            continue
        await sincronizar_comandos(robot, identificador, "prestador")


async def actualizar_comandos(
    robot: Bot,
    identificador_telegram: int,
    rol: str,
    incluir_rol: bool = False,
) -> bool:
    """Actualiza los comandos visibles para un chat concreto."""
    return await _publicar(
        robot,
        comandos_para(rol, incluir_rol),
        BotCommandScopeChat(chat_id=identificador_telegram),
        str(identificador_telegram),
    )


async def sincronizar_comandos(
    robot: Bot,
    identificador_telegram: int,
    rol: str,
    incluir_rol: bool = False,
) -> None:
    """Ajusta el menú de un chat cuando su rol cambia o al iniciar el robot."""
    clave = (identificador_telegram, rol, incluir_rol)
    if clave in _sincronizados:
        return
    if await actualizar_comandos(robot, identificador_telegram, rol, incluir_rol):
        _sincronizados.add(clave)


async def _publicar(
    robot: Bot,
    comandos: Iterable[BotCommand],
    alcance: BotCommandScopeChat | None,
    destino: str,
) -> bool:
    try:
        await robot.set_my_commands(list(comandos), scope=alcance)
        return True
    except TelegramAPIError as error:
        registro.warning("No se pudo publicar el menú de comandos para %s: %s", destino, error)
        return False
