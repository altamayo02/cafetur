"""Bandeja de salida duradera para los avisos por Telegram."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..modelos import AvisoSalida, Solicitud

registro = logging.getLogger(__name__)

MAXIMO_INTENTOS = 5
Enviador = Callable[[int, str], Awaitable[bool]]


def encolar(
    sesion: AsyncSession,
    *,
    usuario_id: int,
    texto: str,
    solicitud: Solicitud | None = None,
) -> AvisoSalida:
    """Agrega un aviso a la bandeja dentro de la transacción en curso."""
    aviso = AvisoSalida(
        usuario_id=usuario_id,
        solicitud_id=solicitud.identificador if solicitud is not None else None,
        texto=texto,
        estado="pendiente",
        intentos=0,
    )
    sesion.add(aviso)
    return aviso


async def pendientes(sesion: AsyncSession, limite: int = 50) -> list[AvisoSalida]:
    """Avisos pendientes en orden de llegada, con su destinatario cargado."""
    consulta = (
        select(AvisoSalida)
        .where(AvisoSalida.estado == "pendiente")
        .options(selectinload(AvisoSalida.usuario))
        .order_by(AvisoSalida.identificador)
        .limit(limite)
    )
    return list((await sesion.scalars(consulta)).all())


def marcar_enviado(aviso: AvisoSalida, ahora: datetime | None = None) -> None:
    """Registra la entrega exitosa del aviso."""
    aviso.estado = "enviado"
    aviso.enviado_en = ahora or datetime.now(UTC)
    aviso.error = None


def marcar_fallido(aviso: AvisoSalida, error: str) -> None:
    """Cuenta un intento fallido y decide si se reintenta."""
    aviso.intentos += 1
    aviso.error = error[:300]
    aviso.estado = "pendiente" if aviso.intentos < MAXIMO_INTENTOS else "fallido"


async def despachar_pendientes(
    sesion: AsyncSession,
    enviar: Enviador,
    limite: int = 50,
) -> tuple[int, int]:
    """Envía los avisos pendientes con el enviador recibido.

    Devuelve la cantidad de avisos entregados y fallidos. No hace commit: el
    llamador decide cuándo confirmar la transacción.
    """
    enviados = 0
    fallidos = 0
    for aviso in await pendientes(sesion, limite):
        destinatario = aviso.usuario.identificador_telegram if aviso.usuario else 0
        try:
            entregado = await enviar(destinatario, aviso.texto)
        except Exception:  # pragma: no cover - el enviador real no lanza
            registro.exception("Error inesperado al enviar el aviso %s", aviso.identificador)
            entregado = False
        if entregado:
            marcar_enviado(aviso)
            enviados += 1
        else:
            marcar_fallido(aviso, "No se pudo entregar el aviso por Telegram.")
            fallidos += 1
    if enviados or fallidos:
        await sesion.flush()
    return enviados, fallidos
