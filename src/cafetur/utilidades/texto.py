"""Utilidades de texto."""

import re
import unicodedata


def normalizar_texto(valor: str) -> str:
    """Normaliza un texto para comparar duplicados.

    Recorta espacios, pasa a minúsculas, quita tildes y signos, y colapsa
    los espacios repetidos.
    """
    texto = unicodedata.normalize("NFKD", valor)
    texto = "".join(caracter for caracter in texto if not unicodedata.combining(caracter))
    texto = texto.lower()
    texto = re.sub(r"[^a-z0-9\s]", "", texto)
    texto = re.sub(r"\s+", " ", texto)
    return texto.strip()
