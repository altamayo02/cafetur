"""Pruebas de los flujos de solicitudes en el robot de Telegram."""

from datetime import UTC, date, datetime, timedelta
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
from cafetur.esquemas.asistente import AccionAsistente, RespuestaAsistente
from cafetur.modelos import AvisoSalida, Base, Categoria, Establecimiento, Municipio, Solicitud
from cafetur.robot import roles
from cafetur.robot.principal import crear_robot
from cafetur.servicios import identidad

ADMINISTRADOR = 1703608480
PRESTADOR = 1703608481
CONFIANZA = 1703608482
VISITANTE = 1703608483


class SesionFalsa(BaseSession):
    """Sesión de Telegram que registra mensajes sin salir a la red."""

    def __init__(self) -> None:
        super().__init__()
        self.enviados: list[tuple[int, str]] = []
        self.alertas: list[str | None] = []
        self.teclados: list[tuple[int, object]] = []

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
            if isinstance(method, SendMessage):
                self.teclados.append((method.chat_id, method.reply_markup))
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
                text="solicitudes",
            ),
        ),
    )


def _notificaciones(sesion: SesionFalsa, destinatario: int) -> list[str]:
    return [texto for chat, texto in sesion.enviados if chat == destinatario]


def _radicado(textos: list[str]) -> str:
    for texto in textos:
        for linea in texto.splitlines():
            if linea.startswith("Radicado: "):
                return linea.removeprefix("Radicado: ").replace("<b>", "").replace("</b>", "")
    raise AssertionError("No se encontró el radicado en los mensajes enviados.")


async def _preparar(
    directorio: Path,
    asistente=None,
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
            nombre="Alojamiento",
            nombre_normalizado="alojamiento",
            tipo="establecimiento",
        )
        sesion.add_all([municipio, categoria])
        await sesion.flush()

        administrador = await identidad.resolver_usuario(
            sesion, ADMINISTRADOR, "Administrador", ADMINISTRADOR
        )
        proveedor = await identidad.resolver_usuario(sesion, PRESTADOR, "Prestador")
        cuenta = await identidad.solicitar_cuenta(
            sesion,
            proveedor,
            municipio.identificador,
            "Hotel de Prueba",
        )
        await identidad.aprobar_prestador(sesion, cuenta.identificador, administrador)

        confianza = await identidad.resolver_usuario(sesion, CONFIANZA, "Confianza")
        cuenta_confianza = await identidad.solicitar_cuenta(
            sesion,
            confianza,
            municipio.identificador,
            "Finca de Confianza",
        )
        await identidad.aprobar_prestador(sesion, cuenta_confianza.identificador, administrador)
        proveedor_confianza = confianza.prestador
        assert proveedor_confianza is not None
        proveedor_confianza.confianza = True

        publicacion = Establecimiento(
            tipo="establecimiento",
            nombre="Hotel de Prueba",
            nombre_normalizado="hotel de prueba",
            descripcion="Un hotel para las pruebas del robot.",
            municipio=municipio,
            categoria=categoria,
            prestador=proveedor.prestador,
            estado="publicado",
        )
        publicacion_confianza = Establecimiento(
            tipo="establecimiento",
            nombre="Finca de Confianza",
            nombre_normalizado="finca de confianza",
            descripcion="Una finca con aceptación automática.",
            municipio=municipio,
            categoria=categoria,
            prestador=proveedor_confianza,
            estado="publicado",
        )
        sesion.add_all([publicacion, publicacion_confianza])
        await sesion.commit()
        publicacion_id = publicacion.identificador
        publicacion_confianza_id = publicacion_confianza.identificador

    config = Configuracion(
        token_telegram="123456:ABCDEF",
        identificador_administrador=ADMINISTRADOR,
        directorio_medios=str(directorio),
    )
    robot, despachador = crear_robot(config, fabrica, asistente=asistente)
    sesion_falsa = SesionFalsa()
    robot.session = sesion_falsa
    return (
        motor,
        fabrica,
        robot,
        despachador,
        sesion_falsa,
        publicacion_id,
        publicacion_confianza_id,
    )


async def _solicitud(fabrica: async_sessionmaker[AsyncSession], radicado: str) -> Solicitud:
    async with fabrica() as sesion:
        consulta = select(Solicitud).where(Solicitud.radicado == radicado)
        solicitud = await sesion.scalar(consulta)
        assert solicitud is not None
        return solicitud


