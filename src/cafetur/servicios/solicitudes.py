"""Solicitudes de información y reserva, radicado y trazabilidad."""

from __future__ import annotations

import html
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..configuracion import obtener_configuracion
from ..esquemas.solicitudes import (
    HistorialSolicitud,
    SolicitudDetalle,
    SolicitudEntrada,
    SolicitudResumen,
)
from ..modelos import (
    HistorialEstado,
    Prestador,
    Publicacion,
    Solicitud,
    Usuario,
)
from ..permisos import exigir
from . import avisos

TIPOS = ("informacion", "reserva")
ESTADOS = (
    "recibida",
    "en_revision",
    "respondida",
    "aceptada",
    "aceptada_auto",
    "rechazada",
    "cancelada",
    "anulada",
    "vencida",
)
ESTADOS_ABIERTOS = ("recibida", "en_revision")
TRANSICIONES: dict[str, dict[str, frozenset[str]]] = {
    "informacion": {
        "recibida": frozenset({"en_revision", "respondida", "rechazada", "cancelada"}),
        "en_revision": frozenset({"respondida", "rechazada", "cancelada"}),
        "respondida": frozenset(),
        "rechazada": frozenset(),
        "cancelada": frozenset(),
    },
    "reserva": {
        "recibida": frozenset({"en_revision", "aceptada_auto", "cancelada", "vencida"}),
        "en_revision": frozenset({"aceptada", "rechazada", "cancelada", "vencida"}),
        "aceptada_auto": frozenset({"aceptada", "anulada"}),
        "aceptada": frozenset(),
        "rechazada": frozenset(),
        "cancelada": frozenset(),
        "anulada": frozenset(),
        "vencida": frozenset(),
    },
}

ETIQUETAS_TIPO = {
    "informacion": "Información",
    "reserva": "Reserva",
}

ETIQUETAS_ESTADO = {
    "recibida": "Recibida",
    "en_revision": "En revisión",
    "respondida": "Respondida",
    "aceptada": "Aceptada",
    "aceptada_auto": "Aceptada automáticamente",
    "rechazada": "Rechazada",
    "cancelada": "Cancelada",
    "anulada": "Anulada",
    "vencida": "Vencida",
}

VENTANA_DUPLICADOS = timedelta(minutes=30)
HORAS_ANTELACION = 48
LARGO_MINIMO_OBSERVACION = 5
LARGO_MAXIMO_OBSERVACION = 1000
LARGO_MINIMO_MOTIVO = 5
LARGO_MAXIMO_MOTIVO = 300
MAXIMO_INTENTOS_RADICADO = 5
MAXIMO_SOLICITUDES_ABIERTAS = 10


class ErrorSolicitud(Exception):
    """Error de negocio con un mensaje apto para mostrarle al usuario."""


class ErrorValidacionSolicitud(ErrorSolicitud):
    """Los datos de la solicitud no cumplen una regla de negocio."""


class ErrorConflictoSolicitud(ErrorSolicitud):
    """La operación choca con el estado actual de la solicitud."""


def _limpio(valor: str | None) -> str:
    return " ".join((valor or "").split())


def _prestador_de(actor: Usuario) -> Prestador | None:
    return actor.prestador


def _es_solicitante(actor: Usuario, solicitud: Solicitud) -> bool:
    return solicitud.usuario_id == actor.identificador


def _es_prestador_de(actor: Usuario, solicitud: Solicitud) -> bool:
    prestador = _prestador_de(actor)
    return (
        prestador is not None
        and solicitud.publicacion.prestador_id is not None
        and solicitud.publicacion.prestador_id == prestador.identificador
    )


def _puede_atender(actor: Usuario, solicitud: Solicitud) -> bool:
    return actor.rol == "administrador" or _es_prestador_de(actor, solicitud)


def _consulta():
    """Consulta base con publicación, prestador, solicitante e historial."""
    consulta = select(Solicitud).options(
        selectinload(Solicitud.publicacion).selectinload(Publicacion.municipio),
        selectinload(Solicitud.publicacion)
        .selectinload(Publicacion.prestador)
        .selectinload(Prestador.usuario),
        selectinload(Solicitud.usuario),
        selectinload(Solicitud.historial).selectinload(HistorialEstado.responsable),
    )
    return consulta


async def _cargar(sesion: AsyncSession, identificador: int) -> Solicitud | None:
    return await sesion.scalar(_consulta().where(Solicitud.identificador == identificador))


async def _cargar_publicacion(sesion: AsyncSession, identificador: int) -> Publicacion | None:
    consulta = (
        select(Publicacion)
        .where(Publicacion.identificador == identificador)
        .options(
            selectinload(Publicacion.municipio),
            selectinload(Publicacion.prestador).selectinload(Prestador.usuario),
        )
    )
    return await sesion.scalar(consulta)


