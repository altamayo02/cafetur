# Cafetur

Plataforma de promoción, consulta y descubrimiento de destinos, atractivos, establecimientos, rutas y eventos de Manizales y los municipios del Eje Cafetero, con Telegram como interfaz principal.

## Estado

| Incremento | Estado |
|---|---|
| 0 · Cimientos | Implementado y verificado en local. Pendiente de validación del estudiante. |
| 1 · Catálogo público | Implementado con datos de demostración. Pendiente de validación del estudiante. |

El catálogo incluye municipios, categorías, publicaciones publicadas, fichas de detalle, agenda de eventos y exploración desde el robot.

## Requisitos

- Python 3.12 o superior.
- Docker y Docker Compose (opcional, solo para PostgreSQL en contenedores).
- Un token de robot de Telegram (opcional, para probar el robot).

## Instalación local

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[pruebas,desarrollo]"
Copy-Item .env.example .env
```

Por defecto se usa SQLite (`cafetur.db`), así que no hace falta instalar PostgreSQL.

## Base de datos y datos de demostración

```powershell
.venv\Scripts\alembic upgrade head
.venv\Scripts\python -m cafetur.semilla
```

El sembrador inserta 13 publicaciones de ejemplo. Si la base ya tiene municipios, no modifica nada. Los teléfonos, correos e imágenes son ilustrativos.

También existe el comando `cafetur-sembrar` si el entorno virtual se instaló después de agregar el punto de entrada.

## Servidor

```powershell
.venv\Scripts\uvicorn cafetur.servidor:app --reload
```

| Método | Ruta | Descripción |
|---|---|---|
| `GET` | `/` | Información básica del servicio. |
| `GET` | `/salud` | Estado del servicio y de la base de datos. |
| `GET` | `/api/v1/municipios` | Municipios activos con publicaciones publicadas. |
| `GET` | `/api/v1/municipios/{identificador}` | Municipio con sus publicaciones agrupadas por tipo. |
| `GET` | `/api/v1/publicaciones` | Publicaciones publicadas; admite `municipio_id`, `tipo`, `categoria_id`, `limite` y `desplazamiento`. |
| `GET` | `/api/v1/publicaciones/{identificador}` | Ficha completa: imágenes, contactos y detalle por tipo. |
| `GET` | `/api/v1/eventos` | Eventos publicados vigentes o futuros, ordenados por fecha. |
| `GET` | `/api/v1/categorias` | Categorías activas. |
| `POST` | `/telegram/webhook` | Actualizaciones de Telegram en producción. |

La documentación interactiva queda en `http://localhost:8000/docs`.

## Robot de Telegram

1. Copia `.env.example` a `.env` y completa `CAFETUR_TOKEN_TELEGRAM` con el token que entrega BotFather.
2. En desarrollo, recibe actualizaciones por sondeo:

```powershell
.venv\Scripts\cafetur-robot
```

Ejecuta **una sola instancia** de sondeo; Telegram rechaza dos conexiones simultáneas con el mismo token.

Comandos y acciones:

| Acción | Resultado |
|---|---|
| `/inicio` o `/start` | Menú principal con botones. |
| `/destinos` | Municipios con publicaciones; al elegir uno se ven sus atractivos, establecimientos, rutas y eventos. |
| `/agenda` o `/eventos` | Próximos eventos con fecha, lugar y acceso al detalle. |
| `/ayuda` | Lista de comandos. |
| `/salud` | Confirma que el robot está operativo. |

Las fichas muestran descripción, horarios o servicios cuando existen, dirección, enlace a OpenStreetMap, contactos e imagen si la publicación tiene una URL válida.

### Webhook para producción

Define en `.env`:

```text
CAFETUR_SECRETO_WEBHOOK=un_valor_largo_y_aleatorio
CAFETUR_URL_PUBLICA=https://tu-dominio-publico
```

Inicia el servidor y registra el webhook:

```powershell
.venv\Scripts\cafetur-webhook
```

## Pruebas y calidad

```powershell
.venv\Scripts\pytest
.venv\Scripts\ruff check src pruebas
.venv\Scripts\ruff format --check src pruebas
```

Las pruebas usan una base SQLite temporal por caso y no llaman a Telegram.

## Contenedores

```powershell
Copy-Item .env.example .env
docker compose up --build
```

El servicio queda en `http://localhost:8000` y aplica las migraciones al arrancar. PostgreSQL sigue siendo el destino de producción; SQLite es solo la vía local cuando Docker no está disponible.

## Estructura

```text
src/cafetur/
├── configuracion.py
├── registro.py
├── base_datos.py
├── modelos/          Entidades y herencia por tipo de publicación
├── esquemas/         Contratos de respuesta
├── servicios/        Consultas del catálogo
├── rutas/            Salud, catálogo y webhook
├── robot/            Comandos, botones y exploración desde Telegram
├── utilidades/       Normalización de texto
├── semilla.py        Datos de demostración
└── servidor.py
migraciones/          Migraciones de Alembic
pruebas/              Pruebas automatizadas
docs/                 Especificaciones, decisiones y plan
```

## Notas

- Todo el proyecto está en español: documentación, mensajes, rutas, tablas e identificadores.
- Los municipios sin publicaciones publicadas y el contenido de municipios inactivos no aparecen en el catálogo.
- Las imágenes sembradas son marcadores de posición; la carga y validación de imágenes reales corresponde a un incremento posterior.

## Documentación

- [Negocio](docs/NEGOCIO.md)
- [Especificación funcional](docs/ESPECIFICACION_FUNCIONAL.md)
- [Especificación técnica](docs/ESPECIFICACION_TECNICA.md)
- [Modelo de datos](docs/MODELO_DE_DATOS.md)
- [Decisiones de arquitectura](docs/DECISIONES_ARQUITECTURA.md)
- [Plan de desarrollo](docs/PLAN_DESARROLLO.md)
- [Evidencias de agentes](docs/AGENTES.md)
