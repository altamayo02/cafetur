"""Contrato de respuesta del asistente conversacional."""

from pydantic import BaseModel, Field

LARGO_MAXIMO_RESPUESTA = 700
MAXIMO_ACCIONES = 4

ACCIONES_PERMITIDAS = frozenset(
    {
        "ver_publicacion",
        "ver_mapa",
        "ver_galeria",
        "ver_municipio",
        "ver_eventos",
        "mis_solicitudes",
        "solicitar_prestador",
        "contactar_admin",
        "destinos",
        "agenda",
    }
)

ACCIONES_CON_PUBLICACION = frozenset({"ver_publicacion", "ver_mapa", "ver_galeria"})


class AccionAsistente(BaseModel):
    """Acción que el asistente propone y el servidor valida."""

    tipo: str
    id: int | None = None
    municipio_id: int | None = None
    etiqueta: str | None = None


class RespuestaAsistente(BaseModel):
    """Respuesta breve del asistente con acciones acotadas."""

    respuesta: str
    acciones: list[AccionAsistente] = Field(default_factory=list)
