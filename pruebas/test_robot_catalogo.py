"""Pruebas de los textos y botones del catálogo en el robot."""

from datetime import date

from cafetur.esquemas.catalogo import (
    ContactoResumen,
    EventoResumen,
    MunicipioDetalle,
    PublicacionDetalle,
)
from cafetur.robot.catalogo import (
    _identificador,
    _vista_agenda,
    _vista_municipio,
    _vista_publicacion,
)


def _publicacion(**cambios) -> PublicacionDetalle:
    datos = {
        "identificador": 7,
        "tipo": "ruta",
        "nombre": "Ruta del Café",
        "descripcion": "Recorrido por fincas cafeteras.",
        "municipio_id": 3,
        "municipio": "Manizales",
        "prestador_id": 5,
        "categoria": "Rutas y experiencias",
        "imagen_principal": None,
        "direccion": "Vía al Magdalena",
        "latitud": 5.0567,
        "longitud": -75.4667,
        "imagenes": [],
        "contactos": [ContactoResumen(tipo="telefono", valor="+57 606 000 0000")],
        "detalle": {
            "duracion": "4 horas",
            "dificultad": "baja",
            "precio_referencia": 85000.0,
        },
    }
    datos.update(cambios)
    return PublicacionDetalle(**datos)


def test_vista_publicacion_incluye_detalle_mapa_y_contacto():
    texto, teclado = _vista_publicacion(_publicacion())

    assert "Ruta del Café" in texto
    assert "Duración: 4 horas" in texto
    assert "Precio de referencia: $ 85.000" in texto
    assert "openstreetmap.org/?mlat=5.056700" in texto
    assert "Teléfono: +57 606 000 0000" in texto
    acciones = {boton.callback_data for fila in teclado.inline_keyboard for boton in fila}
    assert "sol:info:7" in acciones
    assert "sol:reserva:7" in acciones
    assert "municipio:3" in acciones


def test_vista_publicacion_ofrece_galeria_y_mapa():
    _, teclado = _vista_publicacion(
        _publicacion(imagen_principal="https://cafetur.test/foto.jpg"),
        "https://cafetur.test",
    )

    botones = [boton for fila in teclado.inline_keyboard for boton in fila]
    galeria = next(boton for boton in botones if boton.text == "🖼️ Galería")
    mapa = next(boton for boton in botones if boton.text == "🗺️ Ver mapa")
    assert galeria.web_app is not None
    assert galeria.web_app.url == "https://cafetur.test/mini/galeria.html?id=7"
    assert mapa.web_app is not None
    assert mapa.web_app.url == "https://cafetur.test/mini/mapa.html?id=7"


def test_vista_publicacion_oculta_miniapps_con_localhost():
    _, teclado = _vista_publicacion(
        _publicacion(imagen_principal="https://cafetur.test/foto.jpg"),
        "http://localhost:8000",
    )

    botones = [boton for fila in teclado.inline_keyboard for boton in fila]
    assert not any(boton.text in ("🖼️ Galería", "🗺️ Ver mapa") for boton in botones)


def test_vista_publicacion_con_url_lan_usa_botones_de_enlace():
    _, teclado = _vista_publicacion(
        _publicacion(imagen_principal="https://cafetur.test/foto.jpg"),
        "http://192.168.1.90:8000",
    )

    botones = [boton for fila in teclado.inline_keyboard for boton in fila]
    galeria = next(boton for boton in botones if "Galería" in boton.text)
    assert galeria.web_app is None
    assert "externo" in galeria.text
    assert galeria.url == "http://192.168.1.90:8000/mini/galeria.html?id=7"


def test_vista_publicacion_sin_prestador_no_ofrece_solicitudes():
    _, teclado = _vista_publicacion(_publicacion(prestador_id=None))

    acciones = {boton.callback_data for fila in teclado.inline_keyboard for boton in fila}
    assert "sol:info:7" not in acciones
    assert "sol:reserva:7" not in acciones
    assert "municipio:3" in acciones


def test_vista_publicacion_escapa_html():
    texto, _ = _vista_publicacion(
        _publicacion(nombre="Ruta <del Café>", descripcion="Cata & recorrido")
    )

    assert "Ruta &lt;del Café&gt;" in texto
    assert "Cata &amp; recorrido" in texto


def test_vista_evento_incluye_fechas_y_agenda():
    texto, teclado = _vista_publicacion(
        _publicacion(
            tipo="evento",
            nombre="Feria de Manizales",
            detalle={
                "fecha_inicio": "2026-12-20",
                "fecha_fin": "2026-12-25",
                "lugar": "Plaza de Toros",
            },
        )
    )

    assert "📅 20/12/2026 al 25/12/2026" in texto
    assert "Lugar: Plaza de Toros" in texto
    assert any(
        boton.callback_data == "agenda" for fila in teclado.inline_keyboard for boton in fila
    )


def test_vista_municipio_sin_publicaciones():
    detalle = MunicipioDetalle(
        identificador=9,
        nombre="Sin Contenido",
        publicaciones={},
    )
    texto, teclado = _vista_municipio(detalle)

    assert "todavía no tiene publicaciones publicadas" in texto
    assert teclado.inline_keyboard[-1][0].callback_data == "menu"


def _evento(identificador: int, nombre: str = "Feria de Manizales", **cambios) -> EventoResumen:
    datos = {
        "identificador": identificador,
        "tipo": "evento",
        "nombre": nombre,
        "municipio_id": 1,
        "municipio": "Manizales",
        "fecha_inicio": date(2026, 12, 20),
        "fecha_fin": date(2026, 12, 25),
        "lugar": "Plaza de Toros",
    }
    datos.update(cambios)
    return EventoResumen(**datos)


def test_vista_agenda_usa_solo_el_nombre_en_los_botones():
    texto, teclado = _vista_agenda([_evento(11)])

    assert "📅 20/12/2026 al 25/12/2026 · Manizales" in texto
    assert "📍 Plaza de Toros" in texto
    boton = teclado.inline_keyboard[0][0]
    assert boton.text == "Feria de Manizales"
    assert boton.callback_data == "publicacion:11"
    assert teclado.inline_keyboard[-1][0].callback_data == "menu"


def test_vista_agenda_avisa_cuando_hay_mas_eventos():
    eventos = [_evento(identificador) for identificador in range(1, 22)]
    texto, teclado = _vista_agenda(eventos)

    assert len(teclado.inline_keyboard) == 21
    assert "Hay más eventos próximos publicados" in texto


def test_vista_agenda_recorta_nombres_largos_en_los_botones():
    nombre = "Festival " + "de la montaña " * 8
    _, teclado = _vista_agenda([_evento(3, nombre=nombre)])

    boton = teclado.inline_keyboard[0][0]
    assert len(boton.text) == 64
    assert boton.text.endswith("…")
    assert "  " not in boton.text


def test_identificador_de_boton():
    assert _identificador("municipio:12", "municipio") == 12
    assert _identificador("municipio:no", "municipio") is None
    assert _identificador("publicacion:3", "municipio") is None
    assert _identificador(None, "municipio") is None
