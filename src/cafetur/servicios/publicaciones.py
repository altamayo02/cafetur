"""Gestión de publicaciones propias, imágenes y máquina de estados."""

from __future__ import annotations

import re
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, with_polymorphic

from ..esquemas.publicaciones import (
    TIPOS_DE_CONTACTO,
    ContactoEntrada,
    ContactoGestion,
    HistorialResumen,
    ImagenGestion,
    PublicacionEntrada,
    PublicacionGestionDetalle,
    PublicacionGestionResumen,
)
from ..modelos import (
    Atractivo,
    Categoria,
    Contacto,
    Establecimiento,
    Evento,
    HistorialEstado,
    Imagen,
    Municipio,
    Prestador,
    Publicacion,
    Ruta,
    Usuario,
)
from ..permisos import exigir
from ..utilidades.texto import normalizar_texto

TIPOS = ("atractivo", "establecimiento", "ruta", "evento")
ESTADOS = ("borrador", "pendiente", "publicado", "rechazado", "archivado")
TRANSICIONES: dict[str, frozenset[str]] = {
    "borrador": frozenset({"pendiente"}),
    "pendiente": frozenset({"publicado", "rechazado"}),
    "rechazado": frozenset({"pendiente"}),
    "publicado": frozenset({"pendiente", "archivado"}),
    "archivado": frozenset(),
}
LARGO_MINIMO_MOTIVO = 5
LARGO_MAXIMO_MOTIVO = 300
MAXIMO_IMAGENES = 8
TIPOS_DE_IMAGEN = ("http://", "https://", "/medios/")

_CLASES = {
    "atractivo": Atractivo,
    "establecimiento": Establecimiento,
    "ruta": Ruta,
    "evento": Evento,
}

_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ErrorPublicacion(Exception):
    """Error de negocio con un mensaje apto para mostrarle al usuario."""


class ErrorValidacionPublicacion(ErrorPublicacion):
    """Los datos de la publicación no cumplen una regla de negocio."""


class ErrorConflictoPublicacion(ErrorPublicacion):
    """La operación choca con el estado actual de la publicación."""


def _limpio(valor: str | None) -> str:
    return " ".join((valor or "").split())


def _prestador_de(actor: Usuario) -> Prestador | None:
    return actor.prestador if actor.prestador is not None else None


async def _prestador_aprobado(sesion: AsyncSession, actor: Usuario) -> Prestador | None:
    """Devuelve el perfil del actor; el prestador debe estar aprobado.

    El administrador puede publicar sin perfil de negocio y ve todas las
    publicaciones. Un prestador solo administra las suyas.
    """
    exigir(actor.rol, "crear_publicacion_propia")
    prestador = _prestador_de(actor)
    if actor.rol == "administrador":
        return prestador
    if prestador is None or prestador.estado != "aprobado":
        raise ErrorConflictoPublicacion(
            "Tu cuenta de prestador debe estar aprobada para gestionar publicaciones."
        )
    return prestador


def _es_propietario(actor: Usuario, publicacion: Publicacion) -> bool:
    if actor.rol == "administrador":
        return True
    prestador = _prestador_de(actor)
    return (
        prestador is not None
        and publicacion.prestador_id is not None
        and publicacion.prestador_id == prestador.identificador
    )


def _consulta_completa():
    """Consulta base con las columnas de todas las subclases cargadas."""
    completa = with_polymorphic(Publicacion, "*")
    consulta = select(completa).options(
        selectinload(completa.municipio),
        selectinload(completa.categoria),
        selectinload(completa.imagenes),
        selectinload(completa.contactos),
        selectinload(completa.historial).selectinload(HistorialEstado.responsable),
        selectinload(completa.prestador).selectinload(Prestador.usuario),
    )
    return completa, consulta


async def _cargar(sesion: AsyncSession, identificador: int) -> Publicacion | None:
    completa, consulta = _consulta_completa()
    return await sesion.scalar(consulta.where(completa.identificador == identificador))


