"""Pruebas del servicio y la API de publicaciones propias."""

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

from cafetur.esquemas.publicaciones import ContactoEntrada, PublicacionEntrada
from cafetur.modelos import Categoria, Municipio, Prestador, Usuario
from cafetur.permisos import PermisoDenegado
from cafetur.servicios import catalogo, identidad, publicaciones

TOKEN = "123456:ABCDEF"
ADMINISTRADOR = 999
PRESTADOR = 101
OTRO_PRESTADOR = 102
VISITANTE = 103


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


@pytest.fixture()
def datos(motor_sincrono: tuple[Engine, Path]) -> dict[str, int]:
    """Siembra municipios, categorías y cuentas de prestador y administrador."""
    motor, _ = motor_sincrono
    with Session(motor) as sesion:
        manizales = Municipio(nombre="Manizales", nombre_normalizado="manizales")
        villamaria = Municipio(nombre="Villamaría", nombre_normalizado="villamaria")
        naturaleza = Categoria(
            nombre="Naturaleza",
            nombre_normalizado="naturaleza",
            tipo="atractivo",
        )
        alojamiento = Categoria(
            nombre="Alojamiento",
            nombre_normalizado="alojamiento",
            tipo="establecimiento",
        )
        experiencias = Categoria(
            nombre="Rutas y experiencias",
            nombre_normalizado="rutas y experiencias",
            tipo="ruta",
        )
        eventos = Categoria(
            nombre="Eventos",
            nombre_normalizado="eventos",
            tipo="evento",
        )
        sesion.add_all(
            [
                manizales,
                villamaria,
                naturaleza,
                alojamiento,
                experiencias,
                eventos,
            ]
        )
        sesion.flush()

        administrador = Usuario(
            identificador_telegram=ADMINISTRADOR,
            nombre="Administrador",
            rol="administrador",
            estado="activo",
        )
        usuario_prestador = Usuario(
            identificador_telegram=PRESTADOR,
            nombre="Prestador",
            rol="prestador",
            estado="activo",
        )
        usuario_otro = Usuario(
            identificador_telegram=OTRO_PRESTADOR,
            nombre="Otro prestador",
            rol="prestador",
            estado="activo",
        )
        visitante = Usuario(
            identificador_telegram=VISITANTE,
            nombre="Visitante",
            rol="visitante",
            estado="activo",
        )
        sesion.add_all([administrador, usuario_prestador, usuario_otro, visitante])
        sesion.flush()

        sesion.add_all(
            [
                Prestador(
                    usuario_id=usuario_prestador.identificador,
                    municipio_id=manizales.identificador,
                    nombre_negocio="Negocio Uno",
                    nombre_negocio_normalizado="negocio uno",
                    estado="aprobado",
                ),
                Prestador(
                    usuario_id=usuario_otro.identificador,
                    municipio_id=manizales.identificador,
                    nombre_negocio="Negocio Dos",
                    nombre_negocio_normalizado="negocio dos",
                    estado="aprobado",
                ),
            ]
        )
        sesion.commit()
        return {
            "manizales": manizales.identificador,
            "villamaria": villamaria.identificador,
            "naturaleza": naturaleza.identificador,
            "alojamiento": alojamiento.identificador,
            "experiencias": experiencias.identificador,
            "eventos": eventos.identificador,
        }


@pytest.fixture()
def fabrica(motor_sincrono: tuple[Engine, Path]) -> Iterator[async_sessionmaker[AsyncSession]]:
    _, ruta = motor_sincrono
    motor = create_async_engine(f"sqlite+aiosqlite:///{ruta.as_posix()}")
    yield async_sessionmaker(motor, expire_on_commit=False)
    asyncio.run(motor.dispose())


def _entrada(**cambios) -> PublicacionEntrada:
    datos = {
        "tipo": "atractivo",
        "nombre": "Mirador del Café",
        "descripcion": "Un mirador con vista a los cafetales y a la ciudad.",
        "municipio_id": 1,
        "categoria_id": 1,
        "contactos": [ContactoEntrada(tipo="telefono", valor="+57 300 123 4567")],
    }
    datos.update(cambios)
    return PublicacionEntrada(**datos)


