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
    rol_destino: str | None = None,
) -> AvisoSalida:
    """Agrega un aviso a la bandeja dentro de la transacción en curso."""
    aviso = AvisoSalida(
        usuario_id=usuario_id,
        solicitud_id=solicitud.identificador if solicitud is not None else None,
        texto=texto,
        rol_destino=rol_destino,
        estado="pendiente",
        intentos=0,
    )
    sesion.add(aviso)
    return aviso


def _aplica(
    aviso: AvisoSalida,
    omitir_telegram_id: int | None,
    roles_por_telegram: dict[int, str] | None,
) -> bool:
    """Indica si un aviso puede entregarse con el rol simulado actual."""
    destinatario = aviso.usuario.identificador_telegram if aviso.usuario else 0
    if omitir_telegram_id is not None and destinatario == omitir_telegram_id:
        return False
    if roles_por_telegram and aviso.rol_destino is not None:
        rol_actual = roles_por_telegram.get(destinatario)
        if rol_actual is not None and rol_actual != aviso.rol_destino:
            return False
    return True


async def pendientes(
    sesion: AsyncSession,
    limite: int = 50,
    omitir_telegram_id: int | None = None,
    roles_por_telegram: dict[int, str] | None = None,
) -> list[AvisoSalida]:
    """Avisos pendientes en orden de llegada, con su destinatario cargado.

    Los avisos que no corresponden al rol simulado se omiten y quedan
    pendientes para cuando el destinatario cambie de rol.
    """
    consulta = (
        select(AvisoSalida)
        .where(AvisoSalida.estado == "pendiente")
        .options(selectinload(AvisoSalida.usuario))
        .order_by(AvisoSalida.identificador)
        .limit(limite)
    )
    avisos = list((await sesion.scalars(consulta)).all())
    return [aviso for aviso in avisos if _aplica(aviso, omitir_telegram_id, roles_por_telegram)]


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
    omitir_telegram_id: int | None = None,
    roles_por_telegram: dict[int, str] | None = None,
) -> tuple[int, int]:
    """Envía los avisos pendientes con el enviador recibido.

    Devuelve la cantidad de avisos entregados y fallidos. No hace commit: el
    llamador decide cuándo confirmar la transacción. Los avisos omitidos por
    rol o por destinatario permanecen pendientes.
    """
    enviados = 0
    fallidos = 0
    for aviso in await pendientes(
        sesion,
        limite,
        omitir_telegram_id=omitir_telegram_id,
        roles_por_telegram=roles_por_telegram,
    ):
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