def _registrar_historial(
    sesion: AsyncSession,
    solicitud: Solicitud,
    anterior: str | None,
    nuevo: str,
    responsable: Usuario | None,
    motivo: str | None = None,
) -> None:
    sesion.add(
        HistorialEstado(
            solicitud=solicitud,
            estado_anterior=anterior,
            estado_nuevo=nuevo,
            motivo=motivo,
            responsable_id=responsable.identificador if responsable is not None else None,
        )
    )


async def _cambiar_estado(
    sesion: AsyncSession,
    solicitud: Solicitud,
    nuevo: str,
    responsable: Usuario | None,
    motivo: str | None = None,
) -> None:
    anterior = solicitud.estado
    permitidas = TRANSICIONES[solicitud.tipo].get(anterior, frozenset())
    if nuevo not in permitidas:
        raise ErrorConflictoSolicitud(
            f"No se puede pasar de «{ETIQUETAS_ESTADO.get(anterior, anterior)}» "
            f"a «{ETIQUETAS_ESTADO.get(nuevo, nuevo)}»."
        )
    solicitud.estado = nuevo
    _registrar_historial(sesion, solicitud, anterior, nuevo, responsable, motivo)
    await sesion.flush()


def _zona(zona: ZoneInfo | None = None) -> ZoneInfo:
    return zona or obtener_configuracion().zona


def _ahora(ahora: datetime | None = None, zona: ZoneInfo | None = None) -> datetime:
    """Devuelve el instante actual en la zona configurada."""
    if ahora is None:
        return datetime.now(_zona(zona))
    if ahora.tzinfo is None:
        return ahora.replace(tzinfo=_zona(zona))
    return ahora.astimezone(_zona(zona))


def _vence_en(fecha_deseada: date, zona: ZoneInfo | None = None) -> datetime:
    """Calcula el vencimiento: 48 horas antes del final del día deseado."""
    final = datetime.combine(fecha_deseada, time(23, 59, 59), tzinfo=_zona(zona))
    return final - timedelta(hours=HORAS_ANTELACION)


def fecha_minima_reserva(
    ahora: datetime | None = None,
    zona: ZoneInfo | None = None,
) -> date:
    """Primera fecha que aún deja 48 horas antes del final del día."""
    momento = _ahora(ahora, zona)
    fecha = momento.date()
    while _vence_en(fecha, zona) <= momento:
        fecha += timedelta(days=1)
    return fecha


async def _siguiente_radicado(sesion: AsyncSession) -> str:
    anio = date.today().year
    patron = f"CAF-{anio}-%"
    with sesion.no_autoflush:
        actual = await sesion.scalar(
            select(func.max(Solicitud.radicado)).where(Solicitud.radicado.like(patron))
        )
    numero = 1 if actual is None else int(actual.rsplit("-", 1)[1]) + 1
    return f"CAF-{anio}-{numero:06d}"


async def _crear_con_radicado(
    sesion: AsyncSession,
    construir,
) -> Solicitud:
    """Inserta la solicitud reintentando si otro proceso tomó el radicado."""
    for _ in range(MAXIMO_INTENTOS_RADICADO):
        radicado = await _siguiente_radicado(sesion)
        solicitud = construir(radicado)
        sesion.add(solicitud)
        try:
            async with sesion.begin_nested():
                await sesion.flush()
        except IntegrityError:
            if solicitud in sesion:
                sesion.expunge(solicitud)
            continue
        return solicitud
    raise ErrorConflictoSolicitud("No se pudo generar el radicado. Intenta de nuevo.")


async def _validar_entrada(
    sesion: AsyncSession,
    actor: Usuario,
    datos: SolicitudEntrada,
    ahora: datetime | None = None,
) -> tuple[Publicacion, dict[str, object]]:
    publicacion = await _cargar_publicacion(sesion, datos.publicacion_id)
    if publicacion is None or publicacion.estado != "publicado":
        raise ErrorValidacionSolicitud("La publicación no está disponible para solicitudes.")
    if publicacion.prestador_id is None:
        raise ErrorValidacionSolicitud(
            "Esta publicación aún no tiene prestador asignado y no admite solicitudes."
        )
    prestador = _prestador_de(actor)
    if (
        prestador is not None
        and publicacion.prestador_id == prestador.identificador
        and not obtener_configuracion().es_desarrollo
    ):
        raise ErrorConflictoSolicitud("No puedes enviar una solicitud a tu propia publicación.")

    observaciones = _limpio(datos.observaciones)
    if datos.tipo == "informacion" and len(observaciones) < LARGO_MINIMO_OBSERVACION:
        raise ErrorValidacionSolicitud(
            f"El mensaje debe tener al menos {LARGO_MINIMO_OBSERVACION} caracteres."
        )
    if observaciones and len(observaciones) < LARGO_MINIMO_OBSERVACION:
        raise ErrorValidacionSolicitud(
            f"Las observaciones deben tener al menos {LARGO_MINIMO_OBSERVACION} caracteres."
        )
    if len(observaciones) > LARGO_MAXIMO_OBSERVACION:
        raise ErrorValidacionSolicitud(
            f"Las observaciones no pueden superar {LARGO_MAXIMO_OBSERVACION} caracteres."
        )

    fecha_deseada: date | None = None
    cantidad_personas: int | None = None
    vence_en: datetime | None = None
    if datos.tipo == "reserva":
        if datos.fecha_deseada is None or datos.cantidad_personas is None:
            raise ErrorValidacionSolicitud("La reserva necesita fecha y cantidad de personas.")
        minima = fecha_minima_reserva(ahora)
        if datos.fecha_deseada < minima:
            raise ErrorValidacionSolicitud(
                "La reserva debe solicitarse con al menos 48 horas de anticipación. "
                f"La fecha más próxima disponible es {minima.strftime('%d/%m/%Y')}."
            )
        fecha_deseada = datos.fecha_deseada
        cantidad_personas = datos.cantidad_personas
        vence_en = _vence_en(fecha_deseada)

    return publicacion, {
        "observaciones": observaciones or None,
        "fecha_deseada": fecha_deseada,
        "cantidad_personas": cantidad_personas,
        "vence_en": vence_en,
    }


