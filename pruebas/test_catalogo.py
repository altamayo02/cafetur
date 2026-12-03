"""Pruebas del catálogo público con datos sembrados."""

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from cafetur.modelos import (
    Atractivo,
    Categoria,
    Contacto,
    Establecimiento,
    Evento,
    Imagen,
    Municipio,
    Ruta,
)

HOY = date.today()


@pytest.fixture()
def catalogo(motor_sincrono: tuple[Engine, Path]) -> dict[str, int | str]:
    """Siembra municipios, categorías y publicaciones de los cuatro tipos."""
    motor, _ = motor_sincrono

    with Session(motor) as sesion:
        manizales = Municipio(
            nombre="Manizales",
            nombre_normalizado="manizales",
            descripcion="Capital de Caldas.",
        )
        villamaria = Municipio(
            nombre="Villamaría",
            nombre_normalizado="villamaria",
            descripcion="Tierra de termales.",
        )
        inactivo = Municipio(
            nombre="Municipio Inactivo",
            nombre_normalizado="municipio inactivo",
            activo=False,
        )
        sin_contenido = Municipio(
            nombre="Sin Contenido",
            nombre_normalizado="sin contenido",
        )
        naturaleza = Categoria(
            nombre="Naturaleza",
            nombre_normalizado="naturaleza",
            tipo="atractivo",
        )
        gastronomia = Categoria(
            nombre="Gastronomía",
            nombre_normalizado="gastronomia",
            tipo="establecimiento",
        )
        inactiva = Categoria(
            nombre="Categoría Inactiva",
            nombre_normalizado="categoria inactiva",
            activo=False,
        )
        sesion.add_all(
            [
                manizales,
                villamaria,
                inactivo,
                sin_contenido,
                naturaleza,
                gastronomia,
                inactiva,
            ]
        )
        sesion.flush()

        atractivo = Atractivo(
            nombre="Recinto del Pensamiento",
            nombre_normalizado="recinto del pensamiento",
            descripcion="Jardín botánico y reserva natural.",
            municipio_id=manizales.identificador,
            categoria_id=naturaleza.identificador,
            estado="publicado",
            direccion="Vía al Magdalena",
            latitud=Decimal("5.064000"),
            longitud=Decimal("-75.462000"),
            tipo_atractivo="natural",
        )
        atractivo.imagenes = [
            Imagen(
                ruta="https://ejemplo.test/recinto.jpg",
                texto_alternativo="Jardín del Recinto",
                orden=0,
                principal=True,
            ),
            Imagen(
                ruta="https://ejemplo.test/recinto-2.jpg",
                orden=1,
                principal=False,
            ),
        ]
        atractivo.contactos = [
            Contacto(tipo="telefono", valor="+57 606 000 0000"),
            Contacto(tipo="sitio_web", valor="https://ejemplo.test/recinto"),
        ]

        establecimiento = Establecimiento(
            nombre="Hotel Termales",
            nombre_normalizado="hotel termales",
            descripcion="Alojamiento con aguas termales.",
            municipio_id=villamaria.identificador,
            categoria_id=gastronomia.identificador,
            estado="publicado",
            tipo_establecimiento="hotel",
            horario="Todos los días, 8:00 a 20:00",
            servicios="Hospedaje, restaurante y piscina.",
        )

        ruta = Ruta(
            nombre="Ruta del Café",
            nombre_normalizado="ruta del cafe",
            descripcion="Recorrido por fincas cafeteras.",
            municipio_id=manizales.identificador,
            categoria_id=naturaleza.identificador,
            estado="publicado",
            duracion="4 horas",
            dificultad="baja",
            precio_referencia=Decimal("85000.00"),
        )

        evento_futuro = Evento(
            nombre="Feria de Manizales",
            nombre_normalizado="feria de manizales",
            descripcion="Fiesta tradicional de la ciudad.",
            municipio_id=manizales.identificador,
            categoria_id=gastronomia.identificador,
            estado="publicado",
            fecha_inicio=HOY + timedelta(days=10),
            fecha_fin=HOY + timedelta(days=15),
            lugar="Plaza de Toros",
        )

        evento_pasado = Evento(
            nombre="Evento Finalizado",
            nombre_normalizado="evento finalizado",
            descripcion="Ya ocurrió.",
            municipio_id=manizales.identificador,
            categoria_id=gastronomia.identificador,
            estado="publicado",
            fecha_inicio=HOY - timedelta(days=30),
            fecha_fin=HOY - timedelta(days=25),
        )

        borrador = Atractivo(
            nombre="Recinto en Borrador",
            nombre_normalizado="recinto en borrador",
            municipio_id=manizales.identificador,
            categoria_id=naturaleza.identificador,
            estado="borrador",
            tipo_atractivo="natural",
        )

        oculto = Atractivo(
            nombre="Atractivo Oculto",
            nombre_normalizado="atractivo oculto",
            municipio_id=inactivo.identificador,
            categoria_id=naturaleza.identificador,
            estado="publicado",
            tipo_atractivo="natural",
        )

        sesion.add_all(
            [
                atractivo,
                establecimiento,
                ruta,
                evento_futuro,
                evento_pasado,
                borrador,
                oculto,
            ]
        )
        sesion.commit()

        return {
            "manizales": manizales.identificador,
            "villamaria": villamaria.identificador,
            "atractivo": atractivo.identificador,
            "establecimiento": establecimiento.identificador,
            "ruta": ruta.identificador,
            "evento_futuro": evento_futuro.identificador,
            "evento_pasado": evento_pasado.identificador,
            "borrador": borrador.identificador,
            "oculto": oculto.identificador,
            "evento_futuro_inicio": evento_futuro.fecha_inicio.isoformat(),
        }


