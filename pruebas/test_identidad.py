"""Pruebas de identidad, permisos y cuentas de prestador."""

import asyncio
import hashlib
import hmac
import json
import time
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session

from cafetur.modelos import Municipio, Prestador, Usuario
from cafetur.permisos import PermisoDenegado, es_propietario, exigir, puede
from cafetur.servicios import identidad
from cafetur.servicios.sesion import ErrorSesion, validar_datos_inicio

TOKEN = "123456:ABCDEF"
ADMINISTRADOR = 999


@pytest.fixture()
def fabrica(motor_sincrono: tuple[Engine, Path]) -> Iterator[async_sessionmaker[AsyncSession]]:
    """Fábrica de sesiones asíncronas sobre la base temporal compartida."""
    _, ruta = motor_sincrono
    motor = create_async_engine(f"sqlite+aiosqlite:///{ruta.as_posix()}")
    yield async_sessionmaker(motor, expire_on_commit=False)
    asyncio.run(motor.dispose())


@pytest.fixture()
def municipios(motor_sincrono: tuple[Engine, Path]) -> dict[str, int]:
    """Siembra un municipio activo y otro inactivo."""
    motor, _ = motor_sincrono
    with Session(motor) as sesion:
        activo = Municipio(nombre="Manizales", nombre_normalizado="manizales")
        inactivo = Municipio(
            nombre="Inactivo",
            nombre_normalizado="inactivo",
            activo=False,
        )
        sesion.add_all([activo, inactivo])
        sesion.commit()
        return {"activo": activo.identificador, "inactivo": inactivo.identificador}


@pytest.fixture()
def cliente_identidad(
    monkeypatch: pytest.MonkeyPatch,
    motor_sincrono: tuple[Engine, Path],
) -> Iterator[TestClient]:
    """Cliente de pruebas con token de Telegram y administrador configurado."""
    _, ruta = motor_sincrono
    monkeypatch.setenv("CAFETUR_BASE_DATOS", f"sqlite+aiosqlite:///{ruta.as_posix()}")
    monkeypatch.setenv("CAFETUR_TOKEN_TELEGRAM", TOKEN)
    monkeypatch.setenv("CAFETUR_SECRETO_WEBHOOK", "")
    monkeypatch.setenv("CAFETUR_IDENTIFICADOR_ADMINISTRADOR", str(ADMINISTRADOR))
    monkeypatch.setenv("CAFETUR_NIVEL_REGISTRO", "CRITICAL")

    from cafetur.configuracion import obtener_configuracion
    from cafetur.servidor import crear_aplicacion

    obtener_configuracion.cache_clear()
    with TestClient(crear_aplicacion()) as cliente:
        yield cliente
    obtener_configuracion.cache_clear()


def _datos_inicio(
    usuario_id: int,
    nombre: str = "Ana",
    antiguedad: int = 0,
    token: str = TOKEN,
) -> str:
    """Arma datos de inicio firmados como los envía una mini aplicación."""
    valores = {
        "auth_date": str(int(time.time()) - antiguedad),
        "query_id": "AAF-prueba",
        "user": json.dumps(
            {"id": usuario_id, "first_name": nombre},
            separators=(",", ":"),
        ),
    }
    cadena = "\n".join(f"{clave}={valor}" for clave, valor in sorted(valores.items()))
    secreto = hmac.new(b"WebAppData", token.encode("utf-8"), hashlib.sha256).digest()
    valores["hash"] = hmac.new(secreto, cadena.encode("utf-8"), hashlib.sha256).hexdigest()
    return urlencode(valores)


# --- Matriz de permisos -----------------------------------------------------


def test_matriz_de_permisos_basica() -> None:
    assert puede("visitante", "explorar_catalogo")
    assert not puede("visitante", "crear_publicacion_propia")
    assert puede("prestador", "crear_publicacion_propia")
    assert not puede("prestador", "aprobar_prestadores")
    assert puede("administrador", "aprobar_prestadores")
    assert puede("administrador", "crear_publicacion_propia")


def test_capacidad_desconocida_es_error() -> None:
    with pytest.raises(ValueError):
        puede("visitante", "capacidad_inexistente")


