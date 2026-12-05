# Cafetur

Plataforma de promoción, consulta y descubrimiento de destinos, atractivos, establecimientos, rutas y eventos de Manizales y los municipios del Eje Cafetero, con Telegram como interfaz principal.

## Estado

| Incremento | Estado |
|---|---|
| 0 · Cimientos | Validado por el estudiante el 2026-12-04. |
| 1 · Catálogo público | Validado por el estudiante el 2026-12-03. |
| 2 · Identidad y prestadores | Validado por el estudiante el 2026-12-05. |
| 3 · Publicaciones propias y validación | Implementado; pendiente de validación del estudiante. |

El catálogo incluye municipios, categorías, publicaciones publicadas, fichas de detalle, agenda de eventos y exploración desde el robot. Los prestadores aprobados ya pueden registrar sus publicaciones, cargar imágenes y enviarlas a revisión; el administrador las aprueba, rechaza o archiva desde el robot.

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

El sembrador inserta 13 publicaciones de ejemplo. Si la base ya tiene municipios, no modifica el catálogo, pero sí agrega las cuentas de demostración si faltan: un prestador aprobado con el hotel asignado y una solicitud pendiente. Los teléfonos, correos e imágenes son ilustrativos.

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
| `GET` | `/api/v1/yo` | Cuenta, rol y capacidades del usuario autenticado. |
| `POST` | `/api/v1/prestadores/solicitud` | Solicitud de cuenta de prestador del usuario autenticado. |
| `GET` | `/api/v1/publicaciones/propias` | Publicaciones propias; el administrador ve todas. |
| `POST` | `/api/v1/publicaciones` | Crea una publicación en borrador. |
| `GET` | `/api/v1/publicaciones/propias/{identificador}` | Detalle propio con imágenes, contactos e historial. |
| `PUT` | `/api/v1/publicaciones/propias/{identificador}` | Edita una publicación propia. |
| `POST` | `/api/v1/publicaciones/propias/{identificador}/enviar` | Envía un borrador o una rechazada a validación. |
| `POST` | `/api/v1/publicaciones/propias/{identificador}/imagenes` | Agrega una imagen por URL o ruta `/medios`. |
| `DELETE` | `/api/v1/publicaciones/propias/{identificador}/imagenes/{imagen_id}` | Retira una imagen propia. |
| `GET` | `/api/v1/publicaciones/pendientes` | Publicaciones en revisión; solo el administrador. |
| `POST` | `/api/v1/publicaciones/{identificador}/aprobar` | Publica una publicación pendiente; solo el administrador. |
| `POST` | `/api/v1/publicaciones/{identificador}/rechazar` | Rechaza con motivo; solo el administrador. |
| `POST` | `/api/v1/publicaciones/{identificador}/archivar` | Archiva una publicación publicada; solo el administrador. |
| `POST` | `/telegram/webhook` | Actualizaciones de Telegram en producción. |

Las rutas de identidad y de publicaciones propias exigen la cabecera `X-Telegram-Init-Data` con los datos firmados que entrega una mini aplicación de Telegram. Sin firma válida responden `401`. La documentación interactiva queda en `http://localhost:8000/docs`.

## Robot de Telegram

1. Copia `.env.example` a `.env` y completa `CAFETUR_TOKEN_TELEGRAM` con el token que entrega BotFather.
2. Para aprobar solicitudes de prestador, envía `/cuenta` al robot, copia el identificador de Telegram que aparece y guárdalo en `CAFETUR_IDENTIFICADOR_ADMINISTRADOR`. Sin este valor no hay administrador y las solicitudes no se pueden aprobar.
3. Opcional: ajusta `CAFETUR_DIRECTORIO_MEDIOS` si quieres guardar las imágenes en otra carpeta; por defecto se usa `./medios`.
4. En desarrollo, recibe actualizaciones por sondeo:

```powershell
.venv\Scripts\cafetur-robot
```

