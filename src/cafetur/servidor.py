"""Servidor de Cafetur con la interfaz de programación y el webhook del robot."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .base_datos import crear_fabrica_sesiones, crear_motor
from .configuracion import obtener_configuracion
from .registro import configurar_registro
from .robot.principal import crear_robot
from .rutas import catalogo, dev, identidad, publicaciones, reportes, salud, solicitudes, telegram

registro = logging.getLogger(__name__)


@asynccontextmanager
async def ciclo_vida(app: FastAPI):
    """Prepara la configuración, el motor de base de datos y el robot."""
    config = obtener_configuracion()
    configurar_registro(config.nivel_registro)
    app.state.configuracion = config

    motor = crear_motor(config)
    app.state.motor = motor
    app.state.fabrica_sesiones = crear_fabrica_sesiones(motor)

    registro.info("Cafetur iniciado en entorno %s", config.entorno)

    if config.token_telegram_configurado:
        robot, despachador = crear_robot(config, app.state.fabrica_sesiones)
        app.state.robot = robot
        app.state.despachador = despachador
        registro.info("Robot de Telegram configurado")

    try:
        yield
    finally:
        robot = getattr(app.state, "robot", None)
        if robot is not None:
            await robot.session.close()
        await motor.dispose()


def crear_aplicacion() -> FastAPI:
    """Crea la aplicación de FastAPI."""
    config = obtener_configuracion()
    directorio_medios = Path(config.directorio_medios)
    directorio_medios.mkdir(parents=True, exist_ok=True)
    directorio_miniapp = Path(config.directorio_miniapp)
    directorio_miniapp.mkdir(parents=True, exist_ok=True)

    aplicacion = FastAPI(
        title="Cafetur",
        description="Plataforma de promoción turística del Eje Cafetero.",
        version="0.1.0",
        lifespan=ciclo_vida,
        docs_url=None if config.es_produccion else "/docs",
        redoc_url=None if config.es_produccion else "/redoc",
        openapi_url=None if config.es_produccion else "/openapi.json",
    )

    @aplicacion.middleware("http")
    async def cabeceras_seguridad(request, call_next):
        respuesta = await call_next(request)
        respuesta.headers.setdefault("X-Content-Type-Options", "nosniff")
        respuesta.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        respuesta.headers.setdefault(
            "Permissions-Policy",
            "geolocation=(self), camera=(), microphone=()",
        )
        es_miniapp = request.url.path == "/mini" or request.url.path.startswith("/mini/")
        if es_miniapp:
            # Telegram Web/Desktop incrusta las mini apps en un iframe; solo se
            # permite el marco de Telegram, nunca el de terceros.
            respuesta.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; "
                "img-src 'self' https: data:; "
                "style-src 'self' 'unsafe-inline' https://unpkg.com; "
                "script-src 'self' https://telegram.org https://unpkg.com; "
                "connect-src 'self'; font-src 'self'; object-src 'none'; "
                "base-uri 'self'; form-action 'self'; "
                "frame-ancestors 'self' https://web.telegram.org https://*.telegram.org",
            )
        else:
            respuesta.headers.setdefault("X-Frame-Options", "DENY")
            respuesta.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; "
                "img-src 'self' https: data:; "
                "style-src 'self' 'unsafe-inline' https://unpkg.com; "
                "script-src 'self' https://telegram.org https://unpkg.com; "
                "connect-src 'self'; font-src 'self'; object-src 'none'; "
                "base-uri 'self'; form-action 'self'; frame-ancestors 'none'",
            )
        if config.es_produccion:
            respuesta.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        return respuesta

    aplicacion.mount(
        "/medios",
        StaticFiles(directory=directorio_medios),
        name="medios",
    )
    aplicacion.mount(
        "/mini",
        StaticFiles(directory=directorio_miniapp, html=True),
        name="miniapp",
    )
    aplicacion.include_router(salud.router)
    aplicacion.include_router(dev.router)
    aplicacion.include_router(publicaciones.router)
    aplicacion.include_router(catalogo.router)
    aplicacion.include_router(solicitudes.router)
    aplicacion.include_router(reportes.router)
    aplicacion.include_router(identidad.router)
    aplicacion.include_router(telegram.router)
    return aplicacion


app = crear_aplicacion()
