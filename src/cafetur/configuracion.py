"""Configuración de Cafetur, leída de variables de entorno."""

from functools import lru_cache
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict


class Configuracion(BaseSettings):
    """Valores de configuración con prefijo CAFETUR_ y archivo .env opcional."""

    model_config = SettingsConfigDict(
        env_prefix="CAFETUR_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    nombre_aplicacion: str = "Cafetur"
    entorno: str = "desarrollo"
    base_datos: str = "sqlite+aiosqlite:///./cafetur.db"
    nivel_registro: str = "INFO"
    token_telegram: str = ""
    secreto_webhook: str = ""
    url_publica: str = "http://localhost:8000"
    identificador_administrador: int = 0
    directorio_medios: str = "./medios"
    directorio_miniapp: str = "./miniapp"
    directorio_respaldos: str = "./respaldos"
    zona_horaria: str = "America/Bogota"
    rol_visible: Literal["", "visitante", "prestador", "administrador"] = ""
    permitir_init_data_dev: bool = True

    @property
    def es_produccion(self) -> bool:
        return self.entorno.lower() == "produccion"

    @property
    def es_desarrollo(self) -> bool:
        return self.entorno.lower() == "desarrollo"

    @property
    def zona(self) -> ZoneInfo:
        return ZoneInfo(self.zona_horaria)

    @property
    def token_telegram_configurado(self) -> bool:
        return bool(self.token_telegram.strip())


@lru_cache
def obtener_configuracion() -> Configuracion:
    """Devuelve la configuración vigente. El resultado se conserva en memoria."""
    return Configuracion()
