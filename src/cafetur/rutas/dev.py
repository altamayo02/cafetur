"""Rutas auxiliares para probar las mini aplicaciones en desarrollo."""

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel

from ..servicios.sesion import crear_datos_inicio

router = APIRouter(prefix="/api/v1/dev", tags=["desarrollo"])


class InitDataDemo(BaseModel):
    """Datos firmados para abrir una mini aplicación desde el navegador."""

    init_data: str


@router.get("/init-data", response_model=InitDataDemo)
async def init_data_demo(request: Request) -> InitDataDemo:
    """Firma una sesión del administrador solo en desarrollo.

    Permite probar el formulario largo sin abrir Telegram. En producción la
    ruta no existe.
    """
    config = request.app.state.configuracion
    if (
        not config.es_desarrollo
        or not config.permitir_init_data_dev
        or not config.token_telegram_configurado
        or not config.identificador_administrador
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ruta no disponible.",
        )
    return InitDataDemo(
        init_data=crear_datos_inicio(
            config.identificador_administrador,
            "Administrador de desarrollo",
            config.token_telegram,
        )
    )
