"""Identidad de Telegram, cuentas de prestador y propiedad de recursos."""

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..esquemas.identidad import (
    CuentaDetalle,
    PrestadorResumen,
    UsuarioResumen,
)
from ..modelos import Municipio, Prestador, Usuario
from ..permisos import CAPACIDADES, exigir
from ..utilidades.texto import normalizar_texto

LARGO_MINIMO_NEGOCIO = 3
LARGO_MAXIMO_NEGOCIO = 160
LARGO_MINIMO_MOTIVO = 5
LARGO_MAXIMO_MOTIVO = 300


class ErrorIdentidad(Exception):
    """Error de negocio con un mensaje apto para mostrarle al usuario."""


class ErrorValidacion(ErrorIdentidad):
    """Los datos enviados no cumplen una regla de negocio."""


class ErrorConflicto(ErrorIdentidad):
    """La operación choca con el estado actual de la cuenta."""


def _limpio(valor: str | None) -> str:
    """Recorta y colapsa los espacios de un texto."""
    return " ".join((valor or "").split())


def capacidades_de(rol: str) -> list[str]:
    """Capacidades del rol, en el orden en que están declaradas."""
    return [capacidad for capacidad in CAPACIDADES if rol in CAPACIDADES[capacidad]]


def resumir_usuario(usuario: Usuario) -> UsuarioResumen:
    """Convierte un usuario en su contrato de respuesta."""
    return UsuarioResumen(
        identificador=usuario.identificador,
        identificador_telegram=usuario.identificador_telegram,
        nombre=usuario.nombre,
        rol=usuario.rol,
        estado=usuario.estado,
    )


def resumir_prestador(prestador: Prestador) -> PrestadorResumen:
    """Convierte una cuenta de prestador en su contrato de respuesta."""
    return PrestadorResumen(
        identificador=prestador.identificador,
        nombre_negocio=prestador.nombre_negocio,
        municipio_id=prestador.municipio_id,
        municipio=prestador.municipio.nombre,
        estado=prestador.estado,
        confianza=prestador.confianza,
        motivo_rechazo=prestador.motivo_rechazo,
        creado_en=prestador.creado_en,
    )


def resumir_cuenta(usuario: Usuario) -> CuentaDetalle:
    """Cuenta del actor con sus capacidades efectivas."""
    return CuentaDetalle(
        usuario=resumir_usuario(usuario),
        prestador=resumir_prestador(usuario.prestador) if usuario.prestador else None,
        capacidades=capacidades_de(usuario.rol),
    )


async def resolver_usuario(
    sesion: AsyncSession,
    identificador_telegram: int,
    nombre: str | None = None,
    identificador_administrador: int = 0,
) -> Usuario:
    """Busca o crea el usuario de Telegram y actualiza su nombre y rol."""
    consulta = (
        select(Usuario)
        .options(selectinload(Usuario.prestador).selectinload(Prestador.municipio))
        .where(Usuario.identificador_telegram == identificador_telegram)
    )
    usuario = await sesion.scalar(consulta)
    es_administrador = identificador_administrador > 0 and (
        identificador_telegram == identificador_administrador
    )

    if usuario is None:
        usuario = Usuario(
            identificador_telegram=identificador_telegram,
            nombre=_limpio(nombre)[:120] or None,
            rol="administrador" if es_administrador else "visitante",
            estado="activo",
        )
        sesion.add(usuario)
        await sesion.flush()
        return await sesion.scalar(consulta) or usuario

    if nombre:
        limpio = _limpio(nombre)[:120]
        if limpio and limpio != usuario.nombre:
            usuario.nombre = limpio
    if es_administrador and usuario.rol != "administrador":
        usuario.rol = "administrador"
    return usuario


async def listar_municipios_activos(sesion: AsyncSession) -> list[Municipio]:
    """Municipios donde se puede registrar un negocio."""
    consulta = select(Municipio).where(Municipio.activo.is_(True)).order_by(Municipio.nombre)
    return list((await sesion.scalars(consulta)).all())


async def _prestador_de(sesion: AsyncSession, usuario_id: int) -> Prestador | None:
    consulta = (
        select(Prestador)
        .options(selectinload(Prestador.usuario), selectinload(Prestador.municipio))
        .where(Prestador.usuario_id == usuario_id)
    )
    return await sesion.scalar(consulta)


async def _hay_duplicado(
    sesion: AsyncSession,
    municipio_id: int,
    nombre_normalizado: str,
    excluir_id: int | None = None,
) -> bool:
    consulta = select(Prestador.identificador).where(
        Prestador.municipio_id == municipio_id,
        Prestador.nombre_negocio_normalizado == nombre_normalizado,
    )
    if excluir_id is not None:
        consulta = consulta.where(Prestador.identificador != excluir_id)
    return await sesion.scalar(consulta) is not None


