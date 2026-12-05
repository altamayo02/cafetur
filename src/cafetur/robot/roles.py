"""Rol visible del robot para la validación por roles en desarrollo."""

from __future__ import annotations

from ..configuracion import Configuracion
from ..modelos import Usuario

ROLES_VISIBLES = ("visitante", "prestador", "administrador")

_roles_activos: dict[int, str] = {}


def rol_simulado(config: Configuracion, identificador_telegram: int) -> str | None:
    """Rol simulado del administrador en desarrollo, o None si no aplica."""
    if not config.es_desarrollo:
        return None
    if identificador_telegram != config.identificador_administrador:
        return None
    return _roles_activos.get(identificador_telegram) or config.rol_visible or "administrador"


def rol_visible(config: Configuracion, usuario: Usuario) -> str:
    """Rol con el que se presenta el robot.

    Solo el administrador puede tener un rol visible distinto al real. El
    cambio vive en memoria y no altera los permisos de la base de datos.
    """
    return rol_simulado(config, usuario.identificador_telegram) or usuario.rol


def fijar_rol_visible(identificador_telegram: int, rol: str) -> None:
    """Cambia el rol visible de un chat en desarrollo."""
    if rol not in ROLES_VISIBLES:
        raise ValueError(f"Rol visible desconocido: {rol}")
    _roles_activos[identificador_telegram] = rol


def limpiar_roles_visibles() -> None:
    """Restablece los roles visibles; útil para pruebas."""
    _roles_activos.clear()


def puede_cambiar_rol(config: Configuracion, usuario: Usuario) -> bool:
    """Indica si el usuario puede usar /rol en este entorno."""
    return config.es_desarrollo and (
        usuario.identificador_telegram == config.identificador_administrador
    )