async def _reciente(
    sesion: AsyncSession,
    actor: Usuario,
    publicacion_id: int,
    tipo: str,
) -> Solicitud | None:
    limite = datetime.now(UTC) - VENTANA_DUPLICADOS
    consulta = (
        select(Solicitud)
        .where(
            Solicitud.usuario_id == actor.identificador,
            Solicitud.publicacion_id == publicacion_id,
            Solicitud.tipo == tipo,
            Solicitud.estado.in_(("recibida", "en_revision", "aceptada_auto")),
            Solicitud.creado_en >= limite,
        )
        .order_by(Solicitud.identificador.desc())
        .limit(1)
    )
    return await sesion.scalar(consulta)


async def _administradores(sesion: AsyncSession) -> list[Usuario]:
    consulta = select(Usuario).where(
        Usuario.rol == "administrador",
        Usuario.estado == "activo",
    )
    return list((await sesion.scalars(consulta)).all())


def _nombre(valor: str | None) -> str:
    return html.escape(valor) if valor else "Sin nombre"


def _lineas_solicitud(solicitud: Solicitud, incluir_visitante: bool = False) -> list[str]:
    publicacion = solicitud.publicacion
    lineas = [
        f"Radicado: <b>{html.escape(solicitud.radicado)}</b>",
        f"Publicación: <b>{_nombre(publicacion.nombre)}</b>",
        f"Municipio: {_nombre(publicacion.municipio.nombre)}",
        f"Tipo: {ETIQUETAS_TIPO.get(solicitud.tipo, solicitud.tipo)}",
    ]
    if solicitud.tipo == "reserva":
        if solicitud.fecha_deseada is not None:
            lineas.append(f"Fecha deseada: {solicitud.fecha_deseada.strftime('%d/%m/%Y')}")
        if solicitud.cantidad_personas is not None:
            lineas.append(f"Personas: {solicitud.cantidad_personas}")
    if solicitud.observaciones:
        lineas.append(f"Observaciones: {html.escape(solicitud.observaciones)}")
    if solicitud.respuesta:
        lineas.append(f"Respuesta: {html.escape(solicitud.respuesta)}")
    if incluir_visitante:
        lineas.append(
            f"Visitante: {_nombre(solicitud.usuario.nombre)} "
            f"(<code>{solicitud.usuario.identificador_telegram}</code>)"
        )
    return lineas


def texto_creacion_visitante(solicitud: Solicitud) -> str:
    lineas = ["✅ <b>Solicitud registrada</b>", "", *_lineas_solicitud(solicitud), ""]
    if solicitud.estado == "aceptada_auto":
        lineas.append(
            "El prestador es de confianza: la solicitud fue aceptada automáticamente "
            "y queda sujeta a moderación."
        )
    else:
        lineas.append("El prestador revisará tu solicitud y te avisaremos por aquí.")
    prestador = solicitud.publicacion.prestador
    if (
        obtener_configuracion().es_desarrollo
        and prestador is not None
        and prestador.usuario_id == solicitud.usuario_id
    ):
        lineas.extend(
            [
                "",
                "[DEV] Estás solicitando tu propia publicación. Podrás atenderla "
                "al cambiar al rol Prestador con /rol prestador.",
            ]
        )
    return "\n".join(lineas)


def _texto_nueva_prestador(solicitud: Solicitud) -> str:
    return "\n".join(
        [
            "📩 <b>Nueva solicitud</b>",
            "",
            *_lineas_solicitud(solicitud, incluir_visitante=True),
            "",
            "Abre /bandeja para atenderla.",
        ]
    )