async def _cargar_propia(
    sesion: AsyncSession,
    actor: Usuario,
    identificador: int,
) -> Publicacion:
    publicacion = await _cargar(sesion, identificador)
    if publicacion is None:
        raise ErrorValidacionPublicacion("La publicación no existe.")
    if not _es_propietario(actor, publicacion):
        raise ErrorConflictoPublicacion("Solo puedes gestionar tus propias publicaciones.")
    return publicacion


def _validar_contactos(contactos: Iterable[Any]) -> list[tuple[str, str]]:
    limpios: list[tuple[str, str]] = []
    for contacto in contactos:
        tipo = _limpio(contacto.tipo).lower()
        valor = _limpio(contacto.valor)
        if tipo not in TIPOS_DE_CONTACTO:
            raise ErrorValidacionPublicacion(
                "El tipo de contacto debe ser teléfono, correo, sitio web o red social."
            )
        if len(valor) < 3:
            raise ErrorValidacionPublicacion("El dato de contacto es demasiado corto.")
        if tipo == "correo" and not _CORREO.match(valor):
            raise ErrorValidacionPublicacion("El correo electrónico no tiene un formato válido.")
        if tipo == "sitio_web" and not valor.lower().startswith(("http://", "https://")):
            raise ErrorValidacionPublicacion("El sitio web debe empezar por http:// o https://.")
        limpios.append((tipo, valor))
    if not limpios:
        raise ErrorValidacionPublicacion("Agrega al menos un canal de contacto.")
    return limpios


async def _validar_entrada(
    sesion: AsyncSession,
    datos: PublicacionEntrada,
) -> dict[str, Any]:
    """Valida campos obligatorios, referencias y reglas por tipo."""
    nombre = _limpio(datos.nombre)
    if len(nombre) < 3:
        raise ErrorValidacionPublicacion("El nombre debe tener al menos 3 caracteres.")
    if len(nombre) > 160:
        raise ErrorValidacionPublicacion("El nombre no puede superar 160 caracteres.")

    descripcion = _limpio(datos.descripcion)
    if len(descripcion) < 10:
        raise ErrorValidacionPublicacion("La descripción debe tener al menos 10 caracteres.")

    municipio = await sesion.get(Municipio, datos.municipio_id)
    if municipio is None or not municipio.activo:
        raise ErrorValidacionPublicacion("El municipio elegido no está disponible.")

    categoria = await sesion.get(Categoria, datos.categoria_id)
    if categoria is None or not categoria.activo:
        raise ErrorValidacionPublicacion("La categoría elegida no está disponible.")
    if categoria.tipo is not None and categoria.tipo != datos.tipo:
        raise ErrorValidacionPublicacion("La categoría no corresponde al tipo de publicación.")

    contactos = _validar_contactos(datos.contactos)
    if len(contactos) > 5:
        raise ErrorValidacionPublicacion("Una publicación admite máximo cinco contactos.")

    if datos.tipo == "evento" and datos.fecha_inicio is None:
        raise ErrorValidacionPublicacion("Los eventos necesitan una fecha de inicio.")
    if (
        datos.fecha_inicio is not None
        and datos.fecha_fin is not None
        and datos.fecha_fin < datos.fecha_inicio
    ):
        raise ErrorValidacionPublicacion("La fecha de fin no puede ser anterior a la de inicio.")

    return {
        "nombre": nombre,
        "nombre_normalizado": normalizar_texto(nombre),
        "descripcion": descripcion,
        "municipio": municipio,
        "categoria": categoria,
        "contactos": contactos,
    }


async def _hay_duplicado(
    sesion: AsyncSession,
    municipio_id: int,
    nombre_normalizado: str,
    excluir_id: int | None = None,
) -> bool:
    consulta = select(Publicacion.identificador).where(
        Publicacion.municipio_id == municipio_id,
        Publicacion.nombre_normalizado == nombre_normalizado,
    )
    if excluir_id is not None:
        consulta = consulta.where(Publicacion.identificador != excluir_id)
    return await sesion.scalar(consulta) is not None


