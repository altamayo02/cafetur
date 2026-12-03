# Cafetur

Plataforma de promoción, consulta y descubrimiento de destinos, atractivos, establecimientos, rutas y eventos de Manizales y los municipios del Eje Cafetero, con Telegram como interfaz principal.

## Estado

Incremento 0 (cimientos): configuración, base de datos, migraciones, registro de eventos, servidor y robot que responde.

## Requisitos

- Python 3.12 o superior.
- Docker y Docker Compose (opcional, para PostgreSQL).
- Un token de robot de Telegram (opcional, para probar el robot).

## Instalación local

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[pruebas]"
Copy-Item .env.example .env
```

Por defecto se usa SQLite, así que no hace falta instalar PostgreSQL.

## Migraciones

```powershell
.venv\Scripts\alembic upgrade head
```

## Servidor

```powershell
.venv\Scripts\uvicorn cafetur.servidor:app --reload
```

- `GET /` — información del servicio.
- `GET /salud` — estado del servicio y de la base de datos.

## Robot de Telegram

1. Copia `.env.example` a `.env` y completa `CAFETUR_TOKEN_TELEGRAM`.
2. En desarrollo, recibe actualizaciones por sondeo:

```powershell
.venv\Scripts\cafetur-robot
```

Para producción con webhook, define `CAFETUR_SECRETO_WEBHOOK` y `CAFETUR_URL_PUBLICA`, inicia el servidor y registra el webhook:

```powershell
.venv\Scripts\cafetur-webhook
```

## Pruebas

```powershell
.venv\Scripts\pytest
```

## Contenedores

```powershell
Copy-Item .env.example .env
docker compose up --build
```

El servicio queda en `http://localhost:8000`.

## Estructura

```text
src/cafetur/
├── configuracion.py
├── registro.py
├── base_datos.py
├── modelos/
├── rutas/
├── robot/
├── utilidades/
└── servidor.py
migraciones/       Migraciones de Alembic
pruebas/           Pruebas automatizadas
docs/              Especificaciones y plan
```

## Documentación

- [Negocio](docs/NEGOCIO.md)
- [Especificación funcional](docs/ESPECIFICACION_FUNCIONAL.md)
- [Especificación técnica](docs/ESPECIFICACION_TECNICA.md)
- [Modelo de datos](docs/MODELO_DE_DATOS.md)
- [Decisiones de arquitectura](docs/DECISIONES_ARQUITECTURA.md)
- [Plan de desarrollo](docs/PLAN_DESARROLLO.md)
- [Evidencias de agentes](docs/AGENTES.md)
