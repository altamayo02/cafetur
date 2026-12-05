"""Validación de la identidad que entregan las mini aplicaciones de Telegram.

Se implementa el algoritmo oficial de Telegram Web Apps: la firma es un
HMAC-SHA256 sobre los datos ordenados, con una clave derivada del token del
robot. Así ninguna petición puede suplantar a un usuario.
"""

import hashlib
import hmac
import json
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qsl, urlencode

MAXIMO_EDAD_SEGUNDOS = 86_400
MARGEN_RELOJ_SEGUNDOS = 300


class ErrorSesion(Exception):
    """La identidad de Telegram falta, está vencida o no está firmada."""


def _firma(valores: dict[str, str], token: str) -> str:
    cadena = "\n".join(f"{clave}={valor}" for clave, valor in sorted(valores.items()))
    secreto = hmac.new(b"WebAppData", token.encode("utf-8"), hashlib.sha256).digest()
    return hmac.new(secreto, cadena.encode("utf-8"), hashlib.sha256).hexdigest()


def crear_datos_inicio(
    identificador_telegram: int,
    nombre: str,
    token: str,
    ahora: datetime | None = None,
    query_id: str = "desarrollo",
) -> str:
    """Firma datos de inicio equivalentes a los de una mini aplicación.

    Solo se usa en desarrollo para probar las mini aplicaciones desde el
    navegador. La firma sigue el mismo algoritmo que valida Telegram.
    """
    if not token:
        raise ErrorSesion("El servidor no tiene configurado el robot de Telegram.")
    momento = ahora or datetime.now(UTC)
    valores = {
        "auth_date": str(int(momento.timestamp())),
        "query_id": query_id,
        "user": json.dumps(
            {"id": identificador_telegram, "first_name": nombre},
            separators=(",", ":"),
        ),
    }
    valores["hash"] = _firma(valores, token)
    return urlencode(valores)


def validar_datos_inicio(
    datos: str | None,
    token: str,
    ahora: datetime | None = None,
) -> dict[str, Any]:
    """Valida los datos de inicio y devuelve el usuario de Telegram."""
    if not datos or not datos.strip():
        raise ErrorSesion("Falta la identidad de Telegram.")
    if not token:
        raise ErrorSesion("El servidor no tiene configurado el robot de Telegram.")

    valores = dict(parse_qsl(datos, keep_blank_values=True))
    recibida = valores.pop("hash", "")
    if not recibida:
        raise ErrorSesion("La identidad de Telegram no está firmada.")
    if not hmac.compare_digest(_firma(valores, token), recibida):
        raise ErrorSesion("La firma de Telegram no es válida.")

    try:
        fecha = int(valores.get("auth_date", "0"))
    except ValueError as error:
        raise ErrorSesion("La fecha de la sesión no es válida.") from error

    momento = ahora or datetime.now(UTC)
    desfase = momento.timestamp() - fecha
    if fecha <= 0 or desfase > MAXIMO_EDAD_SEGUNDOS or desfase < -MARGEN_RELOJ_SEGUNDOS:
        raise ErrorSesion("La sesión de Telegram expiró. Vuelve a abrir la aplicación.")

    try:
        usuario = json.loads(valores.get("user", ""))
    except ValueError as error:
        raise ErrorSesion("Los datos del usuario de Telegram no son válidos.") from error
    if not isinstance(usuario, dict) or not isinstance(usuario.get("id"), int):
        raise ErrorSesion("Los datos del usuario de Telegram no son válidos.")
    return usuario


def nombre_de_telegram(usuario: dict[str, Any]) -> str | None:
    """Arma el nombre visible a partir de los datos de Telegram."""
    partes = [usuario.get("first_name"), usuario.get("last_name")]
    nombre = " ".join(parte for parte in partes if isinstance(parte, str) and parte.strip())
    return nombre.strip() or None
