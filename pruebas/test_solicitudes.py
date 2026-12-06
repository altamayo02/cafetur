"""Pruebas de solicitudes, radicado, vencimiento y bandeja de salida."""

import asyncio
import hashlib
import hmac
import json
import time
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session

from cafetur.configuracion import obtener_configuracion
from cafetur.esquemas.solicitudes import SolicitudEntrada
from cafetur.modelos import (
    Atractivo,
    AvisoSalida,
    Categoria,
    Establecimiento,
    Municipio,
    Prestador,
    Ruta,
    Usuario,
)
from cafetur.permisos import PermisoDenegado
from cafetur.servicios import avisos, identidad, solicitudes
from cafetur.trabajador import procesar_una_vez
from cafetur.utilidades.texto import normalizar_texto

TOKEN = "123456:ABCDEF"
ADMINISTRADOR = 999
CONFIANZA = 201
NORMAL = 202
OTRO = 203
VISITANTE = 211
VISITANTE_DOS = 212
BOGOTA = ZoneInfo("America/Bogota")
AHORA = datetime(2026, 12, 5, 12, 0, tzinfo=BOGOTA)
FECHA_VALIDA = date(2026, 12, 7)
FECHA_DE_HOY = date(2026, 12, 5)


def _datos_inicio(usuario_id: int, nombre: str = "Ana") -> str:
    valores = {
        "auth_date": str(int(time.time())),
        "query_id": "AAF-prueba",
        "user": json.dumps(
            {"id": usuario_id, "first_name": nombre},
            separators=(",", ":"),
        ),
    }
    cadena = "\n".join(f"{clave}={valor}" for clave, valor in sorted(valores.items()))
    secreto = hmac.new(b"WebAppData", TOKEN.encode("utf-8"), hashlib.sha256).digest()
    valores["hash"] = hmac.new(secreto, cadena.encode("utf-8"), hashlib.sha256).hexdigest()
    return urlencode(valores)


def _publicacion(clase, nombre: str, municipio_id: int, categoria_id: int, prestador_id=None):
    return clase(
        tipo=clase.__mapper_args__["polymorphic_identity"],
        nombre=nombre,
        nombre_normalizado=normalizar_texto(nombre),
        descripcion="Un registro publicado para las pruebas de solicitudes.",
        municipio_id=municipio_id,
        categoria_id=categoria_id,
        prestador_id=prestador_id,
        estado="publicado",
    )


@pytest.fixture()
def escenario(motor_sincrono: tuple[Engine, Path]) -> dict[str, int]:
    """Siembra usuarios, prestadores y publicaciones publicadas."""
    motor, _ = motor_sincrono
    with Session(motor) as sesion:
        manizales = Municipio(nombre="Manizales", nombre_normalizado="manizales")
        villamaria = Municipio(nombre="Villamaría", nombre_normalizado="villamaria")
        alojamiento = Categoria(
            nombre="Alojamiento",
            nombre_normalizado="alojamiento",
            tipo="establecimiento",
        )
        naturaleza = Categoria(
            nombre="Naturaleza",
            nombre_normalizado="naturaleza",
            tipo="atractivo",
        )
        experiencias = Categoria(
            nombre="Rutas y experiencias",
            nombre_normalizado="rutas y experiencias",
            tipo="ruta",
        )
        sesion.add_all([manizales, villamaria, alojamiento, naturaleza, experiencias])
        sesion.flush()

        administrador = Usuario(
            identificador_telegram=ADMINISTRADOR,
            nombre="Administrador",
            rol="administrador",
            estado="activo",
        )
        usuario_confianza = Usuario(
            identificador_telegram=CONFIANZA,
            nombre="Confianza",
            rol="prestador",
            estado="activo",
        )
        usuario_normal = Usuario(
            identificador_telegram=NORMAL,
            nombre="Normal",
            rol="prestador",
            estado="activo",
        )
        usuario_otro = Usuario(
            identificador_telegram=OTRO,
            nombre="Otro",
            rol="prestador",
            estado="activo",
        )
        visitante = Usuario(
            identificador_telegram=VISITANTE,
            nombre="Visitante",
            rol="visitante",
            estado="activo",
        )
        visitante_dos = Usuario(
            identificador_telegram=VISITANTE_DOS,
            nombre="Visitante Dos",
            rol="visitante",
            estado="activo",
        )
        sesion.add_all(
            [
                administrador,
                usuario_confianza,
                usuario_normal,
                usuario_otro,
                visitante,
                visitante_dos,
            ]
        )
        sesion.flush()

        prestador_confianza = Prestador(
            usuario_id=usuario_confianza.identificador,
            municipio_id=manizales.identificador,
            nombre_negocio="Finca Confianza",
            nombre_negocio_normalizado="finca confianza",
            estado="aprobado",
            confianza=True,
        )
        prestador_normal = Prestador(
            usuario_id=usuario_normal.identificador,
            municipio_id=manizales.identificador,
            nombre_negocio="Hotel Normal",
            nombre_negocio_normalizado="hotel normal",
            estado="aprobado",
            confianza=False,
        )
        prestador_otro = Prestador(
            usuario_id=usuario_otro.identificador,
            municipio_id=villamaria.identificador,
            nombre_negocio="Ruta Otro",
            nombre_negocio_normalizado="ruta otro",
            estado="aprobado",
        )
        sesion.add_all([prestador_confianza, prestador_normal, prestador_otro])
        sesion.flush()

        pub_confianza = _publicacion(
            Establecimiento,
            "Finca Confianza",
            manizales.identificador,
            alojamiento.identificador,
            prestador_confianza.identificador,
        )
        pub_normal = _publicacion(
            Establecimiento,
            "Hotel Normal",
            manizales.identificador,
            alojamiento.identificador,
            prestador_normal.identificador,
        )
        pub_otro = _publicacion(
            Ruta,
            "Ruta Otro",
            villamaria.identificador,
            experiencias.identificador,
            prestador_otro.identificador,
        )
        pub_admin = _publicacion(
            Atractivo,
            "Mirador del Administrador",
            villamaria.identificador,
            naturaleza.identificador,
        )
        sesion.add_all([pub_confianza, pub_normal, pub_otro, pub_admin])
        sesion.flush()

        resultado = {
            "manizales": manizales.identificador,
            "villamaria": villamaria.identificador,
            "alojamiento": alojamiento.identificador,
            "naturaleza": naturaleza.identificador,
            "experiencias": experiencias.identificador,
            "pub_confianza": pub_confianza.identificador,
            "pub_normal": pub_normal.identificador,
            "pub_otro": pub_otro.identificador,
            "pub_admin": pub_admin.identificador,
        }
        sesion.commit()
        return resultado


