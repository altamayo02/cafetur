"""Pruebas de la normalización de texto."""

import pytest

from cafetur.modelos import Municipio
from cafetur.utilidades.texto import normalizar_texto


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("  Manizales ", "manizales"),
        ("Peñol", "penol"),
        ("Villa María", "villa maria"),
        ("San-José", "sanjose"),
        ("Salamina, Caldas", "salamina caldas"),
        ("   ", ""),
    ],
)
def test_normalizar_texto(entrada: str, esperado: str) -> None:
    assert normalizar_texto(entrada) == esperado


def test_municipio_tiene_indice_unico() -> None:
    nombres = {indice.name for indice in Municipio.__table__.indexes}
    assert "ix_municipio_nombre_normalizado" in nombres