async def test_visitante_solicita_y_prestador_atiende(tmp_path: Path) -> None:
    (
        motor,
        fabrica,
        robot,
        despachador,
        sesion_falsa,
        publicacion_id,
        _,
    ) = await _preparar(tmp_path)
    visitante = _usuario(VISITANTE, "Visitante")
    prestador = _usuario(PRESTADOR, "Prestador")

    try:
        await despachador.feed_update(robot, _callback(1, visitante, f"sol:info:{publicacion_id}"))
        assert any(
            "Solicitud de información" in texto
            for texto in _notificaciones(sesion_falsa, VISITANTE)
        )

        await despachador.feed_update(
            robot, _mensaje(2, visitante, "Quisiera saber si hay habitaciones en enero.")
        )
        textos = _notificaciones(sesion_falsa, VISITANTE)
        assert any("Solicitud registrada" in texto for texto in textos)
        radicado = _radicado(textos)
        assert any("Nueva solicitud" in texto for texto in _notificaciones(sesion_falsa, PRESTADOR))

        solicitud = await _solicitud(fabrica, radicado)
        identificador = solicitud.identificador
        assert solicitud.estado == "recibida"

        await despachador.feed_update(robot, _mensaje(3, prestador, "/bandeja"))
        assert any(
            "Bandeja de solicitudes" in texto for texto in _notificaciones(sesion_falsa, PRESTADOR)
        )

        await despachador.feed_update(robot, _callback(4, prestador, f"sol:ver:{identificador}"))
        assert any(radicado in texto for texto in _notificaciones(sesion_falsa, PRESTADOR))

        await despachador.feed_update(
            robot, _callback(5, prestador, f"sol:responder_info:{identificador}")
        )
        assert any(
            "Escribe la respuesta" in texto for texto in _notificaciones(sesion_falsa, PRESTADOR)
        )

        await despachador.feed_update(
            robot, _mensaje(6, prestador, "Sí, tenemos habitaciones disponibles en enero.")
        )
        assert any(
            "Respuesta a tu solicitud" in texto and "habitaciones disponibles" in texto
            for texto in _notificaciones(sesion_falsa, VISITANTE)
        )

        actualizada = await _solicitud(fabrica, radicado)
        assert actualizada.estado == "respondida"
        assert actualizada.respuesta == "Sí, tenemos habitaciones disponibles en enero."
    finally:
        await robot.session.close()
        await motor.dispose()


async def test_visitante_cancela_su_solicitud(tmp_path: Path) -> None:
    (
        motor,
        fabrica,
        robot,
        despachador,
        sesion_falsa,
        publicacion_id,
        _,
    ) = await _preparar(tmp_path)
    visitante = _usuario(VISITANTE, "Visitante")

    try:
        await despachador.feed_update(robot, _callback(1, visitante, f"sol:info:{publicacion_id}"))
        await despachador.feed_update(
            robot, _mensaje(2, visitante, "Necesito información sobre tarifas.")
        )
        textos = _notificaciones(sesion_falsa, VISITANTE)
        radicado = _radicado(textos)
        solicitud = await _solicitud(fabrica, radicado)

        await despachador.feed_update(
            robot,
            _callback(3, visitante, f"sol:cancelar:{solicitud.identificador}"),
        )
        assert any(
            "cancelada" in texto.lower() for texto in _notificaciones(sesion_falsa, PRESTADOR)
        )
        cancelada = await _solicitud(fabrica, radicado)
        assert cancelada.estado == "cancelada"
    finally:
        await robot.session.close()
        await motor.dispose()


async def test_autoaceptacion_y_moderacion_desde_el_robot(tmp_path: Path) -> None:
    (
        motor,
        fabrica,
        robot,
        despachador,
        sesion_falsa,
        _,
        publicacion_confianza_id,
    ) = await _preparar(tmp_path)
    visitante = _usuario(VISITANTE, "Visitante")
    administrador = _usuario(ADMINISTRADOR, "Administrador")
    fecha = (date.today() + timedelta(days=10)).strftime("%d/%m/%Y")

    try:
        await despachador.feed_update(
            robot,
            _callback(1, visitante, f"sol:reserva:{publicacion_confianza_id}"),
        )
        await despachador.feed_update(robot, _mensaje(2, visitante, fecha))
        await despachador.feed_update(robot, _mensaje(3, visitante, "2"))
        await despachador.feed_update(robot, _mensaje(4, visitante, "Llegamos en la tarde."))

        textos = _notificaciones(sesion_falsa, VISITANTE)
        assert any("aceptada automáticamente" in texto for texto in textos)
        radicado = _radicado(textos)
        solicitud = await _solicitud(fabrica, radicado)
        assert solicitud.estado == "aceptada_auto"

        await despachador.feed_update(robot, _mensaje(5, administrador, "/autoaceptadas"))
        assert any(
            "Bandeja · Autoaceptadas" in texto
            for texto in _notificaciones(sesion_falsa, ADMINISTRADOR)
        )
        await despachador.feed_update(
            robot,
            _callback(6, administrador, f"sol:aprobar:{solicitud.identificador}"),
        )
        confirmada = await _solicitud(fabrica, radicado)
        assert confirmada.estado == "aceptada"
        assert any(
            "confirmada" in texto.lower() for texto in _notificaciones(sesion_falsa, VISITANTE)
        )
    finally:
        await robot.session.close()
        await motor.dispose()