Ejecuta **una sola instancia** de sondeo; Telegram rechaza dos conexiones simultáneas con el mismo token.

Comandos y acciones:

| Acción | Resultado |
|---|---|
| `/inicio` o `/start` | Menú principal con botones, adaptado al rol. |
| `/destinos` | Municipios con publicaciones; al elegir uno se ven sus atractivos, establecimientos, rutas y eventos. |
| `/agenda` o `/eventos` | Próximos eventos con fecha, lugar y acceso al detalle. |
| `/cuenta` | Rol, identificador de Telegram y estado de la cuenta de prestador. |
| `/prestador` | Solicitar una cuenta de prestador; pide municipio y nombre del negocio. |
| `/publicaciones` | Gestionar publicaciones propias: crear, editar, cargar imágenes y enviar a validación. |
| `/pendientes` | Revisar solicitudes de prestador; solo para el administrador. |
| `/pendientes-publicaciones` | Moderar publicaciones en revisión; solo para el administrador. |
| `/cancelar` | Cancelar una solicitud o un rechazo en curso. |
| `/ayuda` | Lista de comandos según el rol. |
| `/salud` | Confirma que el robot está operativo. |

Las fichas muestran descripción, horarios o servicios cuando existen, dirección, enlace a OpenStreetMap, contactos e imagen si la publicación tiene una URL válida. Las imágenes guardadas localmente se envían con `FSInputFile` desde el directorio configurado en `CAFETUR_DIRECTORIO_MEDIOS` (por defecto `./medios`) y se publican en `/medios`.

El flujo de prestador valida el nombre del negocio (único por municipio, normalizado), avisa al administrador y le permite aprobar o rechazar con motivo. El solicitante recibe el resultado por el mismo robot. Toda la autorización se evalúa en el servidor con la matriz de permisos.

El flujo de publicaciones propias permite al prestador aprobado crear borradores, editarlos, cargar hasta 8 imágenes y enviarlos a revisión. El administrador recibe un aviso, revisa la ficha y puede aprobar, rechazar con motivo o archivar; el prestador recibe el resultado por el robot. Cada transición queda registrada en el historial de estados.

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
├── esquemas/         Contratos de entrada y respuesta
├── servicios/        Catálogo, identidad, publicaciones, medios y sesión
├── rutas/            Salud, catálogo, identidad, publicaciones y webhook
├── robot/            Comandos, catálogo, prestadores y publicaciones
├── utilidades/       Normalización de texto
├── permisos.py       Matriz de capacidades por rol
├── semilla.py        Datos de demostración
└── servidor.py
migraciones/          Migraciones de Alembic
medios/               Imágenes cargadas en desarrollo (ignorada por git)
pruebas/              Pruebas automatizadas
docs/                 Especificaciones, decisiones y plan
```

## Notas

- Todo el proyecto está en español: documentación, mensajes, rutas, tablas e identificadores.
- Los municipios sin publicaciones publicadas y el contenido de municipios inactivos no aparecen en el catálogo.
- Las imágenes sembradas son marcadores de posición. Las imágenes reales cargadas desde el robot se guardan en `CAFETUR_DIRECTORIO_MEDIOS` y se sirven bajo `/medios`.
- El rol de administrador se resuelve por `CAFETUR_IDENTIFICADOR_ADMINISTRADOR`; un administrador también puede solicitar cuenta de prestador.

## Documentación

- [Negocio](docs/NEGOCIO.md)
- [Especificación funcional](docs/ESPECIFICACION_FUNCIONAL.md)
- [Especificación técnica](docs/ESPECIFICACION_TECNICA.md)
- [Modelo de datos](docs/MODELO_DE_DATOS.md)
- [Decisiones de arquitectura](docs/DECISIONES_ARQUITECTURA.md)
- [Plan de desarrollo](docs/PLAN_DESARROLLO.md)
- [Evidencias de agentes](docs/AGENTES.md)
