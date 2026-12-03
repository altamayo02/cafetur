"""Ruta que recibe las actualizaciones del robot de Telegram."""

import logging

from aiogram.types import Update
from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse

router = APIRouter(tags=["telegram"])
registro = logging.getLogger(__name__)


@router.post("/telegram/webhook")
async def recibir_actualizacion(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(
        default=None, alias="X-Telegram-Bot-Api-Secret-Token"
    ),
):
    """Recibe una actualización de Telegram y la entrega al despachador."""
    config = request.app.state.configuracion
    robot = getattr(request.app.state, "robot", None)
    despachador = getattr(request.app.state, "despachador", None)

    if robot is None or despachador is None:
        return JSONResponse(
            status_code=503,
            content={"detalle": "El robot no está configurado."},
        )

    if config.secreto_webhook and x_telegram_bot_api_secret_token != config.secreto_webhook:
        registro.warning("Secreto de webhook inválido")
        return JSONResponse(
            status_code=403,
            content={"detalle": "Secreto de webhook inválido."},
        )

    try:
        datos = await request.json()
        actualizacion = Update.model_validate(datos)
    except ValueError:
        registro.warning("Actualización de Telegram inválida")
        return JSONResponse(
            status_code=400,
            content={"detalle": "Actualización inválida."},
        )

    await despachador.feed_webhook_update(robot, actualizacion)
    return {"ok": True}
