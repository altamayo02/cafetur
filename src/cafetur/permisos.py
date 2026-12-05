"""Matriz de permisos por rol.

Es la única fuente de verdad sobre qué puede hacer cada rol. Los servicios
la consultan antes de ejecutar acciones sensibles; la interfaz solo la refleja.
"""

ROLES = ("visitante", "prestador", "administrador")
TODOS = frozenset(ROLES)
GESTION = frozenset({"prestador", "administrador"})

CAPACIDADES: dict[str, frozenset[str]] = {
    # Catálogo público
    "explorar_catalogo": TODOS,
    "consultar_ficha": TODOS,
    "enviar_solicitud_informacion": TODOS,
    "enviar_solicitud_reserva": TODOS,
    # Cuenta de prestador: la pide quien aún no tiene perfil aprobado
    "solicitar_cuenta_prestador": frozenset({"visitante", "administrador"}),
    # Gestión del prestador
    "crear_publicacion_propia": GESTION,
    "cargar_imagenes_propias": GESTION,
    "atender_solicitudes_propias": GESTION,
    # Administración
    "aprobar_prestadores": frozenset({"administrador"}),
    "aprobar_publicaciones": frozenset({"administrador"}),
    "gestionar_municipios_categorias": frozenset({"administrador"}),
    "gestionar_usuarios": frozenset({"administrador"}),
    "consultar_todas_solicitudes": frozenset({"administrador"}),
    "moderar_solicitudes": frozenset({"administrador"}),
    "consultar_reportes": frozenset({"administrador"}),
}


class PermisoDenegado(Exception):
    """Se intentó una acción no permitida para el rol."""


def puede(rol: str, capacidad: str) -> bool:
    """Indica si el rol tiene la capacidad. Una capacidad desconocida es un error."""
    if capacidad not in CAPACIDADES:
        raise ValueError(f"Capacidad desconocida: {capacidad}")
    return rol in CAPACIDADES[capacidad]


def exigir(rol: str, capacidad: str) -> None:
    """Lanza PermisoDenegado si el rol no tiene la capacidad."""
    if not puede(rol, capacidad):
        raise PermisoDenegado("No tienes permiso para realizar esta acción.")


def es_propietario(
    rol: str,
    prestador_id: int | None,
    publicacion_prestador_id: int | None,
) -> bool:
    """Indica si el actor puede administrar el recurso.

    El administrador puede con todo; el prestador solo con sus propios registros.
    """
    if rol == "administrador":
        return True
    return prestador_id is not None and publicacion_prestador_id == prestador_id