async def _notificar_moderacion(sesion: AsyncSession, solicitud: Solicitud) -> None:
    """Avisa al administrador que una autoaceptación espera moderación."""
    texto = "\n".join(
        [
            "🛡️ <b>Solicitud autoaceptada pendiente de moderación</b>",
            "",
            *_lineas_solicitud(solicitud, incluir_visitante=True),
            "",
            "Abre /autoaceptadas para confirmarla o anularla.",
        ]
    )
    for administrador in await _administradores(sesion):
        avisos.encolar(
            sesion,
            usuario_id=administrador.identificador,
            texto=texto,
            solicitud=solicitud,
            rol_destino="administrador",
        )


async def _notificar_creacion(
    sesion: AsyncSession,
    solicitud: Solicitud,
) -> None:
    """Avisa al prestador de la publicación.

    El visitante ya recibe el radicado en la respuesta de la interfaz. Las
    publicaciones sin prestador no admiten solicitudes.
    """
    prestador = solicitud.publicacion.prestador
    if prestador is not None and prestador.usuario is not None:
        avisos.encolar(
            sesion,
            usuario_id=prestador.usuario.identificador,
            texto=_texto_nueva_prestador(solicitud),
            solicitud=solicitud,
            rol_destino="prestador",
        )


async def crear_solicitud(
    sesion: AsyncSession,
    actor: Usuario,
    datos: SolicitudEntrada,
    ahora: datetime | None = None,
) -> Solicitud:
    """Registra una solicitud con radicado y aplica autoaceptación si aplica."""
    exigir(actor.rol, f"enviar_solicitud_{datos.tipo}")
    publicacion, valores = await _validar_entrada(sesion, actor, datos, ahora)

    reciente = await _reciente(sesion, actor, publicacion.identificador, datos.tipo)
    if reciente is not None:
        raise ErrorConflictoSolicitud(
            f"Ya tienes una solicitud abierta para esta publicación "
            f"(radicado {reciente.radicado}). Espera la respuesta antes de reenviar."
        )
    abiertas = await sesion.scalar(
        select(func.count())
        .select_from(Solicitud)
        .where(
            Solicitud.usuario_id == actor.identificador,
            Solicitud.estado.in_(ESTADOS_ABIERTOS),
        )
    )
    if (abiertas or 0) >= MAXIMO_SOLICITUDES_ABIERTAS:
        raise ErrorConflictoSolicitud(
            "Tienes demasiadas solicitudes abiertas. Espera una respuesta antes de crear otra."
        )

    def construir(radicado: str) -> Solicitud:
        return Solicitud(
            publicacion=publicacion,
            usuario=actor,
            tipo=datos.tipo,
            radicado=radicado,
            observaciones=valores["observaciones"],
            fecha_deseada=valores["fecha_deseada"],
            cantidad_personas=valores["cantidad_personas"],
            vence_en=valores["vence_en"],
            estado="recibida",
        )

    solicitud = await _crear_con_radicado(sesion, construir)
    _registrar_historial(
        sesion,
        solicitud,
        None,
        "recibida",
        actor,
        "Creación de la solicitud",
    )
    await sesion.flush()

    prestador = publicacion.prestador
    if (
        datos.tipo == "reserva"
        and prestador is not None
        and prestador.estado == "aprobado"
        and prestador.confianza
    ):
        await _cambiar_estado(
            sesion,
            solicitud,
            "aceptada_auto",
            None,
            "Aceptación automática por prestador de confianza",
        )
        await _notificar_moderacion(sesion, solicitud)

    await _notificar_creacion(sesion, solicitud)
    await sesion.flush()
    return await _cargar(sesion, solicitud.identificador) or solicitud


def _validar_motivo(motivo: str | None, obligatorio: bool) -> str | None:
    limpio = _limpio(motivo)
    if not limpio:
        if obligatorio:
            raise ErrorValidacionSolicitud(
                f"El motivo debe tener al menos {LARGO_MINIMO_MOTIVO} caracteres."
            )
        return None
    if len(limpio) < LARGO_MINIMO_MOTIVO:
        raise ErrorValidacionSolicitud(
            f"El motivo debe tener al menos {LARGO_MINIMO_MOTIVO} caracteres."
        )
    return limpio[:LARGO_MAXIMO_MOTIVO]


async def _cargar_atendible(
    sesion: AsyncSession,
    actor: Usuario,
    identificador: int,
) -> Solicitud:
    exigir(actor.rol, "atender_solicitudes_propias")
    solicitud = await _cargar(sesion, identificador)
    if solicitud is None:
        raise ErrorValidacionSolicitud("La solicitud no existe.")
    if not _puede_atender(actor, solicitud):
        raise ErrorConflictoSolicitud("Solo puedes atender solicitudes de tus publicaciones.")
    return solicitud