async def test_compuerta_bloquea_comandos_y_botones_de_otro_rol(tmp_path: Path) -> None:
    (
        motor,
        _,
        robot,
        despachador,
        sesion_falsa,
        _,
        _,
    ) = await _preparar(tmp_path)
    administrador = _usuario(ADMINISTRADOR, "Administrador")
    roles.fijar_rol_visible(ADMINISTRADOR, "visitante")

    try:
        await despachador.feed_update(robot, _mensaje(1, administrador, "/moderar"))
        assert any(
            "Cambia al rol administrador" in texto
            for texto in _notificaciones(sesion_falsa, ADMINISTRADOR)
        )

        await despachador.feed_update(robot, _callback(2, administrador, "sol:tomar:1"))
        assert any("Cambia al rol prestador" in (alerta or "") for alerta in sesion_falsa.alertas)

        await despachador.feed_update(robot, _mensaje(3, administrador, "/ayuda"))
        assert any(
            "Mis Solicitudes" in texto for texto in _notificaciones(sesion_falsa, ADMINISTRADOR)
        )
    finally:
        roles.limpiar_roles_visibles()
        await robot.session.close()
        await motor.dispose()


async def test_admin_consulta_reporte_operativo(tmp_path: Path) -> None:
    (
        motor,
        _,
        robot,
        despachador,
        sesion_falsa,
        _,
        _,
    ) = await _preparar(tmp_path)
    administrador = _usuario(ADMINISTRADOR, "Administrador")
    roles.limpiar_roles_visibles()

    try:
        await despachador.feed_update(robot, _mensaje(1, administrador, "/reportes"))
        assert any(
            "Reporte operativo" in texto for texto in _notificaciones(sesion_falsa, ADMINISTRADOR)
        )
        assert any(
            "Publicaciones publicadas" in texto
            for texto in _notificaciones(sesion_falsa, ADMINISTRADOR)
        )
    finally:
        roles.limpiar_roles_visibles()
        await robot.session.close()
        await motor.dispose()


class AsistenteFalso:
    """Asistente simulado para probar el manejador sin llamar a un proveedor."""

    disponible = True

    def __init__(self) -> None:
        self.llamadas: list[str] = []

    async def responder(self, _sesion, texto: str) -> RespuestaAsistente:
        self.llamadas.append(texto)
        return RespuestaAsistente(
            respuesta=f"Respuesta de prueba para: {texto}",
            acciones=[
                AccionAsistente(tipo="destinos"),
                AccionAsistente(tipo="agenda"),
            ],
        )


async def test_visitante_inicia_sin_menu_inline(tmp_path: Path) -> None:
    (
        motor,
        _,
        robot,
        despachador,
        sesion_falsa,
        _,
        _,
    ) = await _preparar(tmp_path)
    visitante = _usuario(VISITANTE, "Visitante")
    roles.limpiar_roles_visibles()

    try:
        await despachador.feed_update(robot, _mensaje(1, visitante, "/start"))
        assert any(
            "Cuéntame qué buscas" in texto for texto in _notificaciones(sesion_falsa, VISITANTE)
        )
        teclados = [teclado for chat, teclado in sesion_falsa.teclados if chat == VISITANTE]
        assert teclados and teclados[-1] is None
    finally:
        roles.limpiar_roles_visibles()
        await robot.session.close()
        await motor.dispose()


async def test_asistente_responde_y_ofrece_botones(tmp_path: Path) -> None:
    asistente = AsistenteFalso()
    (
        motor,
        _,
        robot,
        despachador,
        sesion_falsa,
        _,
        _,
    ) = await _preparar(tmp_path, asistente=asistente)
    visitante = _usuario(VISITANTE, "Visitante")
    roles.limpiar_roles_visibles()

    try:
        await despachador.feed_update(robot, _mensaje(1, visitante, "¿Qué hacer en Manizales?"))
        assert asistente.llamadas == ["¿Qué hacer en Manizales?"]
        assert any(
            "Respuesta de prueba" in texto for texto in _notificaciones(sesion_falsa, VISITANTE)
        )
        teclados = [teclado for chat, teclado in sesion_falsa.teclados if chat == VISITANTE]
        assert teclados
        teclado = teclados[-1]
        assert teclado is not None
        botones = {boton.callback_data for fila in teclado.inline_keyboard for boton in fila}
        assert {"destinos", "agenda"} <= botones
    finally:
        roles.limpiar_roles_visibles()
        await robot.session.close()
        await motor.dispose()


