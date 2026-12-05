"""Esquemas del catálogo público."""

from datetime import date
from typing import Any

from pydantic import BaseModel, Field


class CategoriaResumen(BaseModel):
    identificador: int
    nombre: str
    tipo: str | None = None


class ImagenResumen(BaseModel):
    ruta: str
    texto_alternativo: str | None = None
    principal: bool = False


class ContactoResumen(BaseModel):
    tipo: str
    valor: str


class MunicipioResumen(BaseModel):
    identificador: int
    nombre: str
    descripcion: str | None = None
    total_publicaciones: int = 0


class PublicacionResumen(BaseModel):
    identificador: int
    tipo: str
    nombre: str
    descripcion: str | None = None
    municipio_id: int
    municipio: str
    categoria: str | None = None
    imagen_principal: str | None = None


class PublicacionDetalle(PublicacionResumen):
    prestador_id: int | None = None
    direccion: str | None = None
    latitud: float | None = None
    longitud: float | None = None
    imagenes: list[ImagenResumen] = Field(default_factory=list)
    contactos: list[ContactoResumen] = Field(default_factory=list)
    detalle: dict[str, Any] = Field(default_factory=dict)


class MunicipioDetalle(BaseModel):
    identificador: int
    nombre: str
    descripcion: str | None = None
    publicaciones: dict[str, list[PublicacionResumen]] = Field(default_factory=dict)


class EventoResumen(PublicacionResumen):
    fecha_inicio: date
    fecha_fin: date | None = None
    lugar: str | None = None