@pytest.fixture()
def fabrica(motor_sincrono: tuple[Engine, Path]) -> Iterator[async_sessionmaker[AsyncSession]]:
    _, ruta = motor_sincrono
    motor = create_async_engine(f"sqlite+aiosqlite:///{ruta.as_posix()}")
    yield async_sessionmaker(motor, expire_on_commit=False)
    asyncio.run(motor.dispose())


@pytest.fixture()
def cliente_solicitudes(
    monkeypatch: pytest.MonkeyPatch,
    motor_sincrono: tuple[Engine, Path],
) -> Iterator[TestClient]:
    _, ruta = motor_sincrono
    monkeypatch.setenv("CAFETUR_BASE_DATOS", f"sqlite+aiosqlite:///{ruta.as_posix()}")
    monkeypatch.setenv("CAFETUR_TOKEN_TELEGRAM", TOKEN)
    monkeypatch.setenv("CAFETUR_SECRETO_WEBHOOK", "")
    monkeypatch.setenv("CAFETUR_IDENTIFICADOR_ADMINISTRADOR", str(ADMINISTRADOR))
    monkeypatch.setenv("CAFETUR_NIVEL_REGISTRO", "CRITICAL")
    monkeypatch.setenv("CAFETUR_DIRECTORIO_MEDIOS", str(ruta.parent / "medios"))

    from cafetur.configuracion import obtener_configuracion
    from cafetur.servidor import crear_aplicacion

    obtener_configuracion.cache_clear()
    with TestClient(crear_aplicacion()) as cliente:
        yield cliente
    obtener_configuracion.cache_clear()


def _entrada(publicacion_id: int, **cambios) -> SolicitudEntrada:
    datos = {
        "tipo": "informacion",
        "publicacion_id": publicacion_id,
        "observaciones": "Quisiera saber si hay disponibilidad para el próximo mes.",
    }
    datos.update(cambios)
    return SolicitudEntrada(**datos)


async def _actores(sesion: AsyncSession) -> tuple[Usuario, Usuario, Usuario, Usuario, Usuario]:
    administrador = await identidad.resolver_usuario(
        sesion, ADMINISTRADOR, "Administrador", ADMINISTRADOR
    )
    confianza = await identidad.resolver_usuario(sesion, CONFIANZA, "Confianza")
    normal = await identidad.resolver_usuario(sesion, NORMAL, "Normal")
    visitante = await identidad.resolver_usuario(sesion, VISITANTE, "Visitante")
    visitante_dos = await identidad.resolver_usuario(sesion, VISITANTE_DOS, "Visitante Dos")
    await sesion.commit()
    return administrador, confianza, normal, visitante, visitante_dos


async def _avisos_de(sesion: AsyncSession, usuario_id: int) -> list[AvisoSalida]:
    consulta = select(AvisoSalida).where(AvisoSalida.usuario_id == usuario_id)
    return list((await sesion.scalars(consulta)).all())


