"""Pruebas del flujo conversacional de cuentas de prestador en el robot."""

from datetime import UTC, datetime

from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import AnswerCallbackQuery, GetMe, SendMessage
from aiogram.types import CallbackQuery, Chat, Message, Update, User
from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from cafetur.configuracion import Configuracion
from cafetur.modelos import Base, Municipio, Prestador, Usuario
from cafetur.robot.principal import crear_robot
from cafetur.servicios import identidad

VISITANTE = 1703608460
ADMINISTRADOR = 1703608461
OTRO = 1703608462


class SesionFalsa(BaseSession):
    """Sesión de Telegram que registra los mensajes sin salir a la red."""

    def __init__(self) -> None:
        super().__init__()
        self.mensajes: list[str] = []
        self.respuestas_callback: list[str | None] = []

    async def close(self) -> None:
        return None

    async def make_request(self, bot: Bot, method, timeout=None):
        if isinstance(method, AnswerCallbackQuery):
            self.respuestas_callback.append(method.text)
            return True
        if isinstance(method, GetMe):
            return User(id=9196669041, is_bot=True, first_name="cafetur")
        if isinstance(method, SendMessage):
            texto = method.text or ""
            self.mensajes.append(texto)
            return Message(
                message_id=len(self.mensajes),
                date=datetime.now(UTC),
                chat=Chat(id=method.chat_id, type="private"),
                text=texto,
            )
        return True

    async def stream_content(
        self,
        url: str,
        headers=None,
        timeout: int = 30,
        chunk_size: int = 65536,
        raise_for_status: bool = True,
    ):
        yield b""


def _usuario(identificador: int, nombre: str) -> User:
    return User(id=identificador, is_bot=False, first_name=nombre)


def _mensaje(update_id: int, usuario: User, texto: str) -> Update:
    chat = Chat(id=usuario.id, type="private")
    return Update(
        update_id=update_id,
        message=Message(
            message_id=update_id,
            date=datetime.now(UTC),
            chat=chat,
            from_user=usuario,
            text=texto,
        ),
    )


def _callback(update_id: int, usuario: User, datos: str) -> Update:
    chat = Chat(id=usuario.id, type="private")
    return Update(
        update_id=update_id,
        callback_query=CallbackQuery(
            id=f"callback-{update_id}",
            from_user=usuario,
            chat_instance="prueba",
            data=datos,
            message=Message(
                message_id=update_id,
                date=datetime.now(UTC),
                chat=chat,
                from_user=usuario,
                text="menú",
            ),
        ),
    )


async def _preparar(
    identificador_administrador: int = 0,
) -> tuple[
    AsyncEngine,
    async_sessionmaker[AsyncSession],
    Bot,
    object,
    SesionFalsa,
    int,
]:
    motor = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with motor.begin() as conexion:
        await conexion.run_sync(Base.metadata.create_all)

    fabrica = async_sessionmaker(motor, expire_on_commit=False)
    async with fabrica() as sesion:
        municipio = Municipio(nombre="Manizales", nombre_normalizado="manizales")
        sesion.add(municipio)
        await sesion.commit()
        municipio_id = municipio.identificador

    config = Configuracion(
        token_telegram="123456:ABCDEF",
        identificador_administrador=identificador_administrador,
    )
    robot, despachador = crear_robot(config, fabrica)
    sesion_falsa = SesionFalsa()
    robot.session = sesion_falsa
    return motor, fabrica, robot, despachador, sesion_falsa, municipio_id


async def test_flujo_solicitud_prestador_por_el_robot() -> None:
    motor, fabrica, robot, despachador, sesion_falsa, municipio_id = await _preparar()
    usuario = _usuario(VISITANTE, "Visitante")

    try:
        await despachador.feed_update(robot, _mensaje(1, usuario, "/prestador"))
        assert any("¿En qué municipio" in texto for texto in sesion_falsa.mensajes)

        await despachador.feed_update(
            robot,
            _callback(2, usuario, f"prestador:municipio:{municipio_id}"),
        )
        assert any("Escribe el nombre del negocio" in texto for texto in sesion_falsa.mensajes)

        await despachador.feed_update(robot, _mensaje(3, usuario, "Finca La Loma"))
        assert any("Solicitud enviada" in texto for texto in sesion_falsa.mensajes)

        async with fabrica() as sesion:
            prestador = await sesion.scalar(
                select(Prestador).join(Usuario).where(Usuario.identificador_telegram == VISITANTE)
            )
            assert prestador is not None
            assert prestador.estado == "pendiente"
            assert prestador.nombre_negocio == "Finca La Loma"
            assert prestador.municipio_id == municipio_id
    finally:
        await robot.session.close()
        await motor.dispose()


async def test_cancelar_solicitud_en_curso() -> None:
    motor, fabrica, robot, despachador, sesion_falsa, municipio_id = await _preparar()
    usuario = _usuario(VISITANTE, "Visitante")

    try:
        await despachador.feed_update(robot, _mensaje(1, usuario, "/prestador"))
        await despachador.feed_update(
            robot,
            _callback(2, usuario, f"prestador:municipio:{municipio_id}"),
        )
        await despachador.feed_update(robot, _mensaje(3, usuario, "/cancelar"))

        assert any("Solicitud cancelada" in texto for texto in sesion_falsa.mensajes)
        async with fabrica() as sesion:
            total = await sesion.scalar(select(Prestador.identificador))
            assert total is None
    finally:
        await robot.session.close()
        await motor.dispose()


async def test_rechazo_con_motivo_por_el_administrador() -> None:
    motor, fabrica, robot, despachador, sesion_falsa, municipio_id = await _preparar(ADMINISTRADOR)
    administrador = _usuario(ADMINISTRADOR, "Administrador")

    async with fabrica() as sesion:
        await identidad.resolver_usuario(sesion, ADMINISTRADOR, "Administrador", ADMINISTRADOR)
        solicitante = await identidad.resolver_usuario(sesion, OTRO, "Solicitante")
        prestador = await identidad.solicitar_cuenta(
            sesion,
            solicitante,
            municipio_id,
            "Café de Prueba",
        )
        await sesion.commit()
        prestador_id = prestador.identificador

    try:
        await despachador.feed_update(
            robot,
            _callback(1, administrador, f"admin:rechazar:{prestador_id}"),
        )
        assert any("Escribe el motivo del rechazo" in texto for texto in sesion_falsa.mensajes)

        await despachador.feed_update(
            robot,
            _mensaje(2, administrador, "El nombre no corresponde al negocio"),
        )
        assert any("Rechazo registrado" in texto for texto in sesion_falsa.mensajes)

        async with fabrica() as sesion:
            actualizado = await sesion.get(Prestador, prestador_id)
            assert actualizado is not None
            assert actualizado.estado == "rechazado"
            assert actualizado.motivo_rechazo == "El nombre no corresponde al negocio"
    finally:
        await robot.session.close()
        await motor.dispose()
