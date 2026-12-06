"""Pruebas del reporte operativo."""

import asyncio
import hashlib
import hmac
import json
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session

from cafetur.modelos import (
    Atractivo,
    Categoria,
    Municipio,
    Prestador,
    Solicitud,
    Usuario,
)
from cafetur.permisos import PermisoDenegado
from cafetur.servicios import identidad, reportes

TOKEN = "123456:ABCDEF"
ADMINISTRADOR = 999
PRESTADOR = 201
PRESTADOR_INACTIVO = 202
VISITANTE = 203


def _datos_inicio(usuario_id: int, nombre: str = "Admin") -> str:
    valores = {
        "auth_date": str(int(time.time())),
        "query_id": "AAF-prueba",
        "user": json.dumps({"id": usuario_id, "first_name": nombre}, separators=(",", ":")),
    }
    cadena = "\n".join(f"{clave}={valor}" for clave, valor in sorted(valores.items()))
    secreto = hmac.new(b"WebAppData", TOKEN.encode("utf-8"), hashlib.sha256).digest()
    valores["hash"] = hmac.new(secreto, cadena.encode("utf-8"), hashlib.sha256).hexdigest()
    return urlencode(valores)


def _sembrar(motor: Engine) -> dict[str, int]:
    with Session(motor) as sesion:
        municipio = Municipio(nombre="Manizales", nombre_normalizado="manizales")
        categoria = Categoria(
            nombre="Naturaleza",
            nombre_normalizado="naturaleza",
            tipo="atractivo",
        )
        sesion.add_all([municipio, categoria])
        sesion.flush()

        administrador = Usuario(
            identificador_telegram=ADMINISTRADOR,
            nombre="Administrador",
            rol="administrador",
            estado="activo",
        )
        prestador = Usuario(
            identificador_telegram=PRESTADOR,
            nombre="Prestador",
            rol="prestador",
            estado="activo",
        )
        inactivo = Usuario(
            identificador_telegram=PRESTADOR_INACTIVO,
            nombre="Inactivo",
            rol="prestador",
            estado="inactivo",
        )
        visitante = Usuario(
            identificador_telegram=VISITANTE,
            nombre="Visitante",
            rol="visitante",
            estado="activo",
        )
        sesion.add_all([administrador, prestador, inactivo, visitante])
        sesion.flush()

        aprobado = Prestador(
            usuario_id=prestador.identificador,
            municipio_id=municipio.identificador,
            nombre_negocio="Negocio Activo",
            nombre_negocio_normalizado="negocio activo",
            estado="aprobado",
        )
        inactivo_perfil = Prestador(
            usuario_id=inactivo.identificador,
            municipio_id=municipio.identificador,
            nombre_negocio="Negocio Inactivo",
            nombre_negocio_normalizado="negocio inactivo",
            estado="aprobado",
        )
        sesion.add_all([aprobado, inactivo_perfil])
        sesion.flush()

        pendiente = Atractivo(
            tipo="atractivo",
            nombre="Pendiente",
            nombre_normalizado="pendiente",
            descripcion="Publicación pendiente de revisión.",
            municipio_id=municipio.identificador,
            categoria_id=categoria.identificador,
            prestador_id=aprobado.identificador,
            estado="pendiente",
        )
        publicada = Atractivo(
            tipo="atractivo",
            nombre="Publicada",
            nombre_normalizado="publicada",
            descripcion="Publicación visible en el catálogo.",
            municipio_id=municipio.identificador,
            categoria_id=categoria.identificador,
            prestador_id=aprobado.identificador,
            estado="publicado",
        )
        sesion.add_all([pendiente, publicada])
        sesion.flush()

        ahora = datetime.now(UTC)
        sesion.add_all(
            [
                Solicitud(
                    publicacion_id=publicada.identificador,
                    usuario_id=visitante.identificador,
                    tipo="informacion",
                    radicado="CAF-2026-000001",
                    estado="recibida",
                    creado_en=ahora,
                ),
                Solicitud(
                    publicacion_id=publicada.identificador,
                    usuario_id=visitante.identificador,
                    tipo="reserva",
                    radicado="CAF-2026-000002",
                    estado="aceptada",
                    creado_en=ahora - timedelta(days=5),
                ),
                Solicitud(
                    publicacion_id=publicada.identificador,
                    usuario_id=visitante.identificador,
                    tipo="informacion",
                    radicado="CAF-2026-000003",
                    estado="cancelada",
                    creado_en=ahora - timedelta(days=100),
                ),
            ]
        )
        sesion.commit()
        return {
            "publicacion_pendiente": pendiente.identificador,
            "publicacion_publicada": publicada.identificador,
        }


