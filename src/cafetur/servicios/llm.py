"""Adaptadores de proveedores de modelos de lenguaje compatibles con OpenAI."""

from __future__ import annotations

from typing import Any, Protocol

import httpx


class ErrorProveedor(Exception):
    """El proveedor no pudo completar la solicitud."""


class ProveedorLLM(Protocol):
    """Contrato mínimo de un proveedor de modelos."""

    nombre: str
    modelo: str

    async def completar(
        self,
        mensajes: list[dict[str, Any]],
        herramientas: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Devuelve el mensaje del asistente, posiblemente con llamadas a herramientas."""
        ...


class ProveedorOpenAICompatible:
    """Cliente para Gemini o Groq a través de su API compatible con OpenAI."""

    def __init__(
        self,
        nombre: str,
        modelo: str,
        url_base: str,
        clave: str,
        timeout: float = 10.0,
        max_tokens: int = 400,
        transporte: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.nombre = nombre
        self.modelo = modelo
        self.url_base = url_base.rstrip("/")
        self.clave = clave
        self.timeout = timeout
        self.max_tokens = max_tokens
        self.transporte = transporte

    async def completar(
        self,
        mensajes: list[dict[str, Any]],
        herramientas: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Envía la conversación al proveedor y devuelve el mensaje elegido."""
        if not self.clave:
            raise ErrorProveedor(f"{self.nombre}: falta la clave del proveedor.")

        datos: dict[str, Any] = {
            "model": self.modelo,
            "messages": mensajes,
            "temperature": 0.2,
            "max_tokens": self.max_tokens,
        }
        if herramientas:
            datos["tools"] = herramientas
            datos["tool_choice"] = "auto"

        url = f"{self.url_base}/chat/completions"
        cabeceras = {
            "Authorization": f"Bearer {self.clave}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(self.timeout),
                transport=self.transporte,
            ) as cliente:
                respuesta = await cliente.post(url, headers=cabeceras, json=datos)
        except httpx.TimeoutException as error:
            raise ErrorProveedor(f"{self.nombre}: tiempo de espera agotado.") from error
        except httpx.HTTPError as error:
            raise ErrorProveedor(f"{self.nombre}: error de red: {error}") from error

        if respuesta.status_code >= 400:
            detalle = respuesta.text.strip()[:300]
            raise ErrorProveedor(f"{self.nombre}: HTTP {respuesta.status_code}: {detalle}")

        try:
            cuerpo = respuesta.json()
            mensaje = cuerpo["choices"][0]["message"]
        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise ErrorProveedor(f"{self.nombre}: respuesta inesperada del proveedor.") from error

        if not isinstance(mensaje, dict):
            raise ErrorProveedor(f"{self.nombre}: respuesta inesperada del proveedor.")
        return mensaje
