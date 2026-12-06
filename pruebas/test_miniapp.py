"""Pruebas de las mini aplicaciones, initData y rutas de apoyo."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from cafetur.esquemas.asistente import AccionAsistente
from cafetur.modelos import Municipio
from cafetur.robot.asistente import teclado_acciones
from cafetur.robot.miniapp import boton_mini, es_url_miniapp_valida
from cafetur.robot.reportes import teclado_reportes
from cafetur.servicios.sesion import (
    ErrorSesion,
    crear_datos_inicio,
    validar_datos_inicio,
)

TOKEN = "123456:ABCDEF"
ADMINISTRADOR = 1703608490
DIRECTORIO = Path("miniapp").resolve()


def _configurar_entorno(
    monkeypatch: pytest.MonkeyPatch, ruta: Path, entorno: str = "desarrollo"
) -> None:
    monkeypatch.setenv("CAFETUR_BASE_DATOS", f"sqlite+aiosqlite:///{ruta.as_posix()}")
    monkeypatch.setenv("CAFETUR_TOKEN_TELEGRAM", TOKEN)
    monkeypatch.setenv("CAFETUR_IDENTIFICADOR_ADMINISTRADOR", str(ADMINISTRADOR))
    monkeypatch.setenv("CAFETUR_ENTORNO", entorno)
    monkeypatch.setenv("CAFETUR_NIVEL_REGISTRO", "CRITICAL")
    monkeypatch.setenv("CAFETUR_DIRECTORIO_MINIAPP", str(DIRECTORIO))
    monkeypatch.setenv("CAFETUR_PERMITIR_INIT_DATA_DEV", "true")


@pytest.fixture()
def cliente_miniapp(
    monkeypatch: pytest.MonkeyPatch,
    motor_sincrono: tuple[Engine, Path],
) -> TestClient:
    _, ruta = motor_sincrono
    _configurar_entorno(monkeypatch, ruta)
    from cafetur.configuracion import obtener_configuracion
    from cafetur.servidor import crear_aplicacion

    obtener_configuracion.cache_clear()
    with TestClient(crear_aplicacion()) as cliente:
        yield cliente
    obtener_configuracion.cache_clear()


def test_crear_datos_inicio_se_valida() -> None:
    ahora = datetime.now(UTC)
    datos = crear_datos_inicio(123, "Ana", TOKEN, ahora=ahora)
    usuario = validar_datos_inicio(datos, TOKEN, ahora=ahora)
    assert usuario["id"] == 123
    assert usuario["first_name"] == "Ana"

    with pytest.raises(ErrorSesion):
        crear_datos_inicio(123, "Ana", "")


def test_validacion_de_url_para_telegram() -> None:
    assert es_url_miniapp_valida("https://cafetur.test")
    assert es_url_miniapp_valida("http://192.168.1.90:8000")
    assert not es_url_miniapp_valida("http://localhost:8000")
    assert not es_url_miniapp_valida("http://127.0.0.1:8000")
    assert not es_url_miniapp_valida("http://[::1]:8000")
    assert not es_url_miniapp_valida("")
    assert not es_url_miniapp_valida("no-es-una-url")

    assert boton_mini("Abrir", "http://localhost:8000", "formulario.html") is None

    externo = boton_mini("Abrir", "http://192.168.1.90:8000", "galeria.html?id=1")
    assert externo is not None
    assert externo.web_app is None
    assert "externo" in externo.text
    assert externo.url == "http://192.168.1.90:8000/mini/galeria.html?id=1"

    boton = boton_mini("Abrir", "https://cafetur.test", "galeria.html?id=1")
    assert boton is not None
    assert boton.web_app is not None
    assert boton.web_app.url == "https://cafetur.test/mini/galeria.html?id=1"


def test_ruta_dev_entrega_init_data(cliente_miniapp: TestClient) -> None:
    respuesta = cliente_miniapp.get("/api/v1/dev/init-data")
    assert respuesta.status_code == 200, respuesta.text
    usuario = validar_datos_inicio(respuesta.json()["init_data"], TOKEN)
    assert usuario["id"] == ADMINISTRADOR


def test_ruta_dev_no_existe_en_produccion(
    monkeypatch: pytest.MonkeyPatch,
    motor_sincrono: tuple[Engine, Path],
) -> None:
    _, ruta = motor_sincrono
    _configurar_entorno(monkeypatch, ruta, "produccion")
    from cafetur.configuracion import obtener_configuracion
    from cafetur.servidor import crear_aplicacion

    obtener_configuracion.cache_clear()
    try:
        with TestClient(crear_aplicacion()) as cliente:
            assert cliente.get("/api/v1/dev/init-data").status_code == 404
    finally:
        obtener_configuracion.cache_clear()


def test_ruta_dev_se_puede_desactivar(
    monkeypatch: pytest.MonkeyPatch,
    motor_sincrono: tuple[Engine, Path],
) -> None:
    _, ruta = motor_sincrono
    _configurar_entorno(monkeypatch, ruta)
    monkeypatch.setenv("CAFETUR_PERMITIR_INIT_DATA_DEV", "false")
    from cafetur.configuracion import obtener_configuracion
    from cafetur.servidor import crear_aplicacion

    obtener_configuracion.cache_clear()
    try:
        with TestClient(crear_aplicacion()) as cliente:
            assert cliente.get("/api/v1/dev/init-data").status_code == 404
    finally:
        obtener_configuracion.cache_clear()


def test_municipios_activos_incluye_sin_publicaciones(
    cliente_miniapp: TestClient,
    motor_sincrono: tuple[Engine, Path],
) -> None:
    motor, _ = motor_sincrono
    with Session(motor) as sesion:
        sesion.add(Municipio(nombre="Pereira", nombre_normalizado="pereira"))
        sesion.commit()

    activos = cliente_miniapp.get("/api/v1/municipios/activos")
    assert activos.status_code == 200, activos.text
    assert any(item["nombre"] == "Pereira" for item in activos.json())
    assert cliente_miniapp.get("/api/v1/municipios").json() == []


def test_mapa_solo_ofrece_enlace_externo_de_respaldo(cliente_miniapp: TestClient) -> None:
    html = cliente_miniapp.get("/mini/mapa.html").text
    assert "Abrir en OpenStreetMap" not in html
    assert 'id="respaldo"' in html
    assert "Buscar en OpenStreetMap" in html
    assert html.count("colaboradores de") == 1
    assert html.count("openstreetmap.org/copyright") == 1
    assert '<p class="pie">' not in html
    assert 'id="direccion"' not in html
    assert 'id="cerrar-abajo"' not in html
    assert ">Cerrar<" not in html
    assert 'class="pagina-mapa"' in html


def test_paginas_estaticas_de_miniapp(cliente_miniapp: TestClient) -> None:
    paginas = {
        "/mini/": "Galería, mapa y formulario",
        "/mini/galeria.html": "Galería",
        "/mini/mapa.html": "OpenStreetMap",
        "/mini/formulario.html": "Nueva publicación",
        "/mini/reportes.html": "Reportes",
    }
    for ruta, texto in paginas.items():
        respuesta = cliente_miniapp.get(ruta)
        assert respuesta.status_code == 200, f"{ruta}: {respuesta.status_code}"
        assert texto in respuesta.text

    formulario = cliente_miniapp.get("/mini/formulario.html").text
    assert 'id="cerrar-exito"' not in formulario
    assert ">Cerrar<" not in formulario

    reportes = cliente_miniapp.get("/mini/reportes.html").text
    assert 'id="periodos"' in reportes
    assert 'id="resumen"' in reportes
    assert 'id="estados"' in reportes
    assert ">Cerrar<" not in reportes


def test_teclado_acciones_del_asistente() -> None:
    from cafetur.configuracion import Configuracion

    acciones = [
        AccionAsistente(tipo="ver_publicacion", id=12),
        AccionAsistente(tipo="ver_mapa", id=12),
        AccionAsistente(tipo="contactar_admin"),
    ]
    config = Configuracion(
        url_publica="https://cafetur.test",
        identificador_administrador=123,
    )
    teclado = teclado_acciones(config, acciones, "visitante")
    assert teclado is not None
    callbacks = {boton.callback_data for fila in teclado.inline_keyboard for boton in fila}
    assert "publicacion:12" in callbacks
    assert "asistente:admin" in callbacks
    web_apps = {
        boton.web_app.url
        for fila in teclado.inline_keyboard
        for boton in fila
        if boton.web_app is not None
    }
    assert "https://cafetur.test/mini/mapa.html?id=12" in web_apps

    local = Configuracion(
        url_publica="http://localhost:8000",
        identificador_administrador=123,
    )
    teclado_local = teclado_acciones(local, acciones, "visitante")
    assert teclado_local is not None
    assert all(boton.web_app is None for fila in teclado_local.inline_keyboard for boton in fila)

    teclado_admin = teclado_acciones(
        config,
        [AccionAsistente(tipo="contactar_admin")],
        "administrador",
    )
    assert teclado_admin is not None
    callbacks_admin = {
        boton.callback_data for fila in teclado_admin.inline_keyboard for boton in fila
    }
    assert "asistente:admin" not in callbacks_admin
    assert {"destinos", "agenda"} <= callbacks_admin


def test_teclado_reportes_abre_mini_app_segun_url() -> None:
    web = teclado_reportes(30, "https://cafetur.test")
    primer = web.inline_keyboard[0][0]
    assert primer.web_app is not None
    assert primer.web_app.url == "https://cafetur.test/mini/reportes.html"

    externo = teclado_reportes(7, "http://192.168.1.90:8000")
    primer = externo.inline_keyboard[0][0]
    assert primer.web_app is None
    assert "externo" in primer.text
    assert primer.url == "http://192.168.1.90:8000/mini/reportes.html"

    local = teclado_reportes(90, "http://localhost:8000")
    assert all(
        boton.web_app is None and "reportes.html" not in (boton.url or "")
        for fila in local.inline_keyboard
        for boton in fila
    )
