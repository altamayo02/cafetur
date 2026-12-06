# Cafetur — Guía de inicio

## 1. Qué necesitas

- **Python 3.12 o superior.**
- Un **token de robot de Telegram** si vas a probar el robot.
- Opcional: Docker y Docker Compose para PostgreSQL.
- Opcional: claves de Gemini y Groq para el asistente conversacional.
- Opcional: `cloudflared` para probar las Mini Apps nativas con HTTPS.

No necesitas Node.js para ejecutar el proyecto: las Mini Apps son HTML, CSS y JavaScript estáticos.

## 2. Instalación local

### Windows PowerShell

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[pruebas,desarrollo]"
Copy-Item .env.example .env
```

### macOS o Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[pruebas,desarrollo]"
cp .env.example .env
```

Por defecto se usa SQLite (`cafetur.db`), así que no hace falta PostgreSQL para desarrollo.

## 3. Configuración mínima de `.env`

```text
CAFETUR_ENTORNO=desarrollo
CAFETUR_TOKEN_TELEGRAM=123456:ABC...
CAFETUR_IDENTIFICADOR_ADMINISTRADOR=123456789
```

- **Token:** lo entrega BotFather.
- **Administrador:** se obtiene con `/cuenta` una vez que el robot esté en marcha.
- Si el identificador queda en `0`, no hay administrador: no se aprueban cuentas, publicaciones ni reportes.

### Variables opcionales

| Variable | Uso |
|---|---|
| `CAFETUR_BASE_DATOS` | SQLite local o PostgreSQL. |
| `CAFETUR_URL_PUBLICA` | URL pública para webhook y Mini Apps. |
| `CAFETUR_SECRETO_WEBHOOK` | Secreto del webhook en producción. |
| `CAFETUR_PERMITIR_INIT_DATA_DEV` | Identidad de desarrollo para el navegador. |
| `CAFETUR_DIRECTORIO_MEDIOS` | Carpeta de imágenes. |
| `CAFETUR_DIRECTORIO_RESPALDOS` | Carpeta de respaldos. |
| `CAFETUR_ZONA_HORARIA` | Zona para reservas y reportes. |
| `CAFETUR_ROL_VISIBLE` | Rol simulado del administrador en desarrollo. |
| `CAFETUR_LLM_CLAVE_PRINCIPAL` | Clave de Gemini. |
| `CAFETUR_LLM_CLAVE_RESPALDO` | Clave de Groq. |

## 4. Base de datos y datos de demostración

```powershell
.venv\Scripts\alembic upgrade head
.venv\Scripts\python -m cafetur.semilla
```

El sembrador crea 13 publicaciones y dos cuentas de demostración. Las cuentas usan los identificadores fijos `900000001` y `900000002`, que **no son cuentas reales de Telegram**. Sirven para que el administrador vea solicitudes pendientes, pero no para iniciar sesión como ese prestador.

Para probar el flujo de prestador con una cuenta real:

1. Usa `/prestador` con tu Telegram.
2. Aprueba la cuenta desde el administrador.
3. Publica y envía a validación.

## 5. Ejecutar el proyecto

Necesitas tres procesos:

```powershell
.venv\Scripts\uvicorn cafetur.servidor:app --reload
.venv\Scripts\cafetur-robot
.venv\Scripts\cafetur-trabajador
```

```mermaid
flowchart LR
    U[Usuario] --> R[Robot]
    R --> S[Servidor]
    S --> DB[(Base de datos)]
    T[Trabajador] --> DB
    T --> TG[Telegram]
```

- Ejecuta **una sola instancia** del robot de sondeo. Telegram rechaza dos conexiones con el mismo token.
- El trabajador procesa vencimientos y avisos; sin él, las reservas no vencen y los avisos quedan pendientes.

Verifica:

```powershell
Invoke-WebRequest http://localhost:8000/salud
```

Debe responder `{"estado":"ok","base_datos":"ok"}`.

## 6. Telegram

1. Crea el robot con BotFather y copia el token en `.env`.
2. Inicia el robot y envía `/cuenta`.
3. Copia tu identificador de Telegram en `CAFETUR_IDENTIFICADOR_ADMINISTRADOR`.
4. Reinicia el robot.
5. Prueba `/inicio`, `/destinos`, `/agenda` y `/ayuda`.

Si no ves los comandos de administrador:

- Confirma el identificador.
- Reinicia el robot.
- Abre `/inicio` o `/cuenta` para republicar el menú.

## 7. Mini Apps y HTTPS

En el navegador puedes abrir `http://localhost:8000/mini/`.

