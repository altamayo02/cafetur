"""Pruebas de los flujos de publicaciones propias y moderación en el robot."""

from datetime import UTC, datetime
from pathlib import Path

from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import (
    AnswerCallbackQuery,
    EditMessageText,
    GetFile,
    GetMe,
    SendMessage,
)
from aiogram.types import (
    CallbackQuery,
    Chat,
    File,
    Message,
    PhotoSize,
    Update,
    User,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from cafetur.configuracion import Configuracion
from cafetur.esquemas.publicaciones import ContactoEntrada, PublicacionEntrada
from cafetur.modelos import Base, Categoria, Imagen, Municipio, Publicacion
from cafetur.robot.principal import crear_robot
from cafetur.servicios import identidad, publicaciones

PRESTADOR = 1703608470
ADMINISTRADOR = 1703608471
VISITANTE = 1703608472


class SesionFalsa(BaseSession):
    """Sesión de Telegram que registra mensajes y archivos sin salir a la red."""

    def __init__(self) -> None:
        super().__init__()
        self.enviados: list[tuple[int, str]] = []
        self.alertas: list[str | None] = []

    async def close(self) -> None:
        return None

    async def make_request(self, bot: Bot, method, timeout=None):
        if isinstance(method, AnswerCallbackQuery):
            self.alertas.append(method.text)
            return True
        if isinstance(method, GetMe):
            return User(id=9196669041, is_bot=True, first_name="cafetur")
        if isinstance(method, GetFile):
            return File(
                file_id=method.file_id,
                file_unique_id=method.file_id,
                file_path="foto.jpg",
                file_size=1024,
            )
        if isinstance(method, (SendMessage, EditMessageText)):
            texto = method.text or ""
            self.enviados.append((method.chat_id, texto))
            return Message(
                message_id=len(self.enviados),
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
        yield b"datos-de-prueba"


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


def _foto(update_id: int, usuario: User) -> Update:
    chat = Chat(id=usuario.id, type="private")
    return Update(
        update_id=update_id,
        message=Message(
            message_id=update_id,
            date=datetime.now(UTC),
            chat=chat,
            from_user=usuario,
            photo=[
                PhotoSize(
                    file_id=f"foto-{update_id}",
                    file_unique_id=f"unica-{update_id}",
                    width=800,
                    height=600,
                )
            ],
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
                text="publicaciones",
            ),
        ),
    )


async def _preparar(
    directorio: Path,
) -> tuple[
    AsyncEngine,
    async_sessionmaker[AsyncSession],
    Bot,
    object,
    SesionFalsa,
    int,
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
        categoria = Categoria(
            nombre="Naturaleza",
            nombre_normalizado="naturaleza",
            tipo="atractivo",
        )
        sesion.add_all([municipio, categoria])
        await sesion.flush()

        administrador = await identidad.resolver_usuario(
            sesion, ADMINISTRADOR, "Administrador", ADMINISTRADOR
        )
        solicitante = await identidad.resolver_usuario(sesion, PRESTADOR, "Prestador")
        solicitud = await identidad.solicitar_cuenta(
            sesion,
            solicitante,
            municipio.identificador,
            "Negocio de Prueba",
        )
        await identidad.aprobar_prestador(sesion, solicitud.identificador, administrador)
        await sesion.commit()
        assert administrador.rol == "administrador"
        assert solicitante.rol == "prestador"
        municipio_id = municipio.identificador
        categoria_id = categoria.identificador

    config = Configuracion(
        token_telegram="123456:ABCDEF",
        identificador_administrador=ADMINISTRADOR,
        directorio_medios=str(directorio),
        url_publica="http://192.168.1.90:8000",
    )
    robot, despachador = crear_robot(config, fabrica)
    sesion_falsa = SesionFalsa()
    robot.session = sesion_falsa
    return motor, fabrica, robot, despachador, sesion_falsa, municipio_id, categoria_id


def _notificaciones(sesion_falsa: SesionFalsa, destinatario: int) -> list[str]:
    return [texto for chat, texto in sesion_falsa.enviados if chat == destinatario]


async def _crear_pendiente(
    fabrica: async_sessionmaker[AsyncSession],
    municipio_id: int,
    categoria_id: int,
    nombre: str,
) -> int:
    async with fabrica() as sesion:
        prestador = await identidad.resolver_usuario(sesion, PRESTADOR, "Prestador")
        publicacion = await publicaciones.crear_publicacion(
            sesion,
            prestador,
            PublicacionEntrada(
                tipo="atractivo",
                nombre=nombre,
                descripcion="Un lugar de prueba con vista a los cafetales.",
                municipio_id=municipio_id,
                categoria_id=categoria_id,
                contactos=[ContactoEntrada(tipo="telefono", valor="+57 300 123 4567")],
            ),
        )
        await sesion.commit()
        identificador = publicacion.identificador

    async with fabrica() as sesion:
        prestador = await identidad.resolver_usuario(sesion, PRESTADOR, "Prestador")
        await publicaciones.enviar_a_validacion(sesion, prestador, identificador)
        await sesion.commit()
    return identificador


async def test_prestador_crea_envia_y_admin_aprueba_y_archiva(tmp_path: Path) -> None:
    motor, fabrica, robot, despachador, sesion_falsa, municipio_id, categoria_id = await _preparar(
        tmp_path
    )
    prestador = _usuario(PRESTADOR, "Prestador")
    administrador = _usuario(ADMINISTRADOR, "Administrador")

    try:
        await despachador.feed_update(robot, _callback(1, prestador, "publicaciones:lista"))
        assert any("aún no tienes publicaciones" in texto for _, texto in sesion_falsa.enviados)

        await despachador.feed_update(robot, _callback(2, prestador, "pub:nueva"))
        assert any("¿Qué tipo de publicación" in texto for _, texto in sesion_falsa.enviados)

        await despachador.feed_update(robot, _callback(3, prestador, "pub:tipo:atractivo"))
        assert any("¿En qué municipio" in texto for _, texto in sesion_falsa.enviados)

        await despachador.feed_update(
            robot,
            _callback(4, prestador, f"pub:municipio:atractivo:{municipio_id}"),
        )
        assert any("¿Qué categoría" in texto for _, texto in sesion_falsa.enviados)

        await despachador.feed_update(
            robot,
            _callback(
                5,
                prestador,
                f"pub:categoria:atractivo:{municipio_id}:{categoria_id}",
            ),
        )
        assert any("Escribe el <b>nombre</b>" in texto for _, texto in sesion_falsa.enviados)

        await despachador.feed_update(robot, _mensaje(6, prestador, "Mirador de Prueba"))
        await despachador.feed_update(
            robot,
            _mensaje(7, prestador, "Un mirador con vista a los cafetales y la ciudad."),
        )
        await despachador.feed_update(
            robot,
            _mensaje(8, prestador, "telefono: +57 300 123 4567"),
        )

        async with fabrica() as sesion:
            creada = await sesion.scalar(
                select(Publicacion).where(Publicacion.nombre == "Mirador de Prueba")
            )
            assert creada is not None
            assert creada.estado == "borrador"
            identificador = creada.identificador
        assert any("Borrador" in texto for _, texto in sesion_falsa.enviados)

        await despachador.feed_update(
            robot,
            _callback(9, administrador, "publicaciones:pendientes"),
        )
        assert any("No hay publicaciones pendientes" in texto for _, texto in sesion_falsa.enviados)

        await despachador.feed_update(
            robot,
            _callback(10, prestador, f"pub:enviar:{identificador}"),
        )
        async with fabrica() as sesion:
            enviada = await sesion.get(Publicacion, identificador)
            assert enviada is not None
            assert enviada.estado == "pendiente"
        assert any(
            "pendiente de revisión" in texto
            for texto in _notificaciones(sesion_falsa, ADMINISTRADOR)
        )

        await despachador.feed_update(
            robot,
            _callback(11, administrador, "publicaciones:pendientes"),
        )
        assert any("Hay 1 en revisión" in texto for _, texto in sesion_falsa.enviados)

        await despachador.feed_update(
            robot,
            _callback(12, administrador, f"admin:pub:aprobar:{identificador}"),
        )
        async with fabrica() as sesion:
            aprobada = await sesion.get(Publicacion, identificador)
            assert aprobada is not None
            assert aprobada.estado == "publicado"
        assert any("fue aprobada" in texto for texto in _notificaciones(sesion_falsa, PRESTADOR))

        await despachador.feed_update(
            robot,
            _callback(13, administrador, f"pub:archivar:{identificador}"),
        )
        assert any("¿Confirmas la operación?" in texto for _, texto in sesion_falsa.enviados)

        await despachador.feed_update(
            robot,
            _callback(14, administrador, f"pub:archivar_confirmar:{identificador}"),
        )
        async with fabrica() as sesion:
            archivada = await sesion.get(Publicacion, identificador)
            assert archivada is not None
            assert archivada.estado == "archivado"
        assert any("fue archivada" in texto for texto in _notificaciones(sesion_falsa, PRESTADOR))
    finally:
        await robot.session.close()
        await motor.dispose()


async def test_administrador_rechaza_con_motivo(tmp_path: Path) -> None:
    motor, fabrica, robot, despachador, sesion_falsa, municipio_id, categoria_id = await _preparar(
        tmp_path
    )
    administrador = _usuario(ADMINISTRADOR, "Administrador")
    identificador = await _crear_pendiente(
        fabrica,
        municipio_id,
        categoria_id,
        "Mirador por rechazar",
    )

    try:
        await despachador.feed_update(
            robot,
            _callback(1, administrador, f"admin:pub:rechazar:{identificador}"),
        )
        assert any("Escribe el motivo del rechazo" in texto for _, texto in sesion_falsa.enviados)

        await despachador.feed_update(
            robot,
            _mensaje(2, administrador, "Falta una fotografía clara del mirador"),
        )
        async with fabrica() as sesion:
            rechazada = await sesion.get(Publicacion, identificador)
            assert rechazada is not None
            assert rechazada.estado == "rechazado"
        assert any(
            "fue rechazada" in texto and "Falta una fotografía" in texto
            for texto in _notificaciones(sesion_falsa, PRESTADOR)
        )
    finally:
        await robot.session.close()
        await motor.dispose()


async def test_visitante_no_puede_gestionar_publicaciones(tmp_path: Path) -> None:
    motor, _, robot, despachador, sesion_falsa, _, _ = await _preparar(tmp_path)
    visitante = _usuario(VISITANTE, "Visitante")

    try:
        await despachador.feed_update(robot, _mensaje(1, visitante, "/publicaciones"))
        assert any("Cambia al rol prestador" in texto for _, texto in sesion_falsa.enviados)
    finally:
        await robot.session.close()
        await motor.dispose()


async def test_prestador_agrega_imagen_por_el_robot(tmp_path: Path) -> None:
    motor, fabrica, robot, despachador, sesion_falsa, municipio_id, categoria_id = await _preparar(
        tmp_path / "medios"
    )
    prestador = _usuario(PRESTADOR, "Prestador")

    async with fabrica() as sesion:
        actor = await identidad.resolver_usuario(sesion, PRESTADOR, "Prestador")
        creada = await publicaciones.crear_publicacion(
            sesion,
            actor,
            PublicacionEntrada(
                tipo="atractivo",
                nombre="Mirador con foto",
                descripcion="Un mirador listo para recibir una fotografía.",
                municipio_id=municipio_id,
                categoria_id=categoria_id,
                contactos=[ContactoEntrada(tipo="correo", valor="foto@cafetur.test")],
            ),
        )
        await sesion.commit()
        identificador = creada.identificador

    try:
        await despachador.feed_update(
            robot,
            _callback(1, prestador, f"pub:imagen:{identificador}"),
        )
        assert any("Envía una <b>foto</b>" in texto for _, texto in sesion_falsa.enviados)

        await despachador.feed_update(robot, _foto(2, prestador))
        assert any("Imagen agregada" in texto for _, texto in sesion_falsa.enviados)

        async with fabrica() as sesion:
            imagenes = list(
                (
                    await sesion.scalars(
                        select(Imagen).where(Imagen.publicacion_id == identificador)
                    )
                ).all()
            )
            assert len(imagenes) == 1
            assert imagenes[0].ruta.startswith("/medios/")
            assert imagenes[0].principal is True
            assert (tmp_path / "medios" / imagenes[0].ruta.removeprefix("/medios/")).exists()
    finally:
        await robot.session.close()
        await motor.dispose()


async def test_prestador_abre_formulario_completo(tmp_path: Path) -> None:
    motor, _, robot, despachador, sesion_falsa, _, _ = await _preparar(tmp_path)
    prestador = _usuario(PRESTADOR, "Prestador")

    try:
        await despachador.feed_update(robot, _mensaje(1, prestador, "/formulario"))
        assert any("Formulario completo" in texto for _, texto in sesion_falsa.enviados)
    finally:
        await robot.session.close()
        await motor.dispose()