async def tomar_solicitud(
    sesion: AsyncSession,
    actor: Usuario,
    identificador: int,
) -> Solicitud:
    """Marca una solicitud recibida como en revisión."""
    solicitud = await _cargar_atendible(sesion, actor, identificador)
    if solicitud.estado != "recibida":
        raise ErrorConflictoSolicitud("Solo se pueden tomar solicitudes recibidas.")
    await _cambiar_estado(
        sesion,
        solicitud,
        "en_revision",
        actor,
        "Tomada por el prestador",
    )
    avisos.encolar(
        sesion,
        usuario_id=solicitud.usuario_id,
        texto=(
            "🔎 <b>Tu solicitud está en revisión</b>\n\n"
            f"Radicado: <b>{html.escape(solicitud.radicado)}</b>\n"
            f"Publicación: <b>{_nombre(solicitud.publicacion.nombre)}</b>\n\n"
            "El prestador la está revisando."
        ),
        solicitud=solicitud,
        rol_destino="visitante",
    )
    await sesion.flush()
    return await _cargar(sesion, identificador) or solicitud


async def responder_solicitud(
    sesion: AsyncSession,
    actor: Usuario,
    identificador: int,
    aceptar: bool,
    motivo: str | None = None,
) -> Solicitud:
    """Acepta o rechaza una solicitud de reserva en revisión."""
    if not aceptar:
        return await rechazar_solicitud(sesion, actor, identificador, motivo)
    solicitud = await _cargar_atendible(sesion, actor, identificador)
    if solicitud.tipo != "reserva":
        raise ErrorConflictoSolicitud("Las solicitudes de información se responden con un texto.")
    if solicitud.estado != "en_revision":
        raise ErrorConflictoSolicitud("Solo se responden solicitudes en revisión.")
    await _cambiar_estado(
        sesion,
        solicitud,
        "aceptada",
        actor,
        "Aceptada por el prestador",
    )
    avisos.encolar(
        sesion,
        usuario_id=solicitud.usuario_id,
        texto=(
            "🎉 <b>Tu solicitud fue aceptada</b>\n\n"
            f"Radicado: <b>{html.escape(solicitud.radicado)}</b>\n"
            f"Publicación: <b>{_nombre(solicitud.publicacion.nombre)}</b>\n\n"
            "El prestador se pondrá en contacto contigo."
        ),
        solicitud=solicitud,
        rol_destino="visitante",
    )
    await sesion.flush()
    return await _cargar(sesion, identificador) or solicitud


async def rechazar_solicitud(
    sesion: AsyncSession,
    actor: Usuario,
    identificador: int,
    motivo: str | None = None,
) -> Solicitud:
    """Rechaza una solicitud abierta; el motivo es obligatorio."""
    solicitud = await _cargar_atendible(sesion, actor, identificador)
    if solicitud.estado not in ESTADOS_ABIERTOS:
        raise ErrorConflictoSolicitud("Solo se rechazan solicitudes abiertas.")
    limpio = _validar_motivo(motivo, obligatorio=True)
    if solicitud.estado == "recibida":
        await _cambiar_estado(
            sesion,
            solicitud,
            "en_revision",
            actor,
            "Tomada para revisión",
        )
    await _cambiar_estado(sesion, solicitud, "rechazada", actor, limpio)
    avisos.encolar(
        sesion,
        usuario_id=solicitud.usuario_id,
        texto=(
            "❌ <b>Tu solicitud fue rechazada</b>\n\n"
            f"Radicado: <b>{html.escape(solicitud.radicado)}</b>\n"
            f"Publicación: <b>{_nombre(solicitud.publicacion.nombre)}</b>\n"
            f"Motivo: {_nombre(limpio)}\n\n"
            "Puedes buscar otras opciones en el catálogo."
        ),
        solicitud=solicitud,
        rol_destino="visitante",
    )
    await sesion.flush()
    return await _cargar(sesion, identificador) or solicitud


async def responder_informacion(
    sesion: AsyncSession,
    actor: Usuario,
    identificador: int,
    respuesta: str,
) -> Solicitud:
    """Responde una solicitud de información con el texto del prestador."""
    solicitud = await _cargar_atendible(sesion, actor, identificador)
    if solicitud.tipo != "informacion":
        raise ErrorConflictoSolicitud(
            "Las reservas se aceptan o rechazan, no se responden con un texto."
        )
    if solicitud.estado not in ESTADOS_ABIERTOS:
        raise ErrorConflictoSolicitud("Solo se responden solicitudes abiertas.")
    limpia = _limpio(respuesta)
    if len(limpia) < LARGO_MINIMO_OBSERVACION:
        raise ErrorValidacionSolicitud(
            f"La respuesta debe tener al menos {LARGO_MINIMO_OBSERVACION} caracteres."
        )
    if len(limpia) > LARGO_MAXIMO_OBSERVACION:
        raise ErrorValidacionSolicitud(
            f"La respuesta no puede superar {LARGO_MAXIMO_OBSERVACION} caracteres."
        )
    if solicitud.estado == "recibida":
        await _cambiar_estado(
            sesion,
            solicitud,
            "en_revision",
            actor,
            "Tomada para responder",
        )
    solicitud.respuesta = limpia
    await _cambiar_estado(
        sesion,
        solicitud,
        "respondida",
        actor,
        "Respuesta enviada al visitante",
    )
    avisos.encolar(
        sesion,
        usuario_id=solicitud.usuario_id,
        texto=(
            "✉️ <b>Respuesta a tu solicitud</b>\n\n"
            f"Radicado: <b>{html.escape(solicitud.radicado)}</b>\n"
            f"Publicación: <b>{_nombre(solicitud.publicacion.nombre)}</b>\n\n"
            f"{html.escape(limpia)}"
        ),
        solicitud=solicitud,
        rol_destino="visitante",
    )
    await sesion.flush()
    return await _cargar(sesion, identificador) or solicitud


