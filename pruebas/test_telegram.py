"""Pruebas del webhook del robot."""


def test_webhook_sin_robot(cliente):
    respuesta = cliente.post("/telegram/webhook", json={})

    assert respuesta.status_code == 503
    assert "detalle" in respuesta.json()
