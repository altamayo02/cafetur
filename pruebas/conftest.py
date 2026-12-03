"""Configuración común de las pruebas."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def cliente(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Crea un cliente de pruebas con base de datos en memoria y sin robot."""
    monkeypatch.setenv("CAFETUR_BASE_DATOS", "sqlite+aiosqlite:///:memory:")
    monkeypatch.setenv("CAFETUR_TOKEN_TELEGRAM", "")
    monkeypatch.setenv("CAFETUR_SECRETO_WEBHOOK", "")
    monkeypatch.setenv("CAFETUR_NIVEL_REGISTRO", "CRITICAL")

    from cafetur.configuracion import obtener_configuracion
    from cafetur.servidor import crear_aplicacion

    obtener_configuracion.cache_clear()
    aplicacion = crear_aplicacion()

    with TestClient(aplicacion) as cliente_prueba:
        yield cliente_prueba

    obtener_configuracion.cache_clear()