def _instancia(datos: PublicacionEntrada, valores: dict[str, Any]) -> Publicacion:
    clase = _CLASES[datos.tipo]
    publicacion = clase(
        tipo=datos.tipo,
        nombre=valores["nombre"],
        nombre_normalizado=valores["nombre_normalizado"],
        descripcion=valores["descripcion"],
        municipio=valores["municipio"],
        categoria=valores["categoria"],
        estado="borrador",
        direccion=_limpio(datos.direccion) or None,
        latitud=Decimal(str(datos.latitud)) if datos.latitud is not None else None,
        longitud=Decimal(str(datos.longitud)) if datos.longitud is not None else None,
        contactos=[Contacto(tipo=tipo, valor=valor) for tipo, valor in valores["contactos"]],
    )
    _aplicar_detalle(publicacion, datos)
    return publicacion


def _aplicar_detalle(publicacion: Publicacion, datos: PublicacionEntrada) -> None:
    if isinstance(publicacion, Atractivo):
        publicacion.tipo_atractivo = _limpio(datos.tipo_atractivo) or None
    elif isinstance(publicacion, Establecimiento):
        publicacion.tipo_establecimiento = _limpio(datos.tipo_establecimiento) or None
        publicacion.horario = _limpio(datos.horario) or None
        publicacion.servicios = _limpio(datos.servicios) or None
    elif isinstance(publicacion, Ruta):
        publicacion.duracion = _limpio(datos.duracion) or None
        publicacion.dificultad = _limpio(datos.dificultad) or None
        publicacion.precio_referencia = datos.precio_referencia
    elif isinstance(publicacion, Evento):
        if datos.fecha_inicio is not None:
            publicacion.fecha_inicio = datos.fecha_inicio
        publicacion.fecha_fin = datos.fecha_fin
        publicacion.lugar = _limpio(datos.lugar) or None


def _registrar_historial(
    sesion: AsyncSession,
    publicacion: Publicacion,
    anterior: str | None,
    nuevo: str,
    actor: Usuario,
    motivo: str | None = None,
) -> None:
    sesion.add(
        HistorialEstado(
            publicacion=publicacion,
            estado_anterior=anterior,
            estado_nuevo=nuevo,
            motivo=motivo,
            responsable_id=actor.identificador,
        )
    )


async def _cambiar_estado(
    sesion: AsyncSession,
    publicacion: Publicacion,
    nuevo: str,
    actor: Usuario,
    motivo: str | None = None,
) -> None:
    anterior = publicacion.estado
    if nuevo not in TRANSICIONES.get(anterior, frozenset()):
        raise ErrorConflictoPublicacion(f"No se puede pasar de «{anterior}» a «{nuevo}».")
    publicacion.estado = nuevo
    _registrar_historial(sesion, publicacion, anterior, nuevo, actor, motivo)
    await sesion.flush()


async def crear_publicacion(
    sesion: AsyncSession,
    actor: Usuario,
    datos: PublicacionEntrada,
) -> Publicacion:
    """Crea una publicación en borrador a nombre del actor."""
    prestador = await _prestador_aprobado(sesion, actor)
    valores = await _validar_entrada(sesion, datos)
    if await _hay_duplicado(
        sesion,
        valores["municipio"].identificador,
        valores["nombre_normalizado"],
    ):
        raise ErrorConflictoPublicacion("Ya existe una publicación con ese nombre en el municipio.")

    publicacion = _instancia(datos, valores)
    publicacion.prestador = prestador
    sesion.add(publicacion)
    try:
        await sesion.flush()
    except IntegrityError as error:
        raise ErrorConflictoPublicacion(
            "Ya existe una publicación con ese nombre en el municipio."
        ) from error

    _registrar_historial(sesion, publicacion, None, "borrador", actor, "Creación de la publicación")
    await sesion.flush()
    return await _cargar(sesion, publicacion.identificador) or publicacion