async def _actores(sesion: AsyncSession) -> tuple[Usuario, Usuario, Usuario, Usuario]:
    administrador = await identidad.resolver_usuario(
        sesion, ADMINISTRADOR, "Administrador", ADMINISTRADOR
    )
    prestador = await identidad.resolver_usuario(sesion, PRESTADOR, "Prestador")
    otro = await identidad.resolver_usuario(sesion, OTRO_PRESTADOR, "Otro")
    visitante = await identidad.resolver_usuario(sesion, VISITANTE, "Visitante")
    await sesion.commit()
    return administrador, prestador, otro, visitante


def test_crear_publicacion_en_borrador_con_historial(
    fabrica: async_sessionmaker[AsyncSession],
    datos: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            _, prestador, _, _ = await _actores(sesion)
            publicacion = await publicaciones.crear_publicacion(
                sesion,
                prestador,
                _entrada(
                    nombre="  Mirador   del Café ",
                    municipio_id=datos["manizales"],
                    categoria_id=datos["naturaleza"],
                ),
            )
            await sesion.commit()

            assert publicacion.estado == "borrador"
            assert publicacion.nombre == "Mirador del Café"
            assert publicacion.nombre_normalizado == "mirador del cafe"
            assert publicacion.prestador_id == prestador.prestador.identificador
            assert len(publicacion.historial) == 1
            assert publicacion.historial[0].estado_anterior is None
            assert publicacion.historial[0].estado_nuevo == "borrador"
            assert publicacion.historial[0].responsable_id == prestador.identificador

            ficha = publicaciones.detalle_publicacion(publicacion)
            assert ficha.contactos[0].valor == "+57 300 123 4567"
            assert ficha.municipio == "Manizales"

    asyncio.run(caso())


def test_validaciones_obligatorias_y_duplicados(
    fabrica: async_sessionmaker[AsyncSession],
    datos: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            _, prestador, _, _ = await _actores(sesion)

            with pytest.raises(publicaciones.ErrorValidacionPublicacion):
                await publicaciones.crear_publicacion(
                    sesion,
                    prestador,
                    _entrada(
                        descripcion="          ",
                        municipio_id=datos["manizales"],
                        categoria_id=datos["naturaleza"],
                    ),
                )

            with pytest.raises(publicaciones.ErrorValidacionPublicacion):
                await publicaciones.crear_publicacion(
                    sesion,
                    prestador,
                    _entrada(
                        municipio_id=datos["manizales"],
                        categoria_id=datos["alojamiento"],
                    ),
                )

            with pytest.raises(publicaciones.ErrorValidacionPublicacion):
                await publicaciones.crear_publicacion(
                    sesion,
                    prestador,
                    _entrada(
                        municipio_id=999_999,
                        categoria_id=datos["naturaleza"],
                    ),
                )

            await publicaciones.crear_publicacion(
                sesion,
                prestador,
                _entrada(
                    municipio_id=datos["manizales"],
                    categoria_id=datos["naturaleza"],
                ),
            )
            await sesion.commit()

            with pytest.raises(publicaciones.ErrorConflictoPublicacion):
                await publicaciones.crear_publicacion(
                    sesion,
                    prestador,
                    _entrada(
                        nombre="  mirador del cafe ",
                        municipio_id=datos["manizales"],
                        categoria_id=datos["naturaleza"],
                    ),
                )

    asyncio.run(caso())


def test_permisos_y_propiedad_de_publicaciones(
    fabrica: async_sessionmaker[AsyncSession],
    datos: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            administrador, prestador, otro, visitante = await _actores(sesion)

            with pytest.raises(PermisoDenegado):
                await publicaciones.crear_publicacion(
                    sesion,
                    visitante,
                    _entrada(
                        municipio_id=datos["manizales"],
                        categoria_id=datos["naturaleza"],
                    ),
                )

            creada = await publicaciones.crear_publicacion(
                sesion,
                prestador,
                _entrada(
                    municipio_id=datos["manizales"],
                    categoria_id=datos["naturaleza"],
                ),
            )
            await sesion.commit()

            with pytest.raises(publicaciones.ErrorConflictoPublicacion):
                await publicaciones.obtener_propia(sesion, otro, creada.identificador)

            with pytest.raises(publicaciones.ErrorConflictoPublicacion):
                await publicaciones.editar_publicacion(
                    sesion,
                    otro,
                    creada.identificador,
                    _entrada(
                        municipio_id=datos["manizales"],
                        categoria_id=datos["naturaleza"],
                    ),
                )

            propias = await publicaciones.listar_propias(sesion, otro)
            assert propias == []

            todas = await publicaciones.listar_propias(sesion, administrador)
            assert [publicacion.identificador for publicacion in todas] == [creada.identificador]

    asyncio.run(caso())


def test_maquina_de_estados_y_catalogo(
    fabrica: async_sessionmaker[AsyncSession],
    datos: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            administrador, prestador, _, _ = await _actores(sesion)
            publicacion = await publicaciones.crear_publicacion(
                sesion,
                prestador,
                _entrada(
                    municipio_id=datos["manizales"],
                    categoria_id=datos["naturaleza"],
                ),
            )
            await sesion.commit()
            identificador = publicacion.identificador

            with pytest.raises(publicaciones.ErrorConflictoPublicacion):
                await publicaciones.aprobar_publicacion(sesion, administrador, identificador)

            pendiente = await publicaciones.enviar_a_validacion(sesion, prestador, identificador)
            assert pendiente.estado == "pendiente"

            with pytest.raises(publicaciones.ErrorConflictoPublicacion):
                await publicaciones.enviar_a_validacion(sesion, prestador, identificador)

            publicado = await publicaciones.aprobar_publicacion(
                sesion, administrador, identificador
            )
            await sesion.commit()
            assert publicado.estado == "publicado"
            assert await catalogo.obtener_publicacion(sesion, identificador) is not None

            editado = await publicaciones.editar_publicacion(
                sesion,
                prestador,
                identificador,
                _entrada(
                    nombre="Mirador del Café Renovado",
                    municipio_id=datos["manizales"],
                    categoria_id=datos["naturaleza"],
                ),
            )
            await sesion.commit()
            assert editado.estado == "pendiente"
            assert await catalogo.obtener_publicacion(sesion, identificador) is None

            rechazado = await publicaciones.rechazar_publicacion(
                sesion,
                administrador,
                identificador,
                "Falta una fotografía clara del mirador",
            )
            await sesion.commit()
            assert rechazado.estado == "rechazado"
            assert rechazado.motivo_rechazo == "Falta una fotografía clara del mirador"

            reenviado = await publicaciones.editar_publicacion(
                sesion,
                prestador,
                identificador,
                _entrada(
                    nombre="Mirador del Café Renovado",
                    descripcion="Mirador renovado con vista a los cafetales y a la ciudad.",
                    municipio_id=datos["manizales"],
                    categoria_id=datos["naturaleza"],
                ),
            )
            await sesion.commit()
            assert reenviado.estado == "pendiente"

            await publicaciones.aprobar_publicacion(sesion, administrador, identificador)
            await sesion.commit()

            with pytest.raises(PermisoDenegado):
                await publicaciones.archivar_publicacion(sesion, prestador, identificador)

            archivado = await publicaciones.archivar_publicacion(
                sesion, administrador, identificador
            )
            await sesion.commit()
            assert archivado.estado == "archivado"
            assert await catalogo.obtener_publicacion(sesion, identificador) is None

            with pytest.raises(publicaciones.ErrorConflictoPublicacion):
                await publicaciones.editar_publicacion(
                    sesion,
                    prestador,
                    identificador,
                    _entrada(
                        municipio_id=datos["manizales"],
                        categoria_id=datos["naturaleza"],
                    ),
                )

            estados = [entrada.estado_nuevo for entrada in archivado.historial]
            assert estados == [
                "borrador",
                "pendiente",
                "publicado",
                "pendiente",
                "rechazado",
                "pendiente",
                "publicado",
                "archivado",
            ]

    asyncio.run(caso())


def test_gestion_de_imagenes(
    fabrica: async_sessionmaker[AsyncSession],
    datos: dict[str, int],
) -> None:
    async def caso() -> None:
        async with fabrica() as sesion:
            _, prestador, _, _ = await _actores(sesion)
            publicacion = await publicaciones.crear_publicacion(
                sesion,
                prestador,
                _entrada(
                    municipio_id=datos["manizales"],
                    categoria_id=datos["naturaleza"],
                ),
            )
            await sesion.commit()
            identificador = publicacion.identificador

            with pytest.raises(publicaciones.ErrorValidacionPublicacion):
                await publicaciones.agregar_imagen(
                    sesion, prestador, identificador, "archivo-local.jpg"
                )

            primera = await publicaciones.agregar_imagen(
                sesion,
                prestador,
                identificador,
                "https://ejemplo.test/uno.jpg",
                "Fachada",
            )
            assert primera.imagenes[0].principal is True

            segunda = await publicaciones.agregar_imagen(
                sesion,
                prestador,
                identificador,
                "/medios/dos.jpg",
                "Salón",
                principal=True,
            )
            await sesion.commit()
            assert [imagen.principal for imagen in segunda.imagenes] == [False, True]

            retirada = await publicaciones.retirar_imagen(
                sesion,
                prestador,
                identificador,
                segunda.imagenes[1].identificador,
            )
            await sesion.commit()
            assert len(retirada.imagenes) == 1
            assert retirada.imagenes[0].principal is True

            with pytest.raises(publicaciones.ErrorValidacionPublicacion):
                await publicaciones.retirar_imagen(sesion, prestador, identificador, 999_999)

    asyncio.run(caso())


@pytest.fixture()
def cliente_publicaciones(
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


def test_api_crear_enviar_moderar_y_archivar(
    cliente_publicaciones: TestClient,
    datos: dict[str, int],
) -> None:
    cabeceras = {"X-Telegram-Init-Data": _datos_inicio(PRESTADOR, "Prestador")}
    cuerpo = {
        "tipo": "atractivo",
        "nombre": "Mirador de la API",
        "descripcion": "Una ficha creada desde la interfaz de programación.",
        "municipio_id": datos["manizales"],
        "categoria_id": datos["naturaleza"],
        "contactos": [{"tipo": "correo", "valor": "hola@cafetur.test"}],
    }

    creada = cliente_publicaciones.post("/api/v1/publicaciones", json=cuerpo, headers=cabeceras)
    assert creada.status_code == 201, creada.text
    identificador = creada.json()["identificador"]
    assert creada.json()["estado"] == "borrador"

    visitante = cliente_publicaciones.post(
        "/api/v1/publicaciones",
        json=cuerpo,
        headers={"X-Telegram-Init-Data": _datos_inicio(VISITANTE, "Visitante")},
    )
    assert visitante.status_code == 403

    sin_firma = cliente_publicaciones.post("/api/v1/publicaciones", json=cuerpo)
    assert sin_firma.status_code == 401

    enviada = cliente_publicaciones.post(
        f"/api/v1/publicaciones/propias/{identificador}/enviar",
        headers=cabeceras,
    )
    assert enviada.status_code == 200
    assert enviada.json()["estado"] == "pendiente"

    pendientes = cliente_publicaciones.get(
        "/api/v1/publicaciones/pendientes",
        headers={"X-Telegram-Init-Data": _datos_inicio(ADMINISTRADOR, "Admin")},
    )
    assert pendientes.status_code == 200, pendientes.text
    assert [item["identificador"] for item in pendientes.json()] == [identificador]

    del_prestador = cliente_publicaciones.get(
        "/api/v1/publicaciones/pendientes",
        headers=cabeceras,
    )
    assert del_prestador.status_code == 403

    aprobada = cliente_publicaciones.post(
        f"/api/v1/publicaciones/{identificador}/aprobar",
        headers={"X-Telegram-Init-Data": _datos_inicio(ADMINISTRADOR, "Admin")},
    )
    assert aprobada.status_code == 200
    assert aprobada.json()["estado"] == "publicado"

    editada = cliente_publicaciones.put(
        f"/api/v1/publicaciones/propias/{identificador}",
        json={**cuerpo, "nombre": "Mirador de la API Renovado"},
        headers=cabeceras,
    )
    assert editada.status_code == 200
    assert editada.json()["estado"] == "pendiente"

    archivada = cliente_publicaciones.post(
        f"/api/v1/publicaciones/{identificador}/archivar",
        headers={"X-Telegram-Init-Data": _datos_inicio(ADMINISTRADOR, "Admin")},
    )
    assert archivada.status_code == 409

    aprobada_otra_vez = cliente_publicaciones.post(
        f"/api/v1/publicaciones/{identificador}/aprobar",
        headers={"X-Telegram-Init-Data": _datos_inicio(ADMINISTRADOR, "Admin")},
    )
    assert aprobada_otra_vez.status_code == 200

    archivada = cliente_publicaciones.post(
        f"/api/v1/publicaciones/{identificador}/archivar",
        headers={"X-Telegram-Init-Data": _datos_inicio(ADMINISTRADOR, "Admin")},
    )
    assert archivada.status_code == 200
    assert archivada.json()["estado"] == "archivado"


def test_api_imagenes_y_rechazo_con_motivo(
    cliente_publicaciones: TestClient,
    datos: dict[str, int],
) -> None:
    cabeceras = {"X-Telegram-Init-Data": _datos_inicio(PRESTADOR, "Prestador")}
    cuerpo = {
        "tipo": "ruta",
        "nombre": "Ruta de la API",
        "descripcion": "Un recorrido de prueba por los cafetales del Eje Cafetero.",
        "municipio_id": datos["manizales"],
        "categoria_id": datos["experiencias"],
        "contactos": [{"tipo": "telefono", "valor": "+57 300 000 0000"}],
    }
    creada = cliente_publicaciones.post("/api/v1/publicaciones", json=cuerpo, headers=cabeceras)
    identificador = creada.json()["identificador"]

    imagen = cliente_publicaciones.post(
        f"/api/v1/publicaciones/propias/{identificador}/imagenes",
        json={"ruta": "https://ejemplo.test/ruta.jpg", "texto_alternativo": "Ruta"},
        headers=cabeceras,
    )
    assert imagen.status_code == 200
    assert imagen.json()["imagenes"][0]["principal"] is True

    imagen_id = imagen.json()["imagenes"][0]["identificador"]
    retirada = cliente_publicaciones.delete(
        f"/api/v1/publicaciones/propias/{identificador}/imagenes/{imagen_id}",
        headers=cabeceras,
    )
    assert retirada.status_code == 200
    assert retirada.json()["imagenes"] == []

    cliente_publicaciones.post(
        f"/api/v1/publicaciones/propias/{identificador}/enviar",
        headers=cabeceras,
    )
    rechazada = cliente_publicaciones.post(
        f"/api/v1/publicaciones/{identificador}/rechazar",
        json={"motivo": "Falta la duración del recorrido"},
        headers={"X-Telegram-Init-Data": _datos_inicio(ADMINISTRADOR, "Admin")},
    )
    assert rechazada.status_code == 200
    assert rechazada.json()["estado"] == "rechazado"
    assert rechazada.json()["motivo_rechazo"] == "Falta la duración del recorrido"

    detalle = cliente_publicaciones.get(
        f"/api/v1/publicaciones/propias/{identificador}", headers=cabeceras
    )
    assert detalle.status_code == 200
    assert detalle.json()["estado"] == "rechazado"
    assert detalle.json()["historial"][-1]["estado_nuevo"] == "rechazado"


def test_api_duplicado_y_aislamiento_entre_prestadores(
    cliente_publicaciones: TestClient,
    datos: dict[str, int],
) -> None:
    cabeceras = {"X-Telegram-Init-Data": _datos_inicio(PRESTADOR, "Prestador")}
    cuerpo = {
        "tipo": "establecimiento",
        "nombre": "Café de la API",
        "descripcion": "Una cafetería de especialidad para las pruebas.",
        "municipio_id": datos["manizales"],
        "categoria_id": datos["alojamiento"],
        "contactos": [{"tipo": "correo", "valor": "cafe@cafetur.test"}],
    }
    # La categoría de alojamiento no corresponde a un atractivo: se prueba el error.
    incorrecta = cliente_publicaciones.post(
        "/api/v1/publicaciones",
        json={**cuerpo, "tipo": "atractivo"},
        headers=cabeceras,
    )
    assert incorrecta.status_code == 422

    creada = cliente_publicaciones.post("/api/v1/publicaciones", json=cuerpo, headers=cabeceras)
    assert creada.status_code == 201
    identificador = creada.json()["identificador"]

    duplicada = cliente_publicaciones.post(
        "/api/v1/publicaciones",
        json={**cuerpo, "nombre": "  cafe de la api "},
        headers=cabeceras,
    )
    assert duplicada.status_code == 409

    otro = cliente_publicaciones.get(
        f"/api/v1/publicaciones/propias/{identificador}",
        headers={"X-Telegram-Init-Data": _datos_inicio(OTRO_PRESTADOR, "Otro")},
    )
    assert otro.status_code == 409