def test_listar_municipios(cliente, catalogo):
    respuesta = cliente.get("/api/v1/municipios")

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert [municipio["nombre"] for municipio in datos] == [
        "Manizales",
        "Villamaría",
    ]
    por_nombre = {municipio["nombre"]: municipio for municipio in datos}
    assert por_nombre["Manizales"]["total_publicaciones"] == 4
    assert por_nombre["Villamaría"]["total_publicaciones"] == 1
    assert "Municipio Inactivo" not in por_nombre
    assert "Sin Contenido" not in por_nombre


def test_detalle_municipio_agrupa_por_tipo(cliente, catalogo):
    respuesta = cliente.get(f"/api/v1/municipios/{catalogo['manizales']}")

    assert respuesta.status_code == 200
    datos = respuesta.json()
    grupos = datos["publicaciones"]
    assert len(grupos["atractivo"]) == 1
    assert len(grupos["establecimiento"]) == 0
    assert len(grupos["ruta"]) == 1
    assert len(grupos["evento"]) == 2
    assert grupos["atractivo"][0]["municipio_id"] == catalogo["manizales"]


def test_municipio_inexistente(cliente):
    respuesta = cliente.get("/api/v1/municipios/9999")

    assert respuesta.status_code == 404
    assert respuesta.json()["detail"] == "Municipio no encontrado."


def test_listar_publicaciones_solo_publicadas(cliente, catalogo):
    respuesta = cliente.get("/api/v1/publicaciones")

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert len(datos) == 5
    assert all(publicacion["nombre"] != "Recinto en Borrador" for publicacion in datos)


def test_publicacion_de_municipio_inactivo_no_aparece(cliente, catalogo):
    listado = cliente.get("/api/v1/publicaciones").json()

    assert all(publicacion["nombre"] != "Atractivo Oculto" for publicacion in listado)
    detalle = cliente.get(f"/api/v1/publicaciones/{catalogo['oculto']}")
    assert detalle.status_code == 404


def test_filtrar_publicaciones_por_tipo(cliente, catalogo):
    respuesta = cliente.get("/api/v1/publicaciones", params={"tipo": "ruta"})

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert [publicacion["nombre"] for publicacion in datos] == ["Ruta del Café"]