async def solicitar_cuenta(
    sesion: AsyncSession,
    actor: Usuario,
    municipio_id: int,
    nombre_negocio: str,
) -> Prestador:
    """Crea o reenvía la solicitud de cuenta de prestador."""
    if actor.estado != "activo":
        raise ErrorConflicto("Tu cuenta está inactiva. Contacta al administrador.")

    nombre = _limpio(nombre_negocio)
    if len(nombre) < LARGO_MINIMO_NEGOCIO:
        raise ErrorValidacion(
            f"El nombre del negocio debe tener al menos {LARGO_MINIMO_NEGOCIO} caracteres."
        )
    if len(nombre) > LARGO_MAXIMO_NEGOCIO:
        raise ErrorValidacion(
            f"El nombre del negocio no puede superar {LARGO_MAXIMO_NEGOCIO} caracteres."
        )

    municipio = await sesion.get(Municipio, municipio_id)
    if municipio is None or not municipio.activo:
        raise ErrorValidacion("El municipio elegido no está disponible.")

    normalizado = normalizar_texto(nombre)
    existente = await _prestador_de(sesion, actor.identificador)

    if existente is not None and existente.estado == "aprobado":
        raise ErrorConflicto("Tu cuenta de prestador ya está aprobada.")
    if existente is not None and existente.estado == "pendiente":
        raise ErrorConflicto("Tu solicitud ya está en revisión.")

    exigir(actor.rol, "solicitar_cuenta_prestador")

    if await _hay_duplicado(
        sesion,
        municipio_id,
        normalizado,
        existente.identificador if existente else None,
    ):
        raise ErrorConflicto("Ya existe un negocio con ese nombre en el municipio.")

    try:
        if existente is not None:
            existente.municipio = municipio
            existente.nombre_negocio = nombre
            existente.nombre_negocio_normalizado = normalizado
            existente.estado = "pendiente"
            existente.motivo_rechazo = None
            await sesion.flush()
            return existente

        prestador = Prestador(
            usuario=actor,
            municipio=municipio,
            nombre_negocio=nombre,
            nombre_negocio_normalizado=normalizado,
            estado="pendiente",
            confianza=False,
        )
        sesion.add(prestador)
        await sesion.flush()
    except IntegrityError as error:
        raise ErrorConflicto("Ya existe un negocio con ese nombre en el municipio.") from error
    return prestador


async def listar_pendientes(sesion: AsyncSession, actor: Usuario) -> list[Prestador]:
    """Solicitudes pendientes, solo para el administrador."""
    exigir(actor.rol, "aprobar_prestadores")
    consulta = (
        select(Prestador)
        .options(selectinload(Prestador.usuario), selectinload(Prestador.municipio))
        .where(Prestador.estado == "pendiente")
        .order_by(Prestador.creado_en, Prestador.identificador)
    )
    return list((await sesion.scalars(consulta)).all())


async def contar_pendientes(sesion: AsyncSession, actor: Usuario) -> int:
    """Cantidad de solicitudes pendientes, solo para el administrador."""
    exigir(actor.rol, "aprobar_prestadores")
    consulta = select(func.count()).select_from(Prestador).where(Prestador.estado == "pendiente")
    return await sesion.scalar(consulta) or 0


async def _prestador_pendiente(sesion: AsyncSession, prestador_id: int) -> Prestador:
    consulta = (
        select(Prestador)
        .options(selectinload(Prestador.usuario), selectinload(Prestador.municipio))
        .where(Prestador.identificador == prestador_id)
    )
    prestador = await sesion.scalar(consulta)
    if prestador is None:
        raise ErrorValidacion("La solicitud no existe.")
    if prestador.estado != "pendiente":
        raise ErrorConflicto("Solo se pueden revisar solicitudes pendientes.")
    return prestador


async def obtener_solicitud(sesion: AsyncSession, prestador_id: int, actor: Usuario) -> Prestador:
    """Devuelve una solicitud pendiente concreta, solo para el administrador."""
    exigir(actor.rol, "aprobar_prestadores")
    return await _prestador_pendiente(sesion, prestador_id)


async def aprobar_prestador(sesion: AsyncSession, prestador_id: int, actor: Usuario) -> Prestador:
    """Aprueba una cuenta pendiente y le otorga el rol de prestador."""
    exigir(actor.rol, "aprobar_prestadores")
    prestador = await _prestador_pendiente(sesion, prestador_id)
    prestador.estado = "aprobado"
    prestador.motivo_rechazo = None
    if prestador.usuario.rol == "visitante":
        prestador.usuario.rol = "prestador"
    await sesion.flush()
    return prestador


async def rechazar_prestador(
    sesion: AsyncSession, prestador_id: int, motivo: str, actor: Usuario
) -> Prestador:
    """Rechaza una cuenta pendiente y guarda el motivo."""
    exigir(actor.rol, "aprobar_prestadores")
    limpio = _limpio(motivo)
    if len(limpio) < LARGO_MINIMO_MOTIVO:
        raise ErrorValidacion(f"El motivo debe tener al menos {LARGO_MINIMO_MOTIVO} caracteres.")
    prestador = await _prestador_pendiente(sesion, prestador_id)
    prestador.estado = "rechazado"
    prestador.motivo_rechazo = limpio[:LARGO_MAXIMO_MOTIVO]
    await sesion.flush()
    return prestador
