"""Pruebas del servicio de asistente conversacional."""

import asyncio
import json
from pathlib import Path

import httpx
import pytest
from sqlalchemy import Engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session

from cafetur.modelos import Atractivo, Categoria, Municipio
from cafetur.servicios.asistente import Asistente, ErrorAsistente
from cafetur.servicios.llm import ErrorProveedor, ProveedorOpenAICompatible


class ProveedorFalso:
    """Proveedor guionizado para probar herramientas y fallback."""

    nombre = "falso"
    modelo = "falso-1"

    def __init__(self, respuestas: list[object]) -> None:
        self.respuestas = list(respuestas)
        self.llamadas: list[tuple[list[dict], list[dict] | None]] = []

    async def completar(self, mensajes, herramientas=None):
        self.llamadas.append((mensajes, herramientas))
        respuesta = self.respuestas.pop(0)
        if isinstance(respuesta, Exception):
            raise respuesta
        return respuesta


def _sembrar(motor: Engine) -> int:
    with Session(motor) as sesion:
        municipio = Municipio(nombre="Manizales", nombre_normalizado="manizales")
        categoria = Categoria(
            nombre="Naturaleza",
            nombre_normalizado="naturaleza",
            tipo="atractivo",
        )
        sesion.add_all([municipio, categoria])
        sesion.flush()
        publicacion = Atractivo(
            tipo="atractivo",
            nombre="Recinto del Pensamiento",
            nombre_normalizado="recinto del pensamiento",
            descripcion="Un lugar natural en Manizales.",
            municipio_id=municipio.identificador,
            categoria_id=categoria.identificador,
            estado="publicado",
            tipo_atractivo="naturaleza",
        )
        sesion.add(publicacion)
        sesion.commit()
        return publicacion.identificador


@pytest.fixture()
def fabrica(
    motor_sincrono: tuple[Engine, Path],
) -> async_sessionmaker[AsyncSession]:
    _, ruta = motor_sincrono
    motor = create_async_engine(f"sqlite+aiosqlite:///{ruta.as_posix()}")
    return async_sessionmaker(motor, expire_on_commit=False)


def test_asistente_usa_herramientas_y_valida_acciones(
    fabrica: async_sessionmaker[AsyncSession],
    motor_sincrono: tuple[Engine, Path],
) -> None:
    motor, _ = motor_sincrono
    publicacion_id = _sembrar(motor)

    async def caso() -> None:
        async with fabrica() as sesion:
            proveedor = ProveedorFalso(
                [
                    {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "llamada-1",
                                "type": "function",
                                "function": {
                                    "name": "buscar_publicaciones",
                                    "arguments": json.dumps({"consulta": "Recinto"}),
                                },
                            }
                        ],
                    },
                    {
                        "role": "assistant",
                        "content": json.dumps(
                            {
                                "respuesta": "Te recomiendo el Recinto del Pensamiento.",
                                "acciones": [
                                    {"tipo": "ver_publicacion", "id": publicacion_id},
                                    {"tipo": "ver_mapa", "id": publicacion_id},
                                    {"tipo": "accion_inventada"},
                                    {"tipo": "ver_publicacion", "id": 99999},
                                ],
                            },
                            ensure_ascii=False,
                        ),
                    },
                ]
            )
            asistente = Asistente([proveedor], max_rpm=1000)
            respuesta = await asistente.responder(sesion, "¿Qué es el Recinto?")

            assert "Recinto" in respuesta.respuesta
            assert [(accion.tipo, accion.id) for accion in respuesta.acciones] == [
                ("ver_publicacion", publicacion_id),
                ("ver_mapa", publicacion_id),
            ]
            assert "Recinto del Pensamiento" in (respuesta.acciones[0].etiqueta or "")
            assert "Manizales" in (respuesta.acciones[0].etiqueta or "")
            assert "Recinto del Pensamiento" in (respuesta.acciones[1].etiqueta or "")
            assert len(proveedor.llamadas) == 2
            assert proveedor.llamadas[0][1] is not None
            assert proveedor.llamadas[1][1] is None
            assert any(
                "Datos públicos del catálogo" in (mensaje.get("content") or "")
                for mensaje in proveedor.llamadas[1][0]
            )

    asyncio.run(caso())


def test_asistente_usa_respaldo_y_agrega_navegacion(
    fabrica: async_sessionmaker[AsyncSession],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            primero = ProveedorFalso([ErrorProveedor("sin cuota")])
            segundo = ProveedorFalso(
                [
                    {
                        "role": "assistant",
                        "content": json.dumps(
                            {
                                "respuesta": "No encontré datos para esa consulta.",
                                "acciones": [{"tipo": "accion_inventada"}],
                            },
                            ensure_ascii=False,
                        ),
                    }
                ]
            )
            asistente = Asistente([primero, segundo], max_rpm=1000)
            respuesta = await asistente.responder(sesion, "Consulta sin resultados")

            assert respuesta.respuesta == "No encontré datos para esa consulta."
            assert [accion.tipo for accion in respuesta.acciones] == ["destinos", "agenda"]
            assert len(primero.llamadas) == 1
            assert len(segundo.llamadas) == 1

    asyncio.run(caso())


def test_asistente_sin_resultados_entrega_contexto_para_decidir(
    fabrica: async_sessionmaker[AsyncSession],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            proveedor = ProveedorFalso(
                [
                    {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "llamada-1",
                                "type": "function",
                                "function": {
                                    "name": "buscar_publicaciones",
                                    "arguments": json.dumps({"consulta": "cómo va mi solicitud"}),
                                },
                            }
                        ],
                    },
                    {
                        "role": "assistant",
                        "content": json.dumps(
                            {
                                "respuesta": (
                                    "Puedes revisar tus solicitudes con el botón Mis Solicitudes."
                                ),
                                "acciones": [{"tipo": "mis_solicitudes"}],
                            },
                            ensure_ascii=False,
                        ),
                    },
                ]
            )
            asistente = Asistente([proveedor], max_rpm=1000)
            respuesta = await asistente.responder(sesion, "Cómo va mi solicitud")

            assert [accion.tipo for accion in respuesta.acciones] == ["mis_solicitudes"]
            contexto = proveedor.llamadas[1][0]
            assert any(
                '"sin_resultados": true' in (mensaje.get("content") or "") for mensaje in contexto
            )
            assert any("No respondas" in (mensaje.get("content") or "") for mensaje in contexto)

    asyncio.run(caso())


def test_asistente_sin_proveedores_no_responde(
    fabrica: async_sessionmaker[AsyncSession],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            with pytest.raises(ErrorAsistente):
                await Asistente([]).responder(sesion, "Hola")

    asyncio.run(caso())


def test_proveedor_openai_compatible_parsea_y_propaga_error() -> None:
    def responder(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/chat/completions")
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "respuesta de prueba",
                        }
                    }
                ]
            },
        )

    proveedor = ProveedorOpenAICompatible(
        "prueba",
        "modelo",
        "https://ejemplo.test/v1",
        "clave",
        transporte=httpx.MockTransport(responder),
    )
    mensaje = asyncio.run(proveedor.completar([{"role": "user", "content": "hola"}]))
    assert mensaje["content"] == "respuesta de prueba"

    def falla(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="sin cuota")

    proveedor_falla = ProveedorOpenAICompatible(
        "prueba",
        "modelo",
        "https://ejemplo.test/v1",
        "clave",
        transporte=httpx.MockTransport(falla),
    )
    with pytest.raises(ErrorProveedor):
        asyncio.run(proveedor_falla.completar([{"role": "user", "content": "hola"}]))
