"""Contratos de las publicaciones propias y su validación."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

TipoPublicacion = Literal["atractivo", "establecimiento", "ruta", "evento"]

TIPOS_DE_CONTACTO = ("telefono", "correo", "sitio_web", "red_social")


class ContactoEntrada(BaseModel):
    """Canal de contacto que envía el prestador."""

    tipo: str = Field(min_length=1, max_length=30)
    valor: str = Field(min_length=3, max_length=200)


class ImagenEntrada(BaseModel):
    """Imagen que se asocia a una publicación."""

    ruta: str = Field(min_length=1, max_length=500)
    texto_alternativo: str | None = Field(default=None, max_length=200)
    principal: bool = False


class PublicacionEntrada(BaseModel):
    """Datos comunes y detalles opcionales según el tipo de publicación."""

    tipo: TipoPublicacion
    nombre: str = Field(min_length=3, max_length=160)
    descripcion: str = Field(min_length=10, max_length=4000)
    municipio_id: int = Field(gt=0)
    categoria_id: int = Field(gt=0)
    direccion: str | None = Field(default=None, max_length=200)
    latitud: float | None = Field(default=None, ge=-90, le=90)
    longitud: float | None = Field(default=None, ge=-180, le=180)
    contactos: list[ContactoEntrada] = Field(default_factory=list, max_length=5)

    tipo_atractivo: str | None = Field(default=None, max_length=40)

    tipo_establecimiento: str | None = Field(default=None, max_length=40)
    horario: str | None = Field(default=None, max_length=200)
    servicios: str | None = Field(default=None, max_length=2000)

    duracion: str | None = Field(default=None, max_length=60)
    dificultad: str | None = Field(default=None, max_length=30)
    precio_referencia: Decimal | None = Field(default=None, ge=0)

    fecha_inicio: date | None = None
    fecha_fin: date | None = None
    lugar: str | None = Field(default=None, max_length=160)

    @model_validator(mode="after")
    def validar_detalle(self) -> "PublicacionEntrada":
        """Exige la fecha de inicio en los eventos y un orden coherente."""
        if self.tipo == "evento" and self.fecha_inicio is None:
            raise ValueError("Los eventos necesitan una fecha de inicio.")
        if (
            self.fecha_inicio is not None
            and self.fecha_fin is not None
            and self.fecha_fin < self.fecha_inicio
        ):
            raise ValueError("La fecha de fin no puede ser anterior a la fecha de inicio.")
        return self


class MotivoEntrada(BaseModel):
    """Motivo que exige el administrador para rechazar."""

    motivo: str = Field(min_length=5, max_length=300)


class ImagenGestion(BaseModel):
    identificador: int
    ruta: str
    texto_alternativo: str | None = None
    orden: int
    principal: bool


class ContactoGestion(BaseModel):
    identificador: int
    tipo: str
    valor: str


class HistorialResumen(BaseModel):
    estado_anterior: str | None = None
    estado_nuevo: str
    motivo: str | None = None
    responsable: str | None = None
    creado_en: datetime


class PublicacionGestionResumen(BaseModel):
    identificador: int
    tipo: str
    nombre: str
    descripcion: str | None = None
    municipio_id: int
    municipio: str
    categoria_id: int
    categoria: str
    estado: str
    direccion: str | None = None
    latitud: float | None = None
    longitud: float | None = None
    prestador_id: int | None = None
    imagen_principal: str | None = None
    motivo_rechazo: str | None = None
    creado_en: datetime
    actualizado_en: datetime


class PublicacionGestionDetalle(PublicacionGestionResumen):
    imagenes: list[ImagenGestion] = Field(default_factory=list)
    contactos: list[ContactoGestion] = Field(default_factory=list)
    historial: list[HistorialResumen] = Field(default_factory=list)
    detalle: dict[str, object] = Field(default_factory=dict)
