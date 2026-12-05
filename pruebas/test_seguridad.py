"""Pruebas de cabeceras de seguridad y configuración de producción."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine


def test_cabeceras_de_seguridad(cliente: TestClient) -> None:
    respuesta = cliente.get("/salud")
    assert respuesta.status_code == 200
    assert respuesta.headers["x-content-type-options"] == "nosniff"
    assert respuesta.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in respuesta.headers["content-security-policy"]
    assert "script-src 'self' https://telegram.org" in respuesta.headers["content-security-policy"]
    assert respuesta.headers["referrer-policy"] == "strict-origin-when-cross-origin"


def test_miniapp_permite_marco_de_telegram(cliente: TestClient) -> None:
    respuesta = cliente.get("/mini/index.html")
    assert respuesta.status_code == 200
    assert "x-frame-options" not in respuesta.headers
    politicas = respuesta.headers["content-security-policy"]
    assert "frame-ancestors 'self'" in politicas
    assert "https://web.telegram.org" in politicas
    assert "frame-ancestors 'none'" not in politicas


def test_documentacion_oculta_en_produccion(
    monkeypatch: pytest.MonkeyPatch,
    motor_sincrono: tuple[Engine, Path],
) -> None:
    _, ruta = motor_sincrono
    monkeypatch.setenv("CAFETUR_BASE_DATOS", f"sqlite+aiosqlite:///{ruta.as_posix()}")
    monkeypatch.setenv("CAFETUR_ENTORNO", "produccion")
    monkeypatch.setenv("CAFETUR_TOKEN_TELEGRAM", "")
    monkeypatch.setenv("CAFETUR_NIVEL_REGISTRO", "CRITICAL")
    from cafetur.configuracion import obtener_configuracion
    from cafetur.servidor import crear_aplicacion

    obtener_configuracion.cache_clear()
    try:
        with TestClient(crear_aplicacion()) as cliente:
            assert cliente.get("/salud").status_code == 200
            assert cliente.get("/docs").status_code == 404
            assert cliente.get("/redoc").status_code == 404
            assert cliente.get("/openapi.json").status_code == 404
            assert "strict-transport-security" in cliente.get("/salud").headers
    finally:
        obtener_configuracion.cache_clear()
