"""Configuración común de las pruebas."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine

from cafetur.modelos import Base


@pytest.fixture()
def motor_sincrono(tmp_path: Path) -> Iterator[tuple[Engine, Path]]:
    """Crea una base SQLite temporal con todas las tablas."""
    ruta = tmp_path / "cafetur_pruebas.db"
    motor = create_engine(f"sqlite:///{ruta.as_posix()}")
    Base.metadata.create_all(motor)

    yield motor, ruta

    motor.dispose()


@pytest.fixture()
def cliente(
    monkeypatch: pytest.MonkeyPatch, motor_sincrono: tuple[Engine, Path]
) -> Iterator[TestClient]:
    """Crea un cliente de pruebas con base temporal y sin robot."""
    _, ruta = motor_sincrono
    monkeypatch.setenv("CAFETUR_BASE_DATOS", f"sqlite+aiosqlite:///{ruta.as_posix()}")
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