async def cancelar_solicitud(
    sesion: AsyncSession,
    actor: Usuario,
    identificador: int,
    motivo: str | None = None,
) -> Solicitud:
    """Cancela una solicitud propia que aún no fue aceptada."""
    solicitud = await _cargar(sesion, identificador)
    if solicitud is None:
        raise ErrorValidacionSolicitud("La solicitud no existe.")
    if not _es_solicitante(actor, solicitud):
        raise ErrorConflictoSolicitud("Solo puedes cancelar tus propias solicitudes.")
    if solicitud.estado not in ESTADOS_ABIERTOS:
        raise ErrorConflictoSolicitud(
            "Solo se pueden cancelar solicitudes recibidas o en revisión."
        )
    limpio = _validar_motivo(motivo, obligatorio=False)
    await _cambiar_estado(
        sesion,
        solicitud,
        "cancelada",
        actor,
        limpio or "Cancelada por el visitante",
    )
    prestador = solicitud.publicacion.prestador
    if prestador is not None and prestador.usuario is not None:
        avisos.encolar(
            sesion,
            usuario_id=prestador.usuario.identificador,
            texto=(
                "🚫 <b>Solicitud cancelada por el visitante</b>\n\n"
                f"Radicado: <b>{html.escape(solicitud.radicado)}</b>\n"
                f"Publicación: <b>{_nombre(solicitud.publicacion.nombre)}</b>"
            ),
            solicitud=solicitud,
            rol_destino="prestador",
        )
    await sesion.flush()
    return await _cargar(sesion, identificador) or solicitud


async def moderar_solicitud(
    sesion: AsyncSession,
    actor: Usuario,
    identificador: int,
    aprobar: bool,
    motivo: str | None = None,
) -> Solicitud:
    """Confirma o revierte una autoaceptación. Solo el administrador."""
    exigir(actor.rol, "moderar_solicitudes")
    solicitud = await _cargar(sesion, identificador)
    if solicitud is None:
        raise ErrorValidacionSolicitud("La solicitud no existe.")
    if solicitud.tipo != "reserva" or solicitud.estado != "aceptada_auto":
        raise ErrorConflictoSolicitud("Solo se moderan reservas autoaceptadas.")
    limpio = _validar_motivo(motivo, obligatorio=not aprobar)
    nuevo = "aceptada" if aprobar else "anulada"
    await _cambiar_estado(
        sesion,
        solicitud,
        nuevo,
        actor,
        limpio or ("Autoaceptación confirmada por el administrador" if aprobar else None),
    )
    if aprobar:
        texto_visitante = (
            "✅ <b>Tu solicitud fue confirmada</b>\n\n"
            f"Radicado: <b>{html.escape(solicitud.radicado)}</b>\n"
            f"Publicación: <b>{_nombre(solicitud.publicacion.nombre)}</b>\n\n"
            "El prestador se pondrá en contacto contigo."
        )
    else:
        texto_visitante = (
            "⚠️ <b>Tu solicitud fue anulada</b>\n\n"
            f"Radicado: <b>{html.escape(solicitud.radicado)}</b>\n"
            f"Publicación: <b>{_nombre(solicitud.publicacion.nombre)}</b>\n"
            f"Motivo: {_nombre(limpio)}\n\n"
            "Puedes buscar otras opciones en el catálogo."
        )
    avisos.encolar(
        sesion,
        usuario_id=solicitud.usuario_id,
        texto=texto_visitante,
        solicitud=solicitud,
        rol_destino="visitante",
    )
    prestador = solicitud.publicacion.prestador
    if prestador is not None and prestador.usuario is not None:
        avisos.encolar(
            sesion,
            usuario_id=prestador.usuario.identificador,
            texto=(
                ("✅" if aprobar else "⚠️")
                + " <b>Moderación de una solicitud</b>\n\n"
                + f"Radicado: <b>{html.escape(solicitud.radicado)}</b>\n"
                + f"Publicación: <b>{_nombre(solicitud.publicacion.nombre)}</b>\n"
                + f"Resultado: {ETIQUETAS_ESTADO[nuevo]}"
            ),
            solicitud=solicitud,
            rol_destino="prestador",
        )
    await sesion.flush()
    return await _cargar(sesion, identificador) or solicitud