Dentro de Telegram, las Mini Apps nativas requieren **HTTPS**:

```powershell
cloudflared tunnel --url http://localhost:8000
```

Copia la URL HTTPS en `.env`:

```text
CAFETUR_URL_PUBLICA=https://tu-subdominio.trycloudflare.com
CAFETUR_PERMITIR_INIT_DATA_DEV=false
```

Reinicia uvicorn y el robot.

- La URL del túnel cambia si se reinicia.
- Mientras el túnel esté expuesto, `CAFETUR_PERMITIR_INIT_DATA_DEV` debe quedar en `false`.
- Con una URL HTTP válida, Telegram muestra enlaces externos; con `localhost` omite los botones.

## 8. Asistente conversacional

El asistente no tiene bandera de activación: está activo si existe al menos una clave.

```text
CAFETUR_LLM_CLAVE_PRINCIPAL=...
CAFETUR_LLM_CLAVE_RESPALDO=...
```

- **Gemini** es el proveedor principal; **Groq** el respaldo.
- Sin claves, el bot responde con el fallback de **Destinos** y **Agenda**.
- La capa gratuita de Gemini puede usar los prompts para mejorar sus productos; evita enviar datos personales.
- Los modelos pueden cambiar; revisa la consola del proveedor si una clave deja de funcionar.
- No existe `CAFETUR_LLM_ACTIVO`.

## 9. Docker

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Compose levanta PostgreSQL, la aplicación y el trabajador. **No levanta el robot** y **no ejecuta la semilla**.

Después de que la aplicación arranque:

```powershell
docker compose exec aplicacion python -m cafetur.semilla
```

Para el robot tienes dos caminos:

- **Webhook en producción:** configura `CAFETUR_URL_PUBLICA` con HTTPS y `CAFETUR_SECRETO_WEBHOOK`, y registra el webhook dentro del contenedor:

```powershell
docker compose exec aplicacion cafetur-webhook
```

- **Sondeo en el host:** ejecuta `cafetur-robot` apuntando a PostgreSQL en `localhost:5432`:

```text
CAFETUR_BASE_DATOS=postgresql+asyncpg://cafetur:cafetur@localhost:5432/cafetur
```

No ejecutes sondeo y webhook al mismo tiempo.

## 10. Pruebas y calidad

```powershell
.venv\Scripts\pytest
.venv\Scripts\ruff check src pruebas
.venv\Scripts\ruff format --check src pruebas
```

Las pruebas usan SQLite temporal y no llaman a Telegram ni a los proveedores de modelos.

## 11. Respaldos

```powershell
.venv\Scripts\cafetur-respaldo
```

En Docker:

```powershell
docker compose exec aplicacion cafetur-respaldo
```

El respaldo incluye la base, los medios y un manifiesto. En PostgreSQL requiere `pg_dump`; el contenedor lo incluye.

## 12. Qué funciona según la configuración

| Token | Claves LLM | Resultado |
|---|---|---|
| No | No | Servidor, API, panel y pruebas. Sin robot. |
| Sí | No | Robot completo y fallback del asistente. |
| Sí | Sí | Robot completo con asistente conversacional. |

## 13. Problemas comunes

| Síntoma | Causa probable |
|---|---|
| El robot no responde | Falta el token o hay dos instancias de sondeo. |
| No hay comandos de administrador | `CAFETUR_IDENTIFICADOR_ADMINISTRADOR` en `0` o robot sin reiniciar. |
| Las Mini Apps no abren en Telegram | `CAFETUR_URL_PUBLICA` es `localhost` o HTTP. |
| El mapa no carga | Sin internet o mosaicos bloqueados; se muestra el respaldo. |
| El asistente usa el fallback | Sin claves o proveedores agotados. |
| El servidor falla al arrancar | Faltan migraciones o el puerto 8000 está ocupado. |
| El sembrador no cambia el catálogo | Ya existían municipios; solo agrega cuentas si faltan. |
| Un cambio en `.env` no se aplica | Reinicia uvicorn y el robot; una variable del shell puede sobrescribir `.env`. |
| El respaldo falla en PostgreSQL | Falta `pg_dump` en el host. |

## 14. Lista de seguridad antes de compartir

- No subir `.env` ni claves al repositorio.
- En producción: `CAFETUR_ENTORNO=produccion`, HTTPS y `CAFETUR_SECRETO_WEBHOOK`.
- Con túnel: `CAFETUR_PERMITIR_INIT_DATA_DEV=false`.
- Revisar que `/docs`, `/redoc` y `/openapi.json` respondan `404` en producción.
- Programar respaldos y probar la restauración.