@pytest.fixture()
def fabrica(motor_sincrono: tuple[Engine, Path]) -> Iterator[async_sessionmaker[AsyncSession]]:
    _, ruta = motor_sincrono
    motor = create_async_engine(f"sqlite+aiosqlite:///{ruta.as_posix()}")
    yield async_sessionmaker(motor, expire_on_commit=False)
    asyncio.run(motor.dispose())


@pytest.fixture()
def cliente_reportes(
    monkeypatch: pytest.MonkeyPatch,
    motor_sincrono: tuple[Engine, Path],
) -> Iterator[TestClient]:
    _, ruta = motor_sincrono
    monkeypatch.setenv("CAFETUR_BASE_DATOS", f"sqlite+aiosqlite:///{ruta.as_posix()}")
    monkeypatch.setenv("CAFETUR_TOKEN_TELEGRAM", TOKEN)
    monkeypatch.setenv("CAFETUR_IDENTIFICADOR_ADMINISTRADOR", str(ADMINISTRADOR))
    monkeypatch.setenv("CAFETUR_ENTORNO", "desarrollo")
    monkeypatch.setenv("CAFETUR_NIVEL_REGISTRO", "CRITICAL")
    from cafetur.configuracion import obtener_configuracion
    from cafetur.servidor import crear_aplicacion

    obtener_configuracion.cache_clear()
    with TestClient(crear_aplicacion()) as cliente:
        yield cliente
    obtener_configuracion.cache_clear()


def test_reporte_agrega_conteos_y_rango(
    fabrica: async_sessionmaker[AsyncSession],
    motor_sincrono: tuple[Engine, Path],
) -> None:
    motor, _ = motor_sincrono
    _sembrar(motor)

    async def caso() -> None:
        async with fabrica() as sesion:
            administrador = await identidad.resolver_usuario(
                sesion, ADMINISTRADOR, "Administrador", ADMINISTRADOR
            )
            visitante = await identidad.resolver_usuario(sesion, VISITANTE, "Visitante")
            hoy = datetime.now(UTC).date()
            reporte = await reportes.generar_reporte(
                sesion,
                administrador,
                desde=hoy - timedelta(days=30),
                hasta=hoy,
            )
            assert reporte.publicaciones_pendientes == 1
            assert reporte.publicaciones_publicadas == 1
            assert reporte.prestadores_activos == 1
            assert reporte.solicitudes_recibidas == 2
            assert reporte.solicitudes_por_estado == {"aceptada": 1, "recibida": 1}

            with pytest.raises(PermisoDenegado):
                await reportes.generar_reporte(sesion, visitante, desde=hoy, hasta=hoy)

            with pytest.raises(reportes.ErrorReporte):
                await reportes.generar_reporte(
                    sesion, administrador, desde=hoy, hasta=hoy - timedelta(days=1)
                )
            with pytest.raises(reportes.ErrorReporte):
                await reportes.generar_reporte(
                    sesion,
                    administrador,
                    desde=hoy - timedelta(days=reportes.MAXIMO_DIAS + 1),
                    hasta=hoy,
                )

    asyncio.run(caso())


def test_api_reporte_exige_administrador(
    cliente_reportes: TestClient,
    motor_sincrono: tuple[Engine, Path],
) -> None:
    motor, _ = motor_sincrono
    _sembrar(motor)

    cabeceras_admin = {"X-Telegram-Init-Data": _datos_inicio(ADMINISTRADOR)}
    cabeceras_visitante = {"X-Telegram-Init-Data": _datos_inicio(VISITANTE, "Visitante")}
    hoy = datetime.now(UTC).date().isoformat()

    respuesta = cliente_reportes.get(
        "/api/v1/reportes",
        params={
            "desde": (datetime.now(UTC).date() - timedelta(days=30)).isoformat(),
            "hasta": hoy,
        },
        headers=cabeceras_admin,
    )
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["publicaciones_pendientes"] == 1
    assert respuesta.json()["solicitudes_recibidas"] == 2

    prohibida = cliente_reportes.get("/api/v1/reportes", headers=cabeceras_visitante)
    assert prohibida.status_code == 403

    sin_firma = cliente_reportes.get("/api/v1/reportes")
    assert sin_firma.status_code == 401

    invalida = cliente_reportes.get(
        "/api/v1/reportes",
        params={
            "desde": hoy,
            "hasta": (datetime.now(UTC).date() - timedelta(days=2)).isoformat(),
        },
        headers=cabeceras_admin,
    )
    assert invalida.status_code == 422