async def marcar_vencidas(
    sesion: AsyncSession,
    ahora: datetime | None = None,
) -> list[Solicitud]:
    """Pasa a vencida las solicitudes abiertas cuyo plazo ya expiró."""
    momento = _ahora(ahora)
    consulta = _consulta().where(
        Solicitud.tipo == "reserva",
        Solicitud.estado.in_(ESTADOS_ABIERTOS),
        Solicitud.vence_en.is_not(None),
        Solicitud.vence_en <= momento,
    )
    solicitudes = list((await sesion.scalars(consulta)).all())
    for solicitud in solicitudes:
        await _cambiar_estado(
            sesion,
            solicitud,
            "vencida",
            None,
            "Vencimiento automático: faltan menos de 48 horas",
        )
        avisos.encolar(
            sesion,
            usuario_id=solicitud.usuario_id,
            texto=(
                "⏰ <b>Tu solicitud venció</b>\n\n"
                f"Radicado: <b>{html.escape(solicitud.radicado)}</b>\n"
                f"Publicación: <b>{_nombre(solicitud.publicacion.nombre)}</b>\n\n"
                "El prestador no respondió antes del plazo de 48 horas."
            ),
            solicitud=solicitud,
            rol_destino="visitante",
        )
        prestador = solicitud.publicacion.prestador
        if prestador is not None and prestador.usuario is not None:
            avisos.encolar(
                sesion,
                usuario_id=prestador.usuario.identificador,
                texto=(
                    "⏰ <b>Solicitud vencida</b>\n\n"
                    f"Radicado: <b>{html.escape(solicitud.radicado)}</b>\n"
                    f"Publicación: <b>{_nombre(solicitud.publicacion.nombre)}</b>\n\n"
                    "No se respondió antes del plazo de 48 horas."
                ),
                solicitud=solicitud,
                rol_destino="prestador",
            )
    if solicitudes:
        await sesion.flush()
    return solicitudes


def _validar_estado(estado: str | None) -> str | None:
    if estado is None:
        return None
    if estado not in ESTADOS:
        raise ErrorValidacionSolicitud("El estado solicitado no existe.")
    return estado


async def listar_enviadas(
    sesion: AsyncSession,
    actor: Usuario,
    estado: str | None = None,
    limite: int = 50,
) -> list[Solicitud]:
    """Solicitudes enviadas por el actor."""
    filtro = _validar_estado(estado)
    consulta = (
        _consulta()
        .where(Solicitud.usuario_id == actor.identificador)
        .order_by(Solicitud.creado_en.desc(), Solicitud.identificador.desc())
        .limit(limite)
    )
    if filtro is not None:
        consulta = consulta.where(Solicitud.estado == filtro)
    return list((await sesion.scalars(consulta)).all())


async def bandeja_prestador(
    sesion: AsyncSession,
    actor: Usuario,
    estado: str | None = None,
    limite: int = 50,
) -> list[Solicitud]:
    """Solicitudes recibidas en las publicaciones del prestador."""
    exigir(actor.rol, "atender_solicitudes_propias")
    prestador = _prestador_de(actor)
    if prestador is None:
        raise ErrorConflictoSolicitud("Necesitas una cuenta de prestador para atender solicitudes.")
    if actor.rol != "administrador" and prestador.estado != "aprobado":
        raise ErrorConflictoSolicitud(
            "Tu cuenta de prestador debe estar aprobada para atender solicitudes."
        )
    filtro = _validar_estado(estado)
    consulta = (
        _consulta()
        .where(Solicitud.publicacion.has(Publicacion.prestador_id == prestador.identificador))
        .order_by(Solicitud.creado_en.desc(), Solicitud.identificador.desc())
        .limit(limite)
    )
    if filtro is not None:
        consulta = consulta.where(Solicitud.estado == filtro)
    return list((await sesion.scalars(consulta)).all())


async def listar_todas(
    sesion: AsyncSession,
    actor: Usuario,
    estado: str | None = None,
    municipio_id: int | None = None,
    desde: date | None = None,
    hasta: date | None = None,
    publicacion_id: int | None = None,
    limite: int = 100,
) -> list[Solicitud]:
    """Consulta administrativa con filtros de estado, municipio y fechas."""
    exigir(actor.rol, "consultar_todas_solicitudes")
    filtro = _validar_estado(estado)
    consulta = _consulta().order_by(
        Solicitud.creado_en.desc(),
        Solicitud.identificador.desc(),
    )
    if filtro is not None:
        consulta = consulta.where(Solicitud.estado == filtro)
    if municipio_id is not None:
        consulta = consulta.where(
            Solicitud.publicacion.has(Publicacion.municipio_id == municipio_id)
        )
    if publicacion_id is not None:
        consulta = consulta.where(Solicitud.publicacion_id == publicacion_id)
    if desde is not None:
        consulta = consulta.where(
            Solicitud.creado_en >= datetime.combine(desde, time.min, tzinfo=UTC)
        )
    if hasta is not None:
        consulta = consulta.where(
            Solicitud.creado_en <= datetime.combine(hasta, time.max, tzinfo=UTC)
        )
    return list((await sesion.scalars(consulta.limit(limite))).all())