async def editar_publicacion(
    sesion: AsyncSession,
    actor: Usuario,
    identificador: int,
    datos: PublicacionEntrada,
) -> Publicacion:
    """Actualiza una publicación propia.

    Un borrador sigue en borrador; una publicación pendiente sigue pendiente;
    una publicada o rechazada vuelve a pendiente para una nueva revisión.
    """
    exigir(actor.rol, "crear_publicacion_propia")
    publicacion = await _cargar_propia(sesion, actor, identificador)
    if publicacion.estado == "archivado":
        raise ErrorConflictoPublicacion("Una publicación archivada no se puede editar.")
    if datos.tipo != publicacion.tipo:
        raise ErrorValidacionPublicacion("El tipo de una publicación no se puede cambiar.")

    valores = await _validar_entrada(sesion, datos)
    if await _hay_duplicado(
        sesion,
        valores["municipio"].identificador,
        valores["nombre_normalizado"],
        publicacion.identificador,
    ):
        raise ErrorConflictoPublicacion("Ya existe una publicación con ese nombre en el municipio.")

    publicacion.nombre = valores["nombre"]
    publicacion.nombre_normalizado = valores["nombre_normalizado"]
    publicacion.descripcion = valores["descripcion"]
    publicacion.municipio = valores["municipio"]
    publicacion.categoria = valores["categoria"]
    publicacion.direccion = _limpio(datos.direccion) or None
    publicacion.latitud = Decimal(str(datos.latitud)) if datos.latitud is not None else None
    publicacion.longitud = Decimal(str(datos.longitud)) if datos.longitud is not None else None
    publicacion.contactos = [
        Contacto(tipo=tipo, valor=valor) for tipo, valor in valores["contactos"]
    ]
    _aplicar_detalle(publicacion, datos)

    if publicacion.estado == "publicado":
        await _cambiar_estado(
            sesion,
            publicacion,
            "pendiente",
            actor,
            "Edición de una publicación publicada",
        )
    elif publicacion.estado == "rechazado":
        await _cambiar_estado(
            sesion,
            publicacion,
            "pendiente",
            actor,
            "Corrección tras el rechazo",
        )
    else:
        await sesion.flush()
    return await _cargar(sesion, publicacion.identificador) or publicacion


async def enviar_a_validacion(
    sesion: AsyncSession,
    actor: Usuario,
    identificador: int,
) -> Publicacion:
    """Envía un borrador o una publicación rechazada a revisión."""
    exigir(actor.rol, "crear_publicacion_propia")
    publicacion = await _cargar_propia(sesion, actor, identificador)
    if publicacion.estado not in ("borrador", "rechazado"):
        raise ErrorConflictoPublicacion("Solo se envían a validación borradores o rechazadas.")
    if await _hay_duplicado(
        sesion,
        publicacion.municipio_id,
        publicacion.nombre_normalizado,
        publicacion.identificador,
    ):
        raise ErrorConflictoPublicacion("Ya existe una publicación con ese nombre en el municipio.")
    motivo = (
        "Corrección y reenvío a validación"
        if publicacion.estado == "rechazado"
        else "Envío a validación"
    )
    await _cambiar_estado(sesion, publicacion, "pendiente", actor, motivo)
    return await _cargar(sesion, publicacion.identificador) or publicacion


async def aprobar_publicacion(
    sesion: AsyncSession,
    actor: Usuario,
    identificador: int,
) -> Publicacion:
    """Publica una publicación pendiente. Solo el administrador."""
    exigir(actor.rol, "aprobar_publicaciones")
    publicacion = await _cargar(sesion, identificador)
    if publicacion is None:
        raise ErrorValidacionPublicacion("La publicación no existe.")
    if publicacion.estado != "pendiente":
        raise ErrorConflictoPublicacion("Solo se pueden aprobar publicaciones pendientes.")
    await _cambiar_estado(
        sesion,
        publicacion,
        "publicado",
        actor,
        "Aprobada por el administrador",
    )
    return await _cargar(sesion, identificador) or publicacion


