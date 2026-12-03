"""Configuración del registro de eventos en formato JSON."""

import json
import logging
import sys
from datetime import UTC, datetime


class FormateadorJson(logging.Formatter):
    """Emite cada evento como una línea JSON con claves en español."""

    def format(self, registro: logging.LogRecord) -> str:
        datos = {
            "fecha": datetime.fromtimestamp(registro.created, tz=UTC).isoformat(),
            "nivel": registro.levelname,
            "registro": registro.name,
            "mensaje": registro.getMessage(),
        }
        if registro.exc_info:
            datos["excepcion"] = self.formatException(registro.exc_info)
        return json.dumps(datos, ensure_ascii=False)


def configurar_registro(nivel: str = "INFO") -> None:
    """Configura el registro raíz con salida JSON hacia la consola."""
    manejador = logging.StreamHandler(sys.stdout)
    manejador.setFormatter(FormateadorJson())

    raiz = logging.getLogger()
    raiz.handlers.clear()
    raiz.addHandler(manejador)
    raiz.setLevel(nivel.upper())

    logging.getLogger("uvicorn.access").setLevel(nivel.upper())
