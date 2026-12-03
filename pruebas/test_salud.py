"""Pruebas de las rutas de estado."""


def test_inicio(cliente):
    respuesta = cliente.get("/")

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["nombre"] == "Cafetur"
    assert datos["estado"] == "ok"


def test_salud(cliente):
    respuesta = cliente.get("/salud")

    assert respuesta.status_code == 200
    assert respuesta.json() == {"estado": "ok", "base_datos": "ok"}