def test_filtrar_publicaciones_por_municipio(cliente, catalogo):
    respuesta = cliente.get(
        "/api/v1/publicaciones",
        params={"municipio_id": catalogo["villamaria"]},
    )

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert [publicacion["nombre"] for publicacion in datos] == ["Hotel Termales"]


def test_tipo_de_publicacion_invalido(cliente):
    respuesta = cliente.get("/api/v1/publicaciones", params={"tipo": "atraccion"})

    assert respuesta.status_code == 422


def test_detalle_atractivo(cliente, catalogo):
    respuesta = cliente.get(f"/api/v1/publicaciones/{catalogo['atractivo']}")

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["tipo"] == "atractivo"
    assert datos["municipio"] == "Manizales"
    assert datos["categoria"] == "Naturaleza"
    assert datos["detalle"] == {"tipo_atractivo": "natural"}
    assert len(datos["imagenes"]) == 2
    assert datos["imagenes"][0]["principal"] is True
    assert datos["imagen_principal"] == "https://ejemplo.test/recinto.jpg"
    assert [contacto["tipo"] for contacto in datos["contactos"]] == [
        "telefono",
        "sitio_web",
    ]
    assert datos["latitud"] == 5.064
    assert datos["longitud"] == -75.462


def test_detalle_establecimiento(cliente, catalogo):
    respuesta = cliente.get(f"/api/v1/publicaciones/{catalogo['establecimiento']}")

    assert respuesta.status_code == 200
    detalle = respuesta.json()["detalle"]
    assert detalle["tipo_establecimiento"] == "hotel"
    assert detalle["horario"] == "Todos los días, 8:00 a 20:00"


def test_detalle_ruta(cliente, catalogo):
    respuesta = cliente.get(f"/api/v1/publicaciones/{catalogo['ruta']}")

    assert respuesta.status_code == 200
    detalle = respuesta.json()["detalle"]
    assert detalle["duracion"] == "4 horas"
    assert detalle["precio_referencia"] == 85000.0


def test_detalle_evento(cliente, catalogo):
    respuesta = cliente.get(f"/api/v1/publicaciones/{catalogo['evento_futuro']}")

    assert respuesta.status_code == 200
    detalle = respuesta.json()["detalle"]
    assert detalle["fecha_inicio"] == catalogo["evento_futuro_inicio"]
    assert detalle["lugar"] == "Plaza de Toros"


def test_detalle_de_borrador_no_existe(cliente, catalogo):
    respuesta = cliente.get(f"/api/v1/publicaciones/{catalogo['borrador']}")

    assert respuesta.status_code == 404
    assert respuesta.json()["detail"] == "Publicación no encontrada."


def test_detalle_inexistente(cliente):
    respuesta = cliente.get("/api/v1/publicaciones/9999")

    assert respuesta.status_code == 404


def test_eventos_solo_vigentes_o_futuros(cliente, catalogo):
    respuesta = cliente.get("/api/v1/eventos")

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert [evento["nombre"] for evento in datos] == ["Feria de Manizales"]
    assert datos[0]["fecha_inicio"] == catalogo["evento_futuro_inicio"]


def test_listar_categorias_activas(cliente, catalogo):
    respuesta = cliente.get("/api/v1/categorias")

    assert respuesta.status_code == 200
    nombres = [categoria["nombre"] for categoria in respuesta.json()]
    assert nombres == ["Gastronomía", "Naturaleza"]


def test_paginacion(cliente, catalogo):
    primera = cliente.get("/api/v1/publicaciones", params={"limite": 2, "desplazamiento": 0}).json()
    segunda = cliente.get("/api/v1/publicaciones", params={"limite": 2, "desplazamiento": 2}).json()

    assert len(primera) == 2
    assert len(segunda) == 2
    assert {publicacion["identificador"] for publicacion in primera}.isdisjoint(
        publicacion["identificador"] for publicacion in segunda
    )


@pytest.mark.parametrize("limite", [0, 101])
def test_limite_fuera_de_rango(cliente, limite):
    respuesta = cliente.get("/api/v1/publicaciones", params={"limite": limite})

    assert respuesta.status_code == 422
