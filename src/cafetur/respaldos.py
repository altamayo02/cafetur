"""Respaldos locales de la base de datos y los medios."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.engine import URL, make_url

from .configuracion import Configuracion, obtener_configuracion


class ErrorRespaldo(Exception):
    """No se pudo crear el respaldo."""


def _timestamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%d-%H%M%S")


def comando_pg_dump(url: URL, destino: Path) -> tuple[list[str], dict[str, str]]:
    """Construye el comando de ``pg_dump`` y su entorno."""
    comando = [
        "pg_dump",
        "--no-owner",
        "--no-acl",
        "--format=custom",
        "--file",
        str(destino),
    ]
    if url.host:
        comando += ["--host", url.host]
    if url.port:
        comando += ["--port", str(url.port)]
    if url.username:
        comando += ["--username", url.username]
    comando += ["--dbname", url.database or "cafetur"]
    entorno = os.environ.copy()
    if url.password:
        entorno["PGPASSWORD"] = url.password
    return comando, entorno


def crear_respaldo(
    config: Configuracion | None = None,
    destino: str | Path | None = None,
) -> Path:
    """Crea una carpeta con la base de datos, los medios y un manifiesto."""
    config = config or obtener_configuracion()
    url = make_url(config.base_datos)
    carpeta_base = Path(destino or config.directorio_respaldos)

    if url.drivername.startswith("sqlite"):
        if not url.database or url.database == ":memory:":
            raise ErrorRespaldo("La base SQLite en memoria no se puede respaldar.")
        origen = Path(url.database)
        if not origen.exists():
            raise ErrorRespaldo(f"No existe la base de datos: {origen}")
        archivo = "cafetur.db"
        accion = "copiar"
    elif url.drivername.startswith("postgresql"):
        if shutil.which("pg_dump") is None:
            raise ErrorRespaldo(
                "Falta pg_dump; instala postgresql-client para respaldar PostgreSQL."
            )
        archivo = "cafetur.dump"
        accion = "pg_dump"
    else:
        raise ErrorRespaldo(f"Motor de base de datos no soportado: {url.drivername}")

    carpeta = carpeta_base / f"respaldo-{_timestamp()}"
    carpeta.mkdir(parents=True, exist_ok=False)
    try:
        if accion == "copiar":
            shutil.copy2(origen, carpeta / archivo)
        else:
            comando, entorno = comando_pg_dump(url, carpeta / archivo)
            try:
                subprocess.run(
                    comando,
                    check=True,
                    env=entorno,
                    capture_output=True,
                    text=True,
                )
            except subprocess.CalledProcessError as error:
                detalle = (error.stderr or "").strip()
                raise ErrorRespaldo(f"pg_dump falló: {detalle}") from error

        medios_origen = Path(config.directorio_medios)
        medios = medios_origen.exists()
        if medios:
            shutil.copytree(medios_origen, carpeta / "medios")

        manifiesto = {
            "creado_en": datetime.now(UTC).isoformat(),
            "base_datos": url.render_as_string(hide_password=True),
            "archivo": archivo,
            "medios": "medios" if medios else None,
        }
        (carpeta / "respaldo.json").write_text(
            json.dumps(manifiesto, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        shutil.rmtree(carpeta, ignore_errors=True)
        raise
    return carpeta


def ejecutar() -> None:
    """Punto de entrada del comando ``cafetur-respaldo``."""
    try:
        carpeta = crear_respaldo()
    except (ErrorRespaldo, OSError) as error:
        raise SystemExit(f"No se pudo crear el respaldo: {error}") from error
    print(f"Respaldo creado en {carpeta}")


if __name__ == "__main__":
    ejecutar()