async def contar_enviadas(sesion: AsyncSession, actor: Usuario) -> int:
    """Cantidad de solicitudes enviadas por el actor."""
    consulta = (
        select(func.count())
        .select_from(Solicitud)
        .where(Solicitud.usuario_id == actor.identificador)
    )
    return await sesion.scalar(consulta) or 0


async def contar_abiertas_prestador(sesion: AsyncSession, actor: Usuario) -> int:
    """Solicitudes abiertas en las publicaciones del prestador."""
    prestador = _prestador_de(actor)
    if prestador is None:
        return 0
    consulta = (
        select(func.count())
        .select_from(Solicitud)
        .where(
            Solicitud.estado.in_(ESTADOS_ABIERTOS),
            Solicitud.publicacion.has(Publicacion.prestador_id == prestador.identificador),
        )
    )
    return await sesion.scalar(consulta) or 0


async def contar_autoaceptadas(sesion: AsyncSession, actor: Usuario) -> int:
    """Solicitudes pendientes de moderación; solo el administrador."""
    exigir(actor.rol, "moderar_solicitudes")
    consulta = (
        select(func.count()).select_from(Solicitud).where(Solicitud.estado == "aceptada_auto")
    )
    return await sesion.scalar(consulta) or 0


async def obtener_solicitud(
    sesion: AsyncSession,
    actor: Usuario,
    identificador: int,
) -> Solicitud:
    """Solicitud concreta si el actor es solicitante, prestador o administrador."""
    solicitud = await _cargar(sesion, identificador)
    if solicitud is None:
        raise ErrorValidacionSolicitud("La solicitud no existe.")
    if (
        actor.rol != "administrador"
        and not _es_solicitante(actor, solicitud)
        and not _es_prestador_de(actor, solicitud)
    ):
        raise ErrorConflictoSolicitud("No tienes acceso a esta solicitud.")
    return solicitud


def _puede_cancelar(actor: Usuario, solicitud: Solicitud) -> bool:
    return _es_solicitante(actor, solicitud) and solicitud.estado in ESTADOS_ABIERTOS


def _puede_tomar(actor: Usuario, solicitud: Solicitud) -> bool:
    return _puede_atender(actor, solicitud) and solicitud.estado == "recibida"


def _puede_responder(actor: Usuario, solicitud: Solicitud) -> bool:
    if not _puede_atender(actor, solicitud):
        return False
    if solicitud.tipo == "informacion":
        return solicitud.estado in ESTADOS_ABIERTOS
    return solicitud.estado == "en_revision"


def _puede_moderar(actor: Usuario, solicitud: Solicitud) -> bool:
    return actor.rol == "administrador" and solicitud.estado == "aceptada_auto"


def resumir_solicitud(solicitud: Solicitud, actor: Usuario) -> SolicitudResumen:
    """Convierte una solicitud en su contrato de bandeja."""
    publicacion = solicitud.publicacion
    prestador = publicacion.prestador
    return SolicitudResumen(
        identificador=solicitud.identificador,
        radicado=solicitud.radicado,
        tipo=solicitud.tipo,
        estado=solicitud.estado,
        publicacion_id=publicacion.identificador,
        publicacion=publicacion.nombre,
        publicacion_tipo=publicacion.tipo,
        municipio_id=publicacion.municipio_id,
        municipio=publicacion.municipio.nombre,
        prestador_id=publicacion.prestador_id,
        prestador=prestador.nombre_negocio if prestador is not None else None,
        solicitante_id=solicitud.usuario_id,
        solicitante=solicitud.usuario.nombre if solicitud.usuario is not None else None,
        fecha_deseada=solicitud.fecha_deseada,
        cantidad_personas=solicitud.cantidad_personas,
        observaciones=solicitud.observaciones,
        respuesta=solicitud.respuesta,
        vence_en=solicitud.vence_en,
        motivo=solicitud.motivo,
        creado_en=solicitud.creado_en,
        actualizado_en=solicitud.actualizado_en,
        puede_cancelar=_puede_cancelar(actor, solicitud),
        puede_tomar=_puede_tomar(actor, solicitud),
        puede_responder=_puede_responder(actor, solicitud),
        puede_moderar=_puede_moderar(actor, solicitud),
    )


def detalle_solicitud(solicitud: Solicitud, actor: Usuario) -> SolicitudDetalle:
    """Ficha completa con el historial de estados."""
    resumen = resumir_solicitud(solicitud, actor)
    return SolicitudDetalle(
        **resumen.model_dump(),
        historial=[
            HistorialSolicitud(
                estado_anterior=entrada.estado_anterior,
                estado_nuevo=entrada.estado_nuevo,
                motivo=entrada.motivo,
                responsable=(
                    entrada.responsable.nombre if entrada.responsable is not None else None
                ),
                creado_en=entrada.creado_en,
            )
            for entrada in solicitud.historial
        ],
    )