async def rechazar_publicacion(
    sesion: AsyncSession,
    actor: Usuario,
    identificador: int,
    motivo: str,
) -> Publicacion:
    """Rechaza una publicación pendiente con un motivo. Solo el administrador."""
    exigir(actor.rol, "aprobar_publicaciones")
    limpio = _limpio(motivo)
    if len(limpio) < LARGO_MINIMO_MOTIVO:
        raise ErrorValidacionPublicacion(
            f"El motivo debe tener al menos {LARGO_MINIMO_MOTIVO} caracteres."
        )
    publicacion = await _cargar(sesion, identificador)
    if publicacion is None:
        raise ErrorValidacionPublicacion("La publicación no existe.")
    if publicacion.estado != "pendiente":
        raise ErrorConflictoPublicacion("Solo se pueden rechazar publicaciones pendientes.")
    await _cambiar_estado(sesion, publicacion, "rechazado", actor, limpio[:LARGO_MAXIMO_MOTIVO])
    return await _cargar(sesion, identificador) or publicacion


async def archivar_publicacion(
    sesion: AsyncSession,
    actor: Usuario,
    identificador: int,
) -> Publicacion:
    """Archiva una publicación publicada. Solo el administrador."""
    exigir(actor.rol, "aprobar_publicaciones")
    publicacion = await _cargar(sesion, identificador)
    if publicacion is None:
        raise ErrorValidacionPublicacion("La publicación no existe.")
    if publicacion.estado != "publicado":
        raise ErrorConflictoPublicacion("Solo se pueden archivar publicaciones publicadas.")
    await _cambiar_estado(
        sesion,
        publicacion,
        "archivado",
        actor,
        "Archivada por el administrador",
    )
    return await _cargar(sesion, identificador) or publicacion


async def listar_propias(sesion: AsyncSession, actor: Usuario) -> list[Publicacion]:
    """Publicaciones del prestador; el administrador ve todas."""
    exigir(actor.rol, "crear_publicacion_propia")
    completa, consulta = _consulta_completa()
    consulta = consulta.order_by(
        completa.actualizado_en.desc(),
        completa.identificador.desc(),
    )
    if actor.rol != "administrador":
        prestador = _prestador_de(actor)
        if prestador is None or prestador.estado != "aprobado":
            raise ErrorConflictoPublicacion(
                "Tu cuenta de prestador debe estar aprobada para gestionar publicaciones."
            )
        consulta = consulta.where(completa.prestador_id == prestador.identificador)
    return list((await sesion.scalars(consulta)).all())


async def listar_pendientes(sesion: AsyncSession, actor: Usuario) -> list[Publicacion]:
    """Publicaciones pendientes de revisión, solo para el administrador."""
    exigir(actor.rol, "aprobar_publicaciones")
    completa, consulta = _consulta_completa()
    consulta = consulta.where(completa.estado == "pendiente").order_by(
        completa.creado_en,
        completa.identificador,
    )
    return list((await sesion.scalars(consulta)).all())


async def contar_pendientes(sesion: AsyncSession, actor: Usuario) -> int:
    """Cantidad de publicaciones pendientes, solo para el administrador."""
    exigir(actor.rol, "aprobar_publicaciones")
    consulta = (
        select(func.count()).select_from(Publicacion).where(Publicacion.estado == "pendiente")
    )
    return await sesion.scalar(consulta) or 0


async def obtener_propia(
    sesion: AsyncSession,
    actor: Usuario,
    identificador: int,
) -> Publicacion:
    """Publicación concreta con verificación de propiedad."""
    exigir(actor.rol, "crear_publicacion_propia")
    return await _cargar_propia(sesion, actor, identificador)