def test_exigir_lanza_permiso_denegado() -> None:
    exigir("administrador", "gestionar_usuarios")
    with pytest.raises(PermisoDenegado):
        exigir("prestador", "gestionar_usuarios")


def test_propiedad_de_recursos() -> None:
    assert es_propietario("administrador", None, 42)
    assert es_propietario("prestador", 7, 7)
    assert not es_propietario("prestador", 7, 8)
    assert not es_propietario("visitante", None, None)


# --- Servicio de identidad -------------------------------------------------


def test_resolver_usuario_crea_visitante(
    fabrica: async_sessionmaker[AsyncSession],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            usuario = await identidad.resolver_usuario(sesion, 111, "  Ana   Pérez ")
            await sesion.commit()
            assert usuario.rol == "visitante"
            assert usuario.estado == "activo"
            assert usuario.nombre == "Ana Pérez"
            assert usuario.prestador is None

            otra_vez = await identidad.resolver_usuario(sesion, 111, "Ana P.")
            assert otra_vez.identificador == usuario.identificador
            assert otra_vez.nombre == "Ana P."

    asyncio.run(caso())


def test_resolver_usuario_otorga_administrador(
    fabrica: async_sessionmaker[AsyncSession],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            usuario = await identidad.resolver_usuario(
                sesion, ADMINISTRADOR, "Admin", ADMINISTRADOR
            )
            assert usuario.rol == "administrador"
            visitante = await identidad.resolver_usuario(sesion, 222, "Otra")
            assert visitante.rol == "visitante"

    asyncio.run(caso())


def test_solicitar_cuenta_valida_nombre_y_municipio(
    fabrica: async_sessionmaker[AsyncSession],
    municipios: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            actor = await identidad.resolver_usuario(sesion, 300, "Solicitante")

            with pytest.raises(identidad.ErrorValidacion):
                await identidad.solicitar_cuenta(sesion, actor, municipios["activo"], "ab")

            with pytest.raises(identidad.ErrorValidacion):
                await identidad.solicitar_cuenta(
                    sesion, actor, municipios["inactivo"], "Negocio válido"
                )

            with pytest.raises(identidad.ErrorValidacion):
                await identidad.solicitar_cuenta(sesion, actor, 999_999, "Negocio válido")

    asyncio.run(caso())


def test_flujo_de_solicitud_aprobacion_y_rechazo(
    fabrica: async_sessionmaker[AsyncSession],
    municipios: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            visitante = await identidad.resolver_usuario(sesion, 400, "Visitante")
            administrador = await identidad.resolver_usuario(
                sesion, ADMINISTRADOR, "Admin", ADMINISTRADOR
            )
            prestador = await identidad.solicitar_cuenta(
                sesion,
                visitante,
                municipios["activo"],
                "  Hotel   del Café ",
            )
            await sesion.commit()

            assert prestador.estado == "pendiente"
            assert prestador.nombre_negocio == "Hotel del Café"
            assert prestador.nombre_negocio_normalizado == "hotel del cafe"

            with pytest.raises(PermisoDenegado):
                await identidad.listar_pendientes(sesion, visitante)

            pendientes = await identidad.listar_pendientes(sesion, administrador)
            assert [p.identificador for p in pendientes] == [prestador.identificador]
            assert await identidad.contar_pendientes(sesion, administrador) == 1

            aprobado = await identidad.aprobar_prestador(
                sesion, prestador.identificador, administrador
            )
            await sesion.commit()
            assert aprobado.estado == "aprobado"

            actualizado = await identidad.resolver_usuario(sesion, 400)
            assert actualizado.rol == "prestador"
            assert actualizado.prestador is not None
            assert actualizado.prestador.estado == "aprobado"

            with pytest.raises(identidad.ErrorConflicto):
                await identidad.solicitar_cuenta(
                    sesion, actualizado, municipios["activo"], "Otro negocio"
                )

    asyncio.run(caso())


def test_solicitud_duplicada_y_reenvio_tras_rechazo(
    fabrica: async_sessionmaker[AsyncSession],
    municipios: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            administrador = await identidad.resolver_usuario(
                sesion, ADMINISTRADOR, "Admin", ADMINISTRADOR
            )
            primero = await identidad.resolver_usuario(sesion, 500, "Primero")
            segundo = await identidad.resolver_usuario(sesion, 501, "Segundo")

            solicitud = await identidad.solicitar_cuenta(
                sesion, primero, municipios["activo"], "Café Central"
            )
            await sesion.commit()

            with pytest.raises(identidad.ErrorConflicto):
                await identidad.solicitar_cuenta(
                    sesion, segundo, municipios["activo"], "  cafe central "
                )

            await identidad.rechazar_prestador(
                sesion,
                solicitud.identificador,
                "  El nombre coincide con otro negocio ",
                administrador,
            )
            await sesion.commit()

            reenviada = await identidad.solicitar_cuenta(
                sesion, primero, municipios["activo"], "Café Central de Manizales"
            )
            await sesion.commit()
            assert reenviada.identificador == solicitud.identificador
            assert reenviada.estado == "pendiente"
            assert reenviada.motivo_rechazo is None

    asyncio.run(caso())


def test_solo_administrador_revisa_solicitudes(
    fabrica: async_sessionmaker[AsyncSession],
    municipios: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            actor = await identidad.resolver_usuario(sesion, 600, "Actor")
            administrador = await identidad.resolver_usuario(
                sesion, ADMINISTRADOR, "Admin", ADMINISTRADOR
            )
            prestador = await identidad.solicitar_cuenta(
                sesion, actor, municipios["activo"], "Negocio Propio"
            )
            await sesion.commit()

            with pytest.raises(PermisoDenegado):
                await identidad.aprobar_prestador(sesion, prestador.identificador, actor)

            with pytest.raises(identidad.ErrorValidacion):
                await identidad.rechazar_prestador(
                    sesion, prestador.identificador, "no", administrador
                )

            with pytest.raises(identidad.ErrorValidacion):
                await identidad.obtener_solicitud(sesion, 999_999, administrador)

    asyncio.run(caso())


# --- Sesión de Telegram ----------------------------------------------------


def test_firma_de_telegram_valida_y_rechaza() -> None:
    datos = _datos_inicio(700, "Lucía")
    usuario = validar_datos_inicio(datos, TOKEN)
    assert usuario["id"] == 700
    assert usuario["first_name"] == "Lucía"

    with pytest.raises(ErrorSesion):
        validar_datos_inicio(datos, "otro:token")

    with pytest.raises(ErrorSesion):
        validar_datos_inicio(_datos_inicio(700, antiguedad=90_000), TOKEN)

    with pytest.raises(ErrorSesion):
        validar_datos_inicio(None, TOKEN)


# --- Interfaz de programación ---------------------------------------------


def test_ruta_yo_exige_firma(cliente_identidad: TestClient) -> None:
    assert cliente_identidad.get("/api/v1/yo").status_code == 401

    vencida = _datos_inicio(800, antiguedad=90_000)
    respuesta = cliente_identidad.get("/api/v1/yo", headers={"X-Telegram-Init-Data": vencida})
    assert respuesta.status_code == 401


def test_ruta_yo_devuelve_rol_y_capacidades(cliente_identidad: TestClient) -> None:
    respuesta = cliente_identidad.get(
        "/api/v1/yo",
        headers={"X-Telegram-Init-Data": _datos_inicio(801, "Marta")},
    )
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["usuario"]["rol"] == "visitante"
    assert "explorar_catalogo" in cuerpo["capacidades"]
    assert cuerpo["prestador"] is None

    admin = cliente_identidad.get(
        "/api/v1/yo",
        headers={"X-Telegram-Init-Data": _datos_inicio(ADMINISTRADOR, "Admin")},
    )
    assert admin.status_code == 200
    assert admin.json()["usuario"]["rol"] == "administrador"
    assert "aprobar_prestadores" in admin.json()["capacidades"]


def test_ruta_de_solicitud_crea_y_reporta_conflictos(
    cliente_identidad: TestClient,
    municipios: dict[str, int],
) -> None:
    cabeceras = {"X-Telegram-Init-Data": _datos_inicio(802, "Pedro")}
    cuerpo = {"municipio_id": municipios["activo"], "nombre_negocio": "Finca La Loma"}

    creada = cliente_identidad.post("/api/v1/prestadores/solicitud", json=cuerpo, headers=cabeceras)
    assert creada.status_code == 201
    assert creada.json()["estado"] == "pendiente"
    assert creada.json()["municipio"] == "Manizales"

    repetida = cliente_identidad.post(
        "/api/v1/prestadores/solicitud", json=cuerpo, headers=cabeceras
    )
    assert repetida.status_code == 409

    cuenta = cliente_identidad.get("/api/v1/yo", headers=cabeceras)
    assert cuenta.status_code == 200
    assert cuenta.json()["prestador"]["nombre_negocio"] == "Finca La Loma"

    invalida = cliente_identidad.post(
        "/api/v1/prestadores/solicitud",
        json={"municipio_id": 999_999, "nombre_negocio": "Negocio Válido"},
        headers={"X-Telegram-Init-Data": _datos_inicio(803)},
    )
    assert invalida.status_code == 422

    sin_firma = cliente_identidad.post("/api/v1/prestadores/solicitud", json=cuerpo)
    assert sin_firma.status_code == 401


# --- Menú del robot --------------------------------------------------------


def _usuario(rol: str, estado_prestador: str | None = None) -> Usuario:
    usuario = Usuario(
        identificador_telegram=1,
        nombre="Prueba",
        rol=rol,
        estado="activo",
    )
    if estado_prestador is not None:
        usuario.prestador = Prestador(
            nombre_negocio="Negocio",
            nombre_negocio_normalizado="negocio",
            estado=estado_prestador,
            municipio=Municipio(nombre="Manizales", nombre_normalizado="manizales"),
        )
    return usuario


def test_menu_segun_rol() -> None:
    from cafetur.robot.manejadores import (
        puede_solicitar_cuenta,
        teclado_principal,
        texto_ayuda,
    )

    visitante = _usuario("visitante")
    assert puede_solicitar_cuenta(visitante)
    destinos = {
        boton.callback_data
        for fila in teclado_principal(visitante, "visitante").inline_keyboard
        for boton in fila
    }
    assert "prestador:solicitar" in destinos
    assert "prestador:pendientes" not in destinos
    assert "/prestador" in texto_ayuda(visitante, "visitante")

    pendiente = _usuario("visitante", "pendiente")
    assert not puede_solicitar_cuenta(pendiente)

    prestador = _usuario("prestador", "aprobado")
    assert not puede_solicitar_cuenta(prestador)
    assert "/prestador" not in texto_ayuda(prestador, "prestador")

    administrador = _usuario("administrador")
    assert puede_solicitar_cuenta(administrador)
    destinos_admin = {
        boton.callback_data
        for fila in teclado_principal(administrador, "administrador", 2).inline_keyboard
        for boton in fila
    }
    assert "prestador:pendientes" in destinos_admin
    assert "/pendientes" in texto_ayuda(administrador, "administrador")


def test_rol_visible_separa_los_flujos() -> None:
    from cafetur.configuracion import Configuracion
    from cafetur.robot import roles
    from cafetur.robot.manejadores import teclado_principal

    administrador = _usuario("administrador")
    config = Configuracion(
        identificador_administrador=administrador.identificador_telegram,
        rol_visible="visitante",
    )
    roles.limpiar_roles_visibles()
    try:
        assert roles.rol_visible(config, administrador) == "visitante"
        botones = {
            boton.callback_data
            for fila in teclado_principal(administrador, "visitante").inline_keyboard
            for boton in fila
        }
        assert "sol:mias" in botones
        assert "sol:todas" not in botones
        assert "prestador:pendientes" not in botones
        assert "publicaciones:lista" not in botones

        roles.fijar_rol_visible(administrador.identificador_telegram, "administrador")
        assert roles.rol_visible(config, administrador) == "administrador"
        botones_admin = {
            boton.callback_data
            for fila in teclado_principal(administrador, "administrador").inline_keyboard
            for boton in fila
        }
        assert "sol:todas" in botones_admin
        assert "sol:mias" not in botones_admin
    finally:
        roles.limpiar_roles_visibles()