async def test_fallback_y_contacto_con_administrador(tmp_path: Path) -> None:
    (
        motor,
        fabrica,
        robot,
        despachador,
        sesion_falsa,
        _,
        _,
    ) = await _preparar(tmp_path)
    visitante = _usuario(VISITANTE, "Visitante")
    administrador = _usuario(ADMINISTRADOR, "Administrador")
    roles.limpiar_roles_visibles()

    try:
        await despachador.feed_update(robot, _mensaje(1, visitante, "Hola, necesito ayuda"))
        assert any(
            "El asistente no está disponible" in texto
            for texto in _notificaciones(sesion_falsa, VISITANTE)
        )
        teclado = [teclado for chat, teclado in sesion_falsa.teclados if chat == VISITANTE][-1]
        assert teclado is not None
        botones = {boton.callback_data for fila in teclado.inline_keyboard for boton in fila}
        assert {"destinos", "agenda", "asistente:admin"} <= botones

        await despachador.feed_update(robot, _callback(2, visitante, "asistente:admin"))
        assert any(
            "Escribe tu consulta" in texto for texto in _notificaciones(sesion_falsa, VISITANTE)
        )
        await despachador.feed_update(
            robot,
            _mensaje(3, visitante, "Quiero saber si hay eventos este fin de semana."),
        )
        assert any(
            "Tu consulta fue enviada" in texto for texto in _notificaciones(sesion_falsa, VISITANTE)
        )
        async with fabrica() as sesion:
            consulta = await sesion.scalar(
                select(AvisoSalida).order_by(AvisoSalida.identificador.desc())
            )
        assert consulta is not None
        assert "Consulta para el asistente" in consulta.texto
        assert str(VISITANTE) in consulta.texto

        roles.fijar_rol_visible(ADMINISTRADOR, "administrador")
        await despachador.feed_update(
            robot,
            _mensaje(4, administrador, f"/responder {VISITANTE}"),
        )
        assert any(
            "Escribe la respuesta" in texto
            for texto in _notificaciones(sesion_falsa, ADMINISTRADOR)
        )
        await despachador.feed_update(
            robot,
            _mensaje(5, administrador, "Sí, hay eventos el sábado."),
        )
        assert any(
            "Respuesta enviada" in texto for texto in _notificaciones(sesion_falsa, ADMINISTRADOR)
        )
        async with fabrica() as sesion:
            respuesta = await sesion.scalar(
                select(AvisoSalida).order_by(AvisoSalida.identificador.desc())
            )
        assert respuesta is not None
        assert "Respuesta del administrador" in respuesta.texto
        assert "eventos el sábado" in respuesta.texto
    finally:
        roles.limpiar_roles_visibles()
        await robot.session.close()
        await motor.dispose()


async def test_admin_cambia_rol_visible(tmp_path: Path) -> None:
    (
        motor,
        _,
        robot,
        despachador,
        sesion_falsa,
        _,
        _,
    ) = await _preparar(tmp_path)
    administrador = _usuario(ADMINISTRADOR, "Administrador")
    roles.limpiar_roles_visibles()

    try:
        await despachador.feed_update(robot, _mensaje(1, administrador, "/rol"))
        assert any(
            "Rol visible del robot" in texto
            for texto in _notificaciones(sesion_falsa, ADMINISTRADOR)
        )

        await despachador.feed_update(robot, _callback(2, administrador, "rol:visitante"))
        assert any(
            "actuando como" in texto and "Visitante" in texto
            for texto in _notificaciones(sesion_falsa, ADMINISTRADOR)
        )

        await despachador.feed_update(robot, _mensaje(3, administrador, "/bandeja"))
        assert any(
            "La bandeja es para prestadores y administradores" in texto
            for texto in _notificaciones(sesion_falsa, ADMINISTRADOR)
        )

        await despachador.feed_update(robot, _mensaje(4, administrador, "/solicitudes"))
        assert any(
            "Mis Solicitudes" in texto for texto in _notificaciones(sesion_falsa, ADMINISTRADOR)
        )

        await despachador.feed_update(robot, _callback(5, administrador, "rol:administrador"))
        await despachador.feed_update(robot, _mensaje(6, administrador, "/bandeja"))
        assert any(
            "Bandeja · Todas" in texto for texto in _notificaciones(sesion_falsa, ADMINISTRADOR)
        )
        await despachador.feed_update(robot, _mensaje(7, administrador, "/solicitudes"))
        assert any(
            "Mis Solicitudes" in texto for texto in _notificaciones(sesion_falsa, ADMINISTRADOR)
        )
    finally:
        roles.limpiar_roles_visibles()
        await robot.session.close()
        await motor.dispose()