def _validar_ruta_imagen(ruta: str) -> str:
    limpia = ruta.strip()
    if not limpia.startswith(TIPOS_DE_IMAGEN):
        raise ErrorValidacionPublicacion(
            "La imagen debe ser una dirección http(s) o un archivo del almacén de medios."
        )
    return limpia


async def agregar_imagen(
    sesion: AsyncSession,
    actor: Usuario,
    identificador: int,
    ruta: str,
    texto_alternativo: str | None = None,
    principal: bool = False,
) -> Publicacion:
    """Asocia una imagen a una publicación propia."""
    exigir(actor.rol, "cargar_imagenes_propias")
    publicacion = await _cargar_propia(sesion, actor, identificador)
    if publicacion.estado == "archivado":
        raise ErrorConflictoPublicacion("Una publicación archivada no admite imágenes.")
    if len(publicacion.imagenes) >= MAXIMO_IMAGENES:
        raise ErrorValidacionPublicacion(
            f"Una publicación admite máximo {MAXIMO_IMAGENES} imágenes."
        )
    ruta_limpia = _validar_ruta_imagen(ruta)
    orden = max((imagen.orden for imagen in publicacion.imagenes), default=-1) + 1
    if principal:
        for imagen in publicacion.imagenes:
            imagen.principal = False
    publicacion.imagenes.append(
        Imagen(
            ruta=ruta_limpia,
            texto_alternativo=_limpio(texto_alternativo) or None,
            orden=orden,
            principal=principal or not publicacion.imagenes,
        )
    )
    await sesion.flush()
    return await _cargar(sesion, identificador) or publicacion


async def retirar_imagen(
    sesion: AsyncSession,
    actor: Usuario,
    identificador: int,
    imagen_id: int,
) -> Publicacion:
    """Retira una imagen propia y conserva una principal si quedan más."""
    exigir(actor.rol, "cargar_imagenes_propias")
    publicacion = await _cargar_propia(sesion, actor, identificador)
    imagen = next(
        (item for item in publicacion.imagenes if item.identificador == imagen_id),
        None,
    )
    if imagen is None:
        raise ErrorValidacionPublicacion("La imagen no existe en esta publicación.")
    era_principal = imagen.principal
    publicacion.imagenes.remove(imagen)
    if era_principal and publicacion.imagenes:
        publicacion.imagenes[0].principal = True
    await sesion.flush()
    return await _cargar(sesion, identificador) or publicacion


def _imagen_principal(publicacion: Publicacion) -> str | None:
    if not publicacion.imagenes:
        return None
    for imagen in publicacion.imagenes:
        if imagen.principal:
            return imagen.ruta
    return publicacion.imagenes[0].ruta


def _motivo_rechazo(publicacion: Publicacion) -> str | None:
    for entrada in reversed(publicacion.historial):
        if entrada.estado_nuevo == "rechazado":
            return entrada.motivo
    return None


def _detalle(publicacion: Publicacion) -> dict[str, object]:
    if isinstance(publicacion, Atractivo):
        return {"tipo_atractivo": publicacion.tipo_atractivo}
    if isinstance(publicacion, Establecimiento):
        return {
            "tipo_establecimiento": publicacion.tipo_establecimiento,
            "horario": publicacion.horario,
            "servicios": publicacion.servicios,
        }
    if isinstance(publicacion, Ruta):
        return {
            "duracion": publicacion.duracion,
            "dificultad": publicacion.dificultad,
            "precio_referencia": (
                str(publicacion.precio_referencia)
                if publicacion.precio_referencia is not None
                else None
            ),
        }
    if isinstance(publicacion, Evento):
        return {
            "fecha_inicio": publicacion.fecha_inicio.isoformat(),
            "fecha_fin": (
                publicacion.fecha_fin.isoformat() if publicacion.fecha_fin is not None else None
            ),
            "lugar": publicacion.lugar,
        }
    return {}