def test_crear_solicitud_informacion_con_radicado(
    fabrica: async_sessionmaker[AsyncSession],
    escenario: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            _, _, normal, visitante, _ = await _actores(sesion)
            solicitud = await solicitudes.crear_solicitud(
                sesion, visitante, _entrada(escenario["pub_normal"])
            )
            await sesion.commit()

            assert solicitud.estado == "recibida"
            assert solicitud.tipo == "informacion"
            assert solicitud.radicado.startswith(f"CAF-{date.today().year}-")
            assert len(solicitud.radicado.rsplit("-", 1)[1]) == 6
            assert solicitud.fecha_deseada is None
            assert solicitud.vence_en is None
            assert solicitud.publicacion.nombre == "Hotel Normal"
            assert solicitud.usuario.identificador_telegram == VISITANTE
            assert len(solicitud.historial) == 1
            assert solicitud.historial[0].estado_anterior is None
            assert solicitud.historial[0].estado_nuevo == "recibida"
            assert solicitud.historial[0].responsable_id == visitante.identificador

            avisos_prestador = await _avisos_de(sesion, normal.identificador)
            assert len(avisos_prestador) == 1
            assert solicitud.radicado in avisos_prestador[0].texto
            assert avisos_prestador[0].solicitud_id == solicitud.identificador

    asyncio.run(caso())


def test_limite_de_solicitudes_abiertas(
    fabrica: async_sessionmaker[AsyncSession],
    escenario: dict[str, int],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            _, _, _, visitante, _ = await _actores(sesion)
            monkeypatch.setattr(solicitudes, "MAXIMO_SOLICITUDES_ABIERTAS", 1)
            await solicitudes.crear_solicitud(sesion, visitante, _entrada(escenario["pub_normal"]))
            with pytest.raises(solicitudes.ErrorConflictoSolicitud):
                await solicitudes.crear_solicitud(
                    sesion, visitante, _entrada(escenario["pub_otro"])
                )

    asyncio.run(caso())


def test_publicacion_sin_prestador_no_admite_solicitudes(
    fabrica: async_sessionmaker[AsyncSession],
    escenario: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            _, _, _, visitante, _ = await _actores(sesion)
            with pytest.raises(solicitudes.ErrorValidacionSolicitud) as error:
                await solicitudes.crear_solicitud(
                    sesion, visitante, _entrada(escenario["pub_admin"])
                )
            assert "prestador asignado" in str(error.value)

    asyncio.run(caso())


def test_autosolicitud_solo_en_desarrollo(
    fabrica: async_sessionmaker[AsyncSession],
    escenario: dict[str, int],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            _, _, normal, _, _ = await _actores(sesion)
            propia = await solicitudes.crear_solicitud(
                sesion, normal, _entrada(escenario["pub_normal"])
            )
            assert propia.estado == "recibida"

            monkeypatch.setenv("CAFETUR_ENTORNO", "produccion")
            obtener_configuracion.cache_clear()
            try:
                with pytest.raises(solicitudes.ErrorConflictoSolicitud):
                    await solicitudes.crear_solicitud(
                        sesion,
                        normal,
                        _entrada(
                            escenario["pub_normal"],
                            tipo="reserva",
                            fecha_deseada=FECHA_VALIDA,
                            cantidad_personas=2,
                        ),
                        ahora=AHORA,
                    )
            finally:
                obtener_configuracion.cache_clear()

    asyncio.run(caso())


def test_avisos_respetan_el_rol_simulado(
    fabrica: async_sessionmaker[AsyncSession],
    escenario: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            _, _, normal, _, _ = await _actores(sesion)
            await solicitudes.crear_solicitud(sesion, normal, _entrada(escenario["pub_normal"]))
            await sesion.commit()

            assert await avisos.pendientes(sesion, roles_por_telegram={NORMAL: "visitante"}) == []
            assert await avisos.pendientes(sesion, omitir_telegram_id=NORMAL) == []
            visibles_prestador = await avisos.pendientes(
                sesion, roles_por_telegram={NORMAL: "prestador"}
            )
            assert len(visibles_prestador) == 1
            assert visibles_prestador[0].rol_destino == "prestador"

            entregados: list[tuple[int, str]] = []

            async def entregar(destinatario: int, texto: str) -> bool:
                entregados.append((destinatario, texto))
                return True

            assert await avisos.despachar_pendientes(
                sesion,
                entregar,
                roles_por_telegram={NORMAL: "visitante"},
            ) == (0, 0)
            assert entregados == []
            assert await avisos.despachar_pendientes(
                sesion,
                entregar,
                roles_por_telegram={NORMAL: "prestador"},
            ) == (1, 0)
            assert entregados[0][0] == NORMAL
            await sesion.commit()

    asyncio.run(caso())


def test_radicado_es_secuencial(
    fabrica: async_sessionmaker[AsyncSession],
    escenario: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            _, _, _, visitante, _ = await _actores(sesion)
            primera = await solicitudes.crear_solicitud(
                sesion, visitante, _entrada(escenario["pub_normal"])
            )
            segunda = await solicitudes.crear_solicitud(
                sesion, visitante, _entrada(escenario["pub_otro"])
            )
            await sesion.commit()
            numero_primero = int(primera.radicado.rsplit("-", 1)[1])
            numero_segundo = int(segunda.radicado.rsplit("-", 1)[1])
            assert numero_segundo == numero_primero + 1

    asyncio.run(caso())


def test_reserva_calcula_vencimiento_y_valida_datos(
    fabrica: async_sessionmaker[AsyncSession],
    escenario: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            _, _, normal, visitante, _ = await _actores(sesion)
            assert solicitudes.fecha_minima_reserva(AHORA) == FECHA_VALIDA
            solicitud = await solicitudes.crear_solicitud(
                sesion,
                visitante,
                _entrada(
                    escenario["pub_normal"],
                    tipo="reserva",
                    fecha_deseada=FECHA_VALIDA,
                    cantidad_personas=2,
                ),
                ahora=AHORA,
            )
            await sesion.commit()
            assert solicitud.tipo == "reserva"
            assert solicitud.cantidad_personas == 2
            esperado = datetime(2026, 12, 5, 23, 59, 59, tzinfo=BOGOTA)
            assert solicitud.vence_en.replace(tzinfo=BOGOTA) == esperado

            for fecha_invalida in (FECHA_DE_HOY, date(2026, 12, 6)):
                with pytest.raises(solicitudes.ErrorValidacionSolicitud):
                    await solicitudes.crear_solicitud(
                        sesion,
                        visitante,
                        _entrada(
                            escenario["pub_otro"],
                            tipo="reserva",
                            fecha_deseada=fecha_invalida,
                            cantidad_personas=2,
                        ),
                        ahora=AHORA,
                    )

            with pytest.raises(ValueError):
                _entrada(
                    escenario["pub_otro"],
                    tipo="reserva",
                    fecha_deseada=FECHA_VALIDA,
                    cantidad_personas=0,
                )

    asyncio.run(caso())


def test_envios_repetidos_se_rechazan_y_tras_cancelar_se_permiten(
    fabrica: async_sessionmaker[AsyncSession],
    escenario: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            _, _, normal, visitante, _ = await _actores(sesion)
            primera = await solicitudes.crear_solicitud(
                sesion, visitante, _entrada(escenario["pub_normal"])
            )
            with pytest.raises(solicitudes.ErrorConflictoSolicitud) as error:
                await solicitudes.crear_solicitud(
                    sesion, visitante, _entrada(escenario["pub_normal"])
                )
            assert primera.radicado in str(error.value)

            await solicitudes.cancelar_solicitud(sesion, visitante, primera.identificador)
            assert primera.estado == "cancelada"
            segunda = await solicitudes.crear_solicitud(
                sesion, visitante, _entrada(escenario["pub_normal"])
            )
            assert segunda.identificador != primera.identificador
            await sesion.commit()

    asyncio.run(caso())


def test_autoaceptacion_y_moderacion(
    fabrica: async_sessionmaker[AsyncSession],
    escenario: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            administrador, confianza, _, visitante, _ = await _actores(sesion)
            solicitud = await solicitudes.crear_solicitud(
                sesion,
                visitante,
                _entrada(
                    escenario["pub_confianza"],
                    tipo="reserva",
                    fecha_deseada=FECHA_VALIDA,
                    cantidad_personas=3,
                ),
                ahora=AHORA,
            )
            await sesion.commit()
            assert solicitud.estado == "aceptada_auto"
            assert [entrada.estado_nuevo for entrada in solicitud.historial] == [
                "recibida",
                "aceptada_auto",
            ]
            assert any(
                "moderación" in aviso.texto
                for aviso in await _avisos_de(sesion, administrador.identificador)
            )

            with pytest.raises(PermisoDenegado):
                await solicitudes.moderar_solicitud(
                    sesion, confianza, solicitud.identificador, True
                )

            confirmada = await solicitudes.moderar_solicitud(
                sesion, administrador, solicitud.identificador, True
            )
            assert confirmada.estado == "aceptada"
            avisos_visitante = await _avisos_de(sesion, visitante.identificador)
            assert any("confirmada" in aviso.texto for aviso in avisos_visitante)

            segunda = await solicitudes.crear_solicitud(
                sesion,
                visitante,
                _entrada(
                    escenario["pub_confianza"],
                    tipo="reserva",
                    fecha_deseada=FECHA_VALIDA,
                    cantidad_personas=2,
                ),
                ahora=AHORA,
            )
            with pytest.raises(solicitudes.ErrorValidacionSolicitud):
                await solicitudes.moderar_solicitud(
                    sesion, administrador, segunda.identificador, False, "abc"
                )
            anulada = await solicitudes.moderar_solicitud(
                sesion,
                administrador,
                segunda.identificador,
                False,
                "No cumple las condiciones de confianza.",
            )
            assert anulada.estado == "anulada"
            assert anulada.motivo == "No cumple las condiciones de confianza."

            informacion = await solicitudes.crear_solicitud(
                sesion, visitante, _entrada(escenario["pub_confianza"])
            )
            assert informacion.estado == "recibida"
            await sesion.commit()

    asyncio.run(caso())


def test_prestador_toma_y_responde(
    fabrica: async_sessionmaker[AsyncSession],
    escenario: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            _, confianza, normal, visitante, visitante_dos = await _actores(sesion)
            solicitud = await solicitudes.crear_solicitud(
                sesion,
                visitante,
                _entrada(
                    escenario["pub_normal"],
                    tipo="reserva",
                    fecha_deseada=FECHA_VALIDA,
                    cantidad_personas=2,
                ),
                ahora=AHORA,
            )
            await sesion.commit()

            with pytest.raises(solicitudes.ErrorConflictoSolicitud):
                await solicitudes.tomar_solicitud(sesion, confianza, solicitud.identificador)
            with pytest.raises(PermisoDenegado):
                await solicitudes.tomar_solicitud(sesion, visitante_dos, solicitud.identificador)

            tomada = await solicitudes.tomar_solicitud(sesion, normal, solicitud.identificador)
            assert tomada.estado == "en_revision"
            avisos_visitante = await _avisos_de(sesion, visitante.identificador)
            assert any("en revisión" in aviso.texto for aviso in avisos_visitante)

            with pytest.raises(solicitudes.ErrorConflictoSolicitud):
                await solicitudes.tomar_solicitud(sesion, normal, solicitud.identificador)

            aceptada = await solicitudes.responder_solicitud(
                sesion, normal, solicitud.identificador, True
            )
            assert aceptada.estado == "aceptada"
            assert any(
                "aceptada" in aviso.texto
                for aviso in await _avisos_de(sesion, visitante.identificador)
            )

            with pytest.raises(solicitudes.ErrorConflictoSolicitud):
                await solicitudes.responder_solicitud(sesion, normal, solicitud.identificador, True)
            await sesion.commit()

    asyncio.run(caso())


def test_prestador_responde_informacion(
    fabrica: async_sessionmaker[AsyncSession],
    escenario: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            _, _, normal, visitante, _ = await _actores(sesion)
            solicitud = await solicitudes.crear_solicitud(
                sesion, visitante, _entrada(escenario["pub_normal"])
            )
            await sesion.commit()

            with pytest.raises(solicitudes.ErrorConflictoSolicitud):
                await solicitudes.responder_solicitud(sesion, normal, solicitud.identificador, True)

            respondida = await solicitudes.responder_informacion(
                sesion,
                normal,
                solicitud.identificador,
                "Sí, hay disponibilidad y el precio es de 250.000 por noche.",
            )
            assert respondida.estado == "respondida"
            assert "250.000" in (respondida.respuesta or "")
            assert [paso.estado_nuevo for paso in respondida.historial] == [
                "recibida",
                "en_revision",
                "respondida",
            ]
            assert any(
                "250.000" in aviso.texto
                for aviso in await _avisos_de(sesion, visitante.identificador)
            )

            with pytest.raises(solicitudes.ErrorConflictoSolicitud):
                await solicitudes.responder_informacion(
                    sesion, normal, solicitud.identificador, "Otra respuesta distinta."
                )
            await sesion.commit()

    asyncio.run(caso())


def test_rechazo_exige_motivo(
    fabrica: async_sessionmaker[AsyncSession],
    escenario: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            _, _, normal, visitante, _ = await _actores(sesion)
            solicitud = await solicitudes.crear_solicitud(
                sesion, visitante, _entrada(escenario["pub_normal"])
            )
            await solicitudes.tomar_solicitud(sesion, normal, solicitud.identificador)
            with pytest.raises(solicitudes.ErrorValidacionSolicitud):
                await solicitudes.responder_solicitud(
                    sesion, normal, solicitud.identificador, False, "no"
                )
            rechazada = await solicitudes.responder_solicitud(
                sesion, normal, solicitud.identificador, False, "No hay cupo disponible."
            )
            assert rechazada.estado == "rechazada"
            assert rechazada.motivo == "No hay cupo disponible."
            await sesion.commit()

    asyncio.run(caso())


def test_cancelacion_solo_en_estados_abiertos(
    fabrica: async_sessionmaker[AsyncSession],
    escenario: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            _, _, normal, visitante, visitante_dos = await _actores(sesion)
            solicitud = await solicitudes.crear_solicitud(
                sesion, visitante, _entrada(escenario["pub_normal"])
            )
            await sesion.commit()

            with pytest.raises(solicitudes.ErrorConflictoSolicitud):
                await solicitudes.cancelar_solicitud(sesion, visitante_dos, solicitud.identificador)

            cancelada = await solicitudes.cancelar_solicitud(
                sesion, visitante, solicitud.identificador
            )
            assert cancelada.estado == "cancelada"
            assert any(
                "cancelada" in aviso.texto
                for aviso in await _avisos_de(sesion, normal.identificador)
            )

            with pytest.raises(solicitudes.ErrorConflictoSolicitud):
                await solicitudes.cancelar_solicitud(sesion, visitante, solicitud.identificador)

            otra = await solicitudes.crear_solicitud(
                sesion,
                visitante,
                _entrada(
                    escenario["pub_normal"],
                    tipo="reserva",
                    fecha_deseada=FECHA_VALIDA,
                    cantidad_personas=2,
                ),
                ahora=AHORA,
            )
            await solicitudes.tomar_solicitud(sesion, normal, otra.identificador)
            await solicitudes.responder_solicitud(sesion, normal, otra.identificador, True)
            with pytest.raises(solicitudes.ErrorConflictoSolicitud):
                await solicitudes.cancelar_solicitud(sesion, visitante, otra.identificador)
            await sesion.commit()

    asyncio.run(caso())


def test_vencimiento_marca_abiertas_y_avisa_a_ambas_partes(
    fabrica: async_sessionmaker[AsyncSession],
    escenario: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            _, _, normal, visitante, _ = await _actores(sesion)
            solicitud = await solicitudes.crear_solicitud(
                sesion,
                visitante,
                _entrada(
                    escenario["pub_normal"],
                    tipo="reserva",
                    fecha_deseada=FECHA_VALIDA,
                    cantidad_personas=2,
                ),
                ahora=AHORA,
            )
            informacion = await solicitudes.crear_solicitud(
                sesion, visitante, _entrada(escenario["pub_otro"])
            )
            await sesion.commit()
            assert solicitud.estado == "recibida"

            vencidas = await solicitudes.marcar_vencidas(
                sesion,
                ahora=datetime(2026, 12, 6, 12, 0, tzinfo=BOGOTA),
            )
            await sesion.commit()
            assert [item.identificador for item in vencidas] == [solicitud.identificador]
            assert solicitud.estado == "vencida"
            assert informacion.estado == "recibida"
            assert any(
                "venció" in aviso.texto
                for aviso in await _avisos_de(sesion, visitante.identificador)
            )
            assert any(
                "vencida" in aviso.texto for aviso in await _avisos_de(sesion, normal.identificador)
            )
            assert await solicitudes.marcar_vencidas(sesion) == []

    asyncio.run(caso())


def test_trabajador_procesa_vencimientos_y_avisos(
    fabrica: async_sessionmaker[AsyncSession],
    escenario: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            _, _, normal, visitante, _ = await _actores(sesion)
            await solicitudes.crear_solicitud(
                sesion,
                visitante,
                _entrada(
                    escenario["pub_normal"],
                    tipo="reserva",
                    fecha_deseada=FECHA_VALIDA,
                    cantidad_personas=2,
                ),
                ahora=AHORA,
            )
            await sesion.commit()

        class BotFalso:
            def __init__(self) -> None:
                self.enviados: list[tuple[int, str]] = []

            async def send_message(self, chat_id: int, texto: str, **kwargs):
                self.enviados.append((chat_id, texto))
                return True

        bot = BotFalso()
        vencidas, enviados, fallidos = await procesar_una_vez(
            bot,
            fabrica,
            ahora=datetime(2026, 12, 6, 12, 0, tzinfo=BOGOTA),
        )
        assert vencidas == 1
        assert enviados == 3
        assert fallidos == 0
        assert {destinatario for destinatario, _ in bot.enviados} == {
            visitante.identificador_telegram,
            normal.identificador_telegram,
        }
        assert any("venció" in texto for _, texto in bot.enviados)
        async with fabrica() as sesion:
            assert await avisos.pendientes(sesion) == []

    asyncio.run(caso())


def test_bandeja_de_salida_envia_y_reintenta(
    fabrica: async_sessionmaker[AsyncSession],
    escenario: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            _, _, normal, visitante, _ = await _actores(sesion)
            await solicitudes.crear_solicitud(sesion, visitante, _entrada(escenario["pub_normal"]))
            await sesion.commit()

            enviados: list[tuple[int, str]] = []

            async def entregar(destinatario: int, texto: str) -> bool:
                enviados.append((destinatario, texto))
                return True

            assert await avisos.despachar_pendientes(sesion, entregar) == (1, 0)
            await sesion.commit()
            assert enviados[0][0] == NORMAL
            pendientes = await avisos.pendientes(sesion)
            assert pendientes == []

            await solicitudes.crear_solicitud(
                sesion,
                visitante,
                _entrada(
                    escenario["pub_otro"],
                    tipo="reserva",
                    fecha_deseada=FECHA_VALIDA,
                    cantidad_personas=1,
                ),
                ahora=AHORA,
            )
            await sesion.commit()

            async def fallar(destinatario: int, texto: str) -> bool:
                return False

            for _ in range(avisos.MAXIMO_INTENTOS):
                await avisos.despachar_pendientes(sesion, fallar)
                await sesion.commit()
            restantes = await avisos.pendientes(sesion)
            assert restantes == []
            fallido = await sesion.scalar(
                select(AvisoSalida).order_by(AvisoSalida.identificador.desc()).limit(1)
            )
            assert fallido is not None
            assert fallido.estado == "fallido"
            assert fallido.intentos == avisos.MAXIMO_INTENTOS

    asyncio.run(caso())


def test_consultas_y_permisos(
    fabrica: async_sessionmaker[AsyncSession],
    escenario: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            administrador, confianza, normal, visitante, visitante_dos = await _actores(sesion)
            propia = await solicitudes.crear_solicitud(
                sesion, visitante, _entrada(escenario["pub_normal"])
            )
            ajena = await solicitudes.crear_solicitud(
                sesion,
                visitante_dos,
                _entrada(
                    escenario["pub_confianza"],
                    tipo="reserva",
                    fecha_deseada=FECHA_VALIDA,
                    cantidad_personas=2,
                ),
                ahora=AHORA,
            )
            await sesion.commit()

            enviadas = await solicitudes.listar_enviadas(sesion, visitante)
            assert [item.identificador for item in enviadas] == [propia.identificador]

            bandeja = await solicitudes.bandeja_prestador(sesion, normal)
            assert [item.identificador for item in bandeja] == [propia.identificador]
            assert await solicitudes.bandeja_prestador(sesion, confianza) == [ajena]

            with pytest.raises(PermisoDenegado):
                await solicitudes.listar_todas(sesion, visitante)

            todas = await solicitudes.listar_todas(sesion, administrador)
            assert {item.identificador for item in todas} == {
                propia.identificador,
                ajena.identificador,
            }
            auto = await solicitudes.listar_todas(sesion, administrador, estado="aceptada_auto")
            assert [item.identificador for item in auto] == [ajena.identificador]
            por_municipio = await solicitudes.listar_todas(
                sesion, administrador, municipio_id=escenario["manizales"]
            )
            assert {item.identificador for item in por_municipio} == {
                propia.identificador,
                ajena.identificador,
            }
            assert (
                await solicitudes.listar_todas(
                    sesion, administrador, municipio_id=escenario["villamaria"]
                )
                == []
            )
            por_fecha = await solicitudes.listar_todas(
                sesion,
                administrador,
                desde=datetime.now(UTC).date(),
                hasta=datetime.now(UTC).date(),
            )
            assert {item.identificador for item in por_fecha} == {
                propia.identificador,
                ajena.identificador,
            }
            assert await solicitudes.obtener_solicitud(sesion, visitante, propia.identificador)
            with pytest.raises(solicitudes.ErrorConflictoSolicitud):
                await solicitudes.obtener_solicitud(sesion, visitante_dos, propia.identificador)

    asyncio.run(caso())


def test_api_solicitud_completa(
    escenario: dict[str, int],
    cliente_solicitudes: TestClient,
) -> None:
    cabeceras = {"X-Telegram-Init-Data": _datos_inicio(VISITANTE, "Visitante")}
    cuerpo = {
        "tipo": "reserva",
        "publicacion_id": escenario["pub_normal"],
        "fecha_deseada": (date.today() + timedelta(days=7)).isoformat(),
        "cantidad_personas": 2,
        "observaciones": "Preferimos una habitación con vista.",
    }

    sin_firma = cliente_solicitudes.post("/api/v1/solicitudes", json=cuerpo)
    assert sin_firma.status_code == 401

    creada = cliente_solicitudes.post("/api/v1/solicitudes", json=cuerpo, headers=cabeceras)
    assert creada.status_code == 201, creada.text
    datos = creada.json()
    assert datos["estado"] == "recibida"
    assert datos["puede_cancelar"] is True
    assert datos["radicado"].startswith(f"CAF-{date.today().year}-")
    identificador = datos["identificador"]

    repetida = cliente_solicitudes.post("/api/v1/solicitudes", json=cuerpo, headers=cabeceras)
    assert repetida.status_code == 409

    mias = cliente_solicitudes.get("/api/v1/solicitudes/mias", headers=cabeceras)
    assert mias.status_code == 200
    assert [item["identificador"] for item in mias.json()] == [identificador]

    resumen = cliente_solicitudes.get("/api/v1/solicitudes/resumen", headers=cabeceras)
    assert resumen.status_code == 200
    assert resumen.json()["enviadas"] == 1

    prohibida = cliente_solicitudes.get("/api/v1/solicitudes/todas", headers=cabeceras)
    assert prohibida.status_code == 403

    cabeceras_normal = {"X-Telegram-Init-Data": _datos_inicio(NORMAL, "Normal")}
    bandeja = cliente_solicitudes.get("/api/v1/solicitudes/bandeja", headers=cabeceras_normal)
    assert bandeja.status_code == 200
    assert [item["identificador"] for item in bandeja.json()] == [identificador]

    tomada = cliente_solicitudes.post(
        f"/api/v1/solicitudes/{identificador}/tomar", headers=cabeceras_normal
    )
    assert tomada.status_code == 200
    assert tomada.json()["estado"] == "en_revision"

    rechazada = cliente_solicitudes.post(
        f"/api/v1/solicitudes/{identificador}/responder",
        json={"aceptar": False, "motivo": "No hay disponibilidad."},
        headers=cabeceras_normal,
    )
    assert rechazada.status_code == 200
    assert rechazada.json()["estado"] == "rechazada"

    cancelacion = cliente_solicitudes.post(
        f"/api/v1/solicitudes/{identificador}/cancelar",
        json={},
        headers=cabeceras,
    )
    assert cancelacion.status_code == 409

    cabeceras_admin = {"X-Telegram-Init-Data": _datos_inicio(ADMINISTRADOR, "Admin")}
    todas = cliente_solicitudes.get(
        "/api/v1/solicitudes/todas",
        params={"estado": "rechazada", "municipio_id": escenario["manizales"]},
        headers=cabeceras_admin,
    )
    assert todas.status_code == 200
    assert [item["identificador"] for item in todas.json()] == [identificador]
    detalle = cliente_solicitudes.get(
        f"/api/v1/solicitudes/{identificador}", headers=cabeceras_admin
    )
    assert detalle.status_code == 200
    assert [paso["estado_nuevo"] for paso in detalle.json()["historial"]] == [
        "recibida",
        "en_revision",
        "rechazada",
    ]


def test_api_cancelacion_y_moderacion(
    escenario: dict[str, int],
    cliente_solicitudes: TestClient,
) -> None:
    cabeceras = {"X-Telegram-Init-Data": _datos_inicio(VISITANTE, "Visitante")}
    creada = cliente_solicitudes.post(
        "/api/v1/solicitudes",
        json={
            "tipo": "informacion",
            "publicacion_id": escenario["pub_normal"],
            "observaciones": "Quiero saber los precios y horarios.",
        },
        headers=cabeceras,
    )
    assert creada.status_code == 201, creada.text
    identificador = creada.json()["identificador"]

    cancelada = cliente_solicitudes.post(
        f"/api/v1/solicitudes/{identificador}/cancelar",
        json={"motivo": "Cambié de planes."},
        headers=cabeceras,
    )
    assert cancelada.status_code == 200
    assert cancelada.json()["estado"] == "cancelada"

    auto = cliente_solicitudes.post(
        "/api/v1/solicitudes",
        json={
            "tipo": "reserva",
            "publicacion_id": escenario["pub_confianza"],
            "fecha_deseada": (date.today() + timedelta(days=8)).isoformat(),
            "cantidad_personas": 4,
        },
        headers=cabeceras,
    )
    assert auto.status_code == 201, auto.text
    assert auto.json()["estado"] == "aceptada_auto"

    cabeceras_admin = {"X-Telegram-Init-Data": _datos_inicio(ADMINISTRADOR, "Admin")}
    anulada = cliente_solicitudes.post(
        f"/api/v1/solicitudes/{auto.json()['identificador']}/moderar",
        json={"aprobar": False, "motivo": "El prestador no puede atender esa fecha."},
        headers=cabeceras_admin,
    )
    assert anulada.status_code == 200
    assert anulada.json()["estado"] == "anulada"


def test_api_respuesta_de_informacion(
    escenario: dict[str, int],
    cliente_solicitudes: TestClient,
) -> None:
    cabeceras = {"X-Telegram-Init-Data": _datos_inicio(VISITANTE, "Visitante")}
    creada = cliente_solicitudes.post(
        "/api/v1/solicitudes",
        json={
            "tipo": "informacion",
            "publicacion_id": escenario["pub_normal"],
            "observaciones": "¿Tienen parqueadero y desayuno incluido?",
        },
        headers=cabeceras,
    )
    assert creada.status_code == 201, creada.text
    identificador = creada.json()["identificador"]

    cabeceras_normal = {"X-Telegram-Init-Data": _datos_inicio(NORMAL, "Normal")}
    respondida = cliente_solicitudes.post(
        f"/api/v1/solicitudes/{identificador}/responder-informacion",
        json={"respuesta": "Sí, tenemos parqueadero y desayuno incluido."},
        headers=cabeceras_normal,
    )
    assert respondida.status_code == 200, respondida.text
    assert respondida.json()["estado"] == "respondida"
    assert "desayuno" in respondida.json()["respuesta"]

    detalle = cliente_solicitudes.get(
        f"/api/v1/solicitudes/{identificador}",
        headers=cabeceras,
    )
    assert detalle.status_code == 200
    assert detalle.json()["respuesta"] == "Sí, tenemos parqueadero y desayuno incluido."