def entrada_desde(publicacion: Publicacion) -> PublicacionEntrada:
    """Reconstruye los datos editables de una publicación existente."""
    detalle = _detalle(publicacion)
    return PublicacionEntrada(
        tipo=publicacion.tipo,
        nombre=publicacion.nombre,
        descripcion=publicacion.descripcion or "",
        municipio_id=publicacion.municipio_id,
        categoria_id=publicacion.categoria_id,
        direccion=publicacion.direccion,
        latitud=float(publicacion.latitud) if publicacion.latitud is not None else None,
        longitud=float(publicacion.longitud) if publicacion.longitud is not None else None,
        contactos=[
            ContactoEntrada(tipo=contacto.tipo, valor=contacto.valor)
            for contacto in publicacion.contactos
        ],
        tipo_atractivo=detalle.get("tipo_atractivo"),
        tipo_establecimiento=detalle.get("tipo_establecimiento"),
        horario=detalle.get("horario"),
        servicios=detalle.get("servicios"),
        duracion=detalle.get("duracion"),
        dificultad=detalle.get("dificultad"),
        precio_referencia=detalle.get("precio_referencia"),
        fecha_inicio=publicacion.fecha_inicio if isinstance(publicacion, Evento) else None,
        fecha_fin=publicacion.fecha_fin if isinstance(publicacion, Evento) else None,
        lugar=detalle.get("lugar"),
    )


def resumir_publicacion(publicacion: Publicacion) -> PublicacionGestionResumen:
    """Convierte una publicación en su contrato de respuesta."""
    return PublicacionGestionResumen(
        identificador=publicacion.identificador,
        tipo=publicacion.tipo,
        nombre=publicacion.nombre,
        descripcion=publicacion.descripcion,
        municipio_id=publicacion.municipio_id,
        municipio=publicacion.municipio.nombre,
        categoria_id=publicacion.categoria_id,
        categoria=publicacion.categoria.nombre,
        estado=publicacion.estado,
        direccion=publicacion.direccion,
        latitud=float(publicacion.latitud) if publicacion.latitud is not None else None,
        longitud=float(publicacion.longitud) if publicacion.longitud is not None else None,
        prestador_id=publicacion.prestador_id,
        imagen_principal=_imagen_principal(publicacion),
        motivo_rechazo=_motivo_rechazo(publicacion),
        creado_en=publicacion.creado_en,
        actualizado_en=publicacion.actualizado_en,
    )


def detalle_publicacion(publicacion: Publicacion) -> PublicacionGestionDetalle:
    """Ficha completa para el panel del prestador y la moderación."""
    resumen = resumir_publicacion(publicacion)
    return PublicacionGestionDetalle(
        **resumen.model_dump(),
        imagenes=[
            ImagenGestion(
                identificador=imagen.identificador,
                ruta=imagen.ruta,
                texto_alternativo=imagen.texto_alternativo,
                orden=imagen.orden,
                principal=imagen.principal,
            )
            for imagen in publicacion.imagenes
        ],
        contactos=[
            ContactoGestion(
                identificador=contacto.identificador,
                tipo=contacto.tipo,
                valor=contacto.valor,
            )
            for contacto in publicacion.contactos
        ],
        historial=[
            HistorialResumen(
                estado_anterior=entrada.estado_anterior,
                estado_nuevo=entrada.estado_nuevo,
                motivo=entrada.motivo,
                responsable=(
                    entrada.responsable.nombre if entrada.responsable is not None else None
                ),
                creado_en=entrada.creado_en,
            )
            for entrada in publicacion.historial
        ],
        detalle=_detalle(publicacion),
    )


def estados_disponibles(estado: str) -> frozenset[str]:
    """Estados alcanzables desde uno dado; útil para la interfaz."""
    return TRANSICIONES.get(estado, frozenset())
