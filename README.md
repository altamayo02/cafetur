# Cafetur

Plataforma de promoción, consulta y descubrimiento de destinos, atractivos, establecimientos, rutas y eventos de Manizales y los municipios del Eje Cafetero, con Telegram como interfaz principal.

## Estado

| Incremento | Estado |
|---|---|
| 0 · Cimientos | Validado por el estudiante el 2026-12-04. |
| 1 · Catálogo público | Validado por el estudiante el 2026-12-03. |
| 2 · Identidad y prestadores | Validado por el estudiante el 2026-12-05. |
| 3 · Publicaciones propias y validación | Validado por el estudiante el 2026-12-05. |
| 4 · Solicitudes, radicado y avisos | Validado por el estudiante el 2026-12-05. |
| 5 · Galería, mapa y formulario largo | Validado por el estudiante el 2026-12-05. |
| 6 · Reportes, seguridad y respaldos | Validado por el estudiante el 2026-12-05. |
| 7 · Asistente conversacional | Validado por el estudiante el 2026-12-05. |

Los siete incrementos y los entregables de [`NEGOCIO.md`](docs/NEGOCIO.md) están completos y validados. La evidencia final está en [`AGENTES.md`](docs/AGENTES.md) y el detalle de pruebas en [`PRUEBAS.md`](docs/PRUEBAS.md).

El catálogo incluye municipios, categorías, publicaciones publicadas, fichas de detalle, agenda de eventos y exploración desde el robot. Los prestadores aprobados ya pueden registrar sus publicaciones, cargar imágenes y enviarlas a revisión; el administrador las aprueba, rechaza o archiva desde el robot. Los visitantes pueden enviar solicitudes de información y de reserva, recibir un radicado y hacer seguimiento; el prestador las atiende y el administrador modera las autoaceptaciones. Las mini aplicaciones agregan galería navegable, mapa interactivo con OpenStreetMap y formulario largo de publicación. El administrador consulta reportes operativos por periodo; el proyecto incluye cabeceras de seguridad, respaldos locales y un guion de demostración. El asistente conversacional responde mensajes libres con Gemini y Groq; el visitante ya no tiene un menú inline y recibe botones contextuales.

## Requisitos

- Python 3.12 o superior.
- Docker y Docker Compose (opcional, solo para PostgreSQL en contenedores).
- Un token de robot de Telegram para probar el robot.
- Opcional: claves de Gemini y Groq para el asistente; sin ellas se usa el fallback.

## Primeros pasos

1. Instala las dependencias y crea `.env`.
2. Configura `CAFETUR_TOKEN_TELEGRAM`.
3. Ejecuta las migraciones y el sembrador.
4. Inicia uvicorn, el robot y el trabajador.
5. Envía `/cuenta` al robot, copia tu identificador y guárdalo en `CAFETUR_IDENTIFICADOR_ADMINISTRADOR`; reinicia el robot.
6. Para Mini Apps nativas, usa un túnel HTTPS y desactiva la identidad de desarrollo.

La guía completa, con Docker, variables, HTTPS y solución de problemas, está en [`docs/GUIA_INICIO.md`](docs/GUIA_INICIO.md).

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

El sembrador inserta 13 publicaciones de ejemplo. Si la base ya tiene municipios, no modifica el catálogo, pero sí agrega las cuentas de demostración si faltan: un prestador aprobado con el hotel asignado y una solicitud pendiente. Los teléfonos, correos e imágenes son ilustrativos. Las cuentas de demostración usan identificadores fijos de Telegram (`900000001` y `900000002`) y no sirven para iniciar sesión como esas personas.

También existe el comando `cafetur-sembrar` si el entorno virtual se instaló después de agregar el punto de entrada. En Docker, la semilla se ejecuta dentro del contenedor; consulta la [guía de inicio](docs/GUIA_INICIO.md).

## Servidor

```powershell
.venv\Scripts\uvicorn cafetur.servidor:app --reload
```

| Método | Ruta | Descripción |
|---|---|---|
| `GET` | `/` | Información básica del servicio. |
| `GET` | `/salud` | Estado del servicio y de la base de datos. |
| `GET` | `/api/v1/municipios` | Municipios activos con publicaciones publicadas. |
| `GET` | `/api/v1/municipios/activos` | Todos los municipios activos, tengan o no publicaciones. |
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
| `POST` | `/api/v1/solicitudes` | Crea una solicitud de información o reserva y devuelve el radicado. |
| `GET` | `/api/v1/solicitudes/mias` | Solicitudes enviadas por el usuario autenticado. |
| `GET` | `/api/v1/solicitudes/bandeja` | Solicitudes recibidas por las publicaciones del prestador. |
| `GET` | `/api/v1/solicitudes/todas` | Consulta administrativa por estado, municipio, publicación y fechas. |
| `GET` | `/api/v1/solicitudes/resumen` | Contadores de solicitudes para el menú. |
| `GET` | `/api/v1/solicitudes/{identificador}` | Detalle con historial si el actor tiene acceso. |
| `POST` | `/api/v1/solicitudes/{identificador}/cancelar` | Cancela una solicitud propia recibida o en revisión. |
| `POST` | `/api/v1/solicitudes/{identificador}/tomar` | Pone una solicitud recibida en revisión. |
| `POST` | `/api/v1/solicitudes/{identificador}/responder` | Acepta o rechaza con motivo una reserva en revisión. |
| `POST` | `/api/v1/solicitudes/{identificador}/responder-informacion` | Responde con un texto una solicitud de información. |
| `POST` | `/api/v1/solicitudes/{identificador}/moderar` | Confirma o anula una autoaceptación; solo el administrador. |
| `GET` | `/api/v1/reportes` | Reporte operativo por rango de fechas; solo el administrador. |
| `GET` | `/mini/` | Portada de las mini aplicaciones. |
| `GET` | `/mini/galeria.html` | Galería navegable de una publicación (`?id=`). |
| `GET` | `/mini/mapa.html` | Mapa interactivo con OpenStreetMap (`?id=`). |
| `GET` | `/mini/formulario.html` | Formulario largo de publicación por pasos. |
| `GET` | `/api/v1/dev/init-data` | Identidad firmada del administrador; solo en desarrollo. |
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

5. El trabajador procesa vencimientos y entrega los avisos pendientes cada 60 segundos:

```powershell
.venv\Scripts\cafetur-trabajador
```

En producción debe mantenerse en ejecución junto al robot. Sin él, los avisos quedan en la bandeja de salida y las reservas no pasan a `vencida` automáticamente.

Comandos y acciones:

| Acción | Resultado |
|---|---|
| `/inicio` o `/start` | Menú principal con botones, adaptado al rol. |
| `/destinos` | Municipios con publicaciones; al elegir uno se ven sus atractivos, establecimientos, rutas y eventos. |
| `/agenda` o `/eventos` | Próximos eventos con fecha, lugar y acceso al detalle. |
| `/cuenta` | Rol, identificador de Telegram y estado de la cuenta de prestador. |
| `/prestador` | Solicitar una cuenta de prestador; pide municipio y nombre del negocio. |
| `/publicaciones` | Gestionar publicaciones propias: crear, editar, cargar imágenes y enviar a validación. |
| `/formulario` | Abrir el formulario largo de publicación en la mini aplicación; solo prestador. |
| `/solicitudes` | **Mis Solicitudes**: solicitudes enviadas por el usuario, en cualquier rol. |
| `/bandeja` | Solicitudes recibidas: bandeja del prestador o todas para el administrador. |
| `/rol` | Cambiar el rol visible del robot en desarrollo. |
| `/pendientes` | Revisar solicitudes de prestador; solo para el administrador. |
| `/moderar` | Moderar publicaciones en revisión; solo para el administrador. |
| `/autoaceptadas` | Confirmar o anular solicitudes autoaceptadas; solo para el administrador. |
| `/reportes` | Reporte operativo de 7, 30 o 90 días; solo para el administrador. |
| `/cancelar` | Cancelar una solicitud o un rechazo en curso. |
| `/ayuda` | Lista de comandos según el rol. |
| `/salud` | Confirma que el robot está operativo. |

Los mensajes libres en chat privado los atiende el asistente conversacional. Si no hay claves configuradas o los proveedores fallan, responde con el fallback y botones de navegación.

Las fichas muestran descripción, horarios o servicios cuando existen, dirección, enlace a OpenStreetMap, contactos e imagen si la publicación tiene una URL válida. Las imágenes guardadas localmente se envían con `FSInputFile` desde el directorio configurado en `CAFETUR_DIRECTORIO_MEDIOS` (por defecto `./medios`) y se publican en `/medios`.

El flujo de prestador valida el nombre del negocio (único por municipio, normalizado), avisa al administrador y le permite aprobar o rechazar con motivo. El solicitante recibe el resultado por el mismo robot. Toda la autorización se evalúa en el servidor con la matriz de permisos.

El flujo de publicaciones propias permite al prestador aprobado crear borradores, editarlos, cargar hasta 8 imágenes y enviarlos a revisión. El administrador recibe un aviso, revisa la ficha y puede aprobar, rechazar con motivo o archivar; el prestador recibe el resultado por el robot. Cada transición queda registrada en el historial de estados.

Las fichas publicadas con prestador asignado ofrecen **Pedir información** y, en establecimientos, rutas y eventos, **Reservar**. Las publicaciones sin prestador quedan solo como catálogo informativo. La solicitud de información se responde con un texto que el visitante recibe por el robot; no se autoacepta ni vence. La reserva pide fecha, cantidad de personas y observaciones; debe solicitarse con al menos 48 horas de anticipación, calculadas sobre el final del día en `CAFETUR_ZONA_HORARIA` (por defecto `America/Bogota`). El sistema entrega un radicado `CAF-AAAA-NNNNNN`. El prestador recibe el aviso, puede tomar la reserva y aceptarla o rechazarla con motivo. Si el prestador es de confianza, la reserva queda autoaceptada y sujeta a moderación del administrador. El administrador no atiende reservas normales: solo modera las autoaceptadas y consulta todas. El visitante puede cancelar mientras esté recibida o en revisión. Los avisos se guardan en una bandeja de salida y el trabajador los reintenta si Telegram falla.

### Rol visible en desarrollo

Para validar los tres flujos con un mismo Telegram sin mezclar menús, define en `.env`:

```text
CAFETUR_ROL_VISIBLE=visitante
```

Valores: `visitante`, `prestador`, `administrador` o vacío. Solo aplica al identificador de `CAFETUR_IDENTIFICADOR_ADMINISTRADOR`. En desarrollo también puedes cambiarlo en caliente con `/rol`; el rol afecta el menú, los comandos, los botones y los avisos entrantes. Los permisos reales de la base de datos no cambian.

- En modo visitante no hay menú inline: escribe una consulta y el asistente responde. Los comandos `/destinos`, `/agenda` y `/solicitudes` siguen disponibles.
- En modo prestador ves Destinos, Agenda, Mis publicaciones, Mis Solicitudes y Bandeja.
- En modo administrador ves Destinos, Agenda, Mis Solicitudes, Bandeja y las bandejas administrativas.
- Los avisos dirigidos a un rol se dejan pendientes hasta que cambies a ese rol.
- En desarrollo, el prestador puede solicitar su propia publicación para probar el ciclo completo; la confirmación muestra una advertencia `[DEV]`. En producción esta autosolicitud se bloquea.

### Nota de desarrollo: municipios

El municipio del perfil del prestador y el municipio de cada publicación son independientes. La lista de destinos se construye con **publicaciones publicadas**, no con los perfiles de prestador. Si un municipio no tiene publicaciones publicadas, no aparece en Destinos aunque exista un negocio registrado allí.

### Mini aplicaciones

El servidor publica cuatro páginas en `/mini`:

- `galeria.html?id=<publicación>`: galería navegable con miniaturas, teclado y gestos.
- `mapa.html?id=<publicación>`: mapa Leaflet con mosaicos de OpenStreetMap y atribución.
- `formulario.html`: formulario de publicación por pasos, con validación en el servidor.
- `reportes.html`: reporte operativo del administrador con selector de 7, 30 o 90 días.

El robot agrega **Galería** y **Ver mapa** en las fichas cuando hay imágenes o coordenadas, y el prestador puede abrir el formulario con `/formulario` o desde **Mis publicaciones**. El administrador abre el reporte visual con **📊 Reporte visual** desde `/reportes`. La galería y el mapa consumen la API pública; el formulario y los reportes usan `initData` firmado.

Con HTTPS, los botones son `web_app` y se abren **dentro de Telegram** como Mini Apps nativas. Las páginas usan `BackButton`, `MainButton` en el formulario, colores del tema, háptica y `openLink` para el mapa. Dentro de Telegram no se muestran botones de cierre duplicados: se usan el botón atrás nativo y la X de Telegram. La dirección del lugar aparece en el popup del mapa; solo el bloque de respaldo repite la referencia si no hay mapa.

Telegram exige **HTTPS** para los botones `web_app`. Configura `CAFETUR_URL_PUBLICA` con una dirección pública HTTPS. En desarrollo puedes usar un túnel, por ejemplo:

```powershell
cloudflared tunnel --url http://localhost:8000
```

y luego copiar la dirección HTTPS en `.env`:

```text
CAFETUR_URL_PUBLICA=https://tu-subdominio.example
```

Si la URL es HTTP, el robot muestra enlaces explícitos como **🌐 Galería (externo)**; esos enlaces abren fuera de Telegram y son solo para desarrollo. Si es `localhost`, `127.0.0.1` o inválida, **omite** los botones para no romper la ficha. Para probar en el navegador de la computadora, inicia `uvicorn` y abre `http://localhost:8000/mini/`.

Mientras el servidor esté expuesto por un túnel, desactiva la identidad de desarrollo:

```text
CAFETUR_PERMITIR_INIT_DATA_DEV=false
```

La ruta `/api/v1/dev/init-data` solo existe en desarrollo, está pensada para el navegador y responde 404 cuando se desactiva o en producción. La Mini App nativa usa el `initData` real de Telegram.

El mapa usa los mosaicos públicos de OpenStreetMap. La atribución «© colaboradores de OpenStreetMap» y la licencia ODbL aparecen una sola vez, en el control de Leaflet. En el caso normal no hay un botón para abrir OpenStreetMap: solo se ofrece un enlace de respaldo, con su propia atribución, si la publicación no tiene coordenadas o si el mapa interactivo no puede cargarse. Si el tráfico crece, se debe autoalojar o contratar un proveedor de mosaicos.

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

## Reportes operativos

El administrador consulta `/reportes` en el robot o `GET /api/v1/reportes` en la API. El reporte devuelve publicaciones pendientes y publicadas, prestadores activos, solicitudes recibidas en el rango y el desglose por estado. En el robot se ofrecen periodos de 7, 30 y 90 días; en la API se aceptan `desde` y `hasta` (por defecto, los últimos 30 días, con un máximo de 366). Con HTTPS, el botón **📊 Reporte visual** abre `reportes.html` como Mini App nativa; con HTTP se muestra como enlace externo y con localhost se omite.

## Respaldos

```powershell
.venv\Scripts\cafetur-respaldo
```

El comando crea `respaldos/respaldo-AAAAmmdd-HHMMSS/` con la base de datos (`cafetur.db` en SQLite o `cafetur.dump` con `pg_dump` en PostgreSQL), una copia de `medios/` y un `respaldo.json` con el manifiesto. El directorio se configura con `CAFETUR_DIRECTORIO_RESPALDOS` y está ignorado por git. Para PostgreSQL, el contenedor incluye `postgresql-client`.

Para restaurar: detén servidor y robot, reemplaza la base por el archivo del respaldo, copia `medios/` al directorio configurado, aplica `alembic upgrade head` y vuelve a iniciar los procesos.

## Seguridad

- Las rutas sensibles exigen `X-Telegram-Init-Data` firmado; sin firma responden `401`.
- La autorización se evalúa en el servidor con la matriz de `permisos.py`.
- En producción se ocultan `/docs`, `/redoc` y `/openapi.json`.
- Todas las respuestas incluyen CSP, `X-Content-Type-Options`, `Referrer-Policy` y `Permissions-Policy`; en producción se agrega HSTS. Las Mini Apps solo permiten incrustarse desde Telegram.
- `/api/v1/dev/init-data` solo existe en desarrollo y se desactiva con `CAFETUR_PERMITIR_INIT_DATA_DEV=false`.
- Cada usuario puede tener como máximo 10 solicitudes abiertas para evitar abuso.
- Los secretos viven en `.env`, fuera del repositorio.

## Asistente conversacional

El asistente responde mensajes libres en español con datos públicos del catálogo y botones contextuales, sin inventar información ni ejecutar escrituras. Los comandos, botones y flujos activos son deterministas y no llaman al modelo.

- **Proveedores:** Gemini `gemini-3.5-flash-lite` como principal; Groq `openai/gpt-oss-120b` y `qwen/qwen3.8-27b` como respaldos.
- **Fallback:** «Ahora mismo no puedo responder esa consulta, pero no te preocupes: usa los botones para explorar destinos o revisar la agenda. 👇» con **Destinos** y **Agenda**.
- **Límites:** sin cuota por usuario; solo concurrencia, timeout y peticiones por minuto globales.
- **Privacidad:** el modelo no recibe el identificador de Telegram ni `initData`; no se registran conversaciones completas.
- **Menú del visitante:** `/start` y `/inicio` sin teclado inline, con ejemplos de consulta.
- **Resultados vacíos:** si una búsqueda no encuentra publicaciones, el modelo ve el vacío y decide si ofrece **Mis Solicitudes**, **Solicitar cuenta**, **Destinos**, **Agenda** o una aclaración. No afirma que no hay publicaciones registradas.
- **Botones diferenciados:** las publicaciones muestran su nombre y municipio, por ejemplo `📄 Recinto del Pensamiento · Manizales`.
- **Solicitudes:** `/solicitudes` para las enviadas y `/bandeja` para las recibidas; `/misolicitudes` se elimina.
- **Sin escalamiento humano:** el asistente no ofrece contacto con el administrador ni crea consultas.

Configura las claves en `.env`:

```text
CAFETUR_LLM_CLAVE_PRINCIPAL=...
CAFETUR_LLM_CLAVE_RESPALDO=...
```

Si no hay claves, el robot responde con el fallback y los botones de navegación. La especificación completa está en [`ESPECIFICACION_FUNCIONAL.md`](docs/ESPECIFICACION_FUNCIONAL.md) y [`ESPECIFICACION_TECNICA.md`](docs/ESPECIFICACION_TECNICA.md).

## Pruebas y calidad

```powershell
.venv\Scripts\pytest
.venv\Scripts\ruff check src pruebas
.venv\Scripts\ruff format --check src pruebas
```

Las pruebas usan una base SQLite temporal por caso y no llaman a Telegram ni a los proveedores de modelos. La suite cubre 128 casos, incluidos radicado, vencimiento, respuesta de información, bandeja de salida, compuerta de roles, autosolicitudes de desarrollo, `initData`, mini aplicaciones, validación de sus URLs, reportes operativos, reporte visual, asistente con proveedores simulados, fallback amigable, cabeceras de seguridad y límites de solicitudes abiertas. El detalle está en [`docs/PRUEBAS.md`](docs/PRUEBAS.md).

## Contenedores

```powershell
Copy-Item .env.example .env
docker compose up --build
```

El servicio queda en `http://localhost:8000` y aplica las migraciones al arrancar. Compose también inicia el trabajador, que procesa vencimientos y avisos, pero **no inicia el robot ni ejecuta la semilla**. Para completar la puesta en marcha:

```powershell
docker compose exec aplicacion python -m cafetur.semilla
```

Para el robot, usa el webhook con una URL HTTPS o ejecuta `cafetur-robot` en el host apuntando a PostgreSQL. No ejecutes sondeo y webhook al mismo tiempo. PostgreSQL sigue siendo el destino de producción; SQLite es solo la vía local cuando Docker no está disponible. Los detalles están en la [guía de inicio](docs/GUIA_INICIO.md).

## Estructura

```text
src/cafetur/
├── configuracion.py
├── registro.py
├── base_datos.py
├── modelos/          Entidades, herencia por tipo de publicación y solicitudes
├── esquemas/         Contratos de entrada y respuesta
├── servicios/        Catálogo, identidad, publicaciones, solicitudes, avisos, reportes, asistente y sesión
├── rutas/            Salud, catálogo, identidad, publicaciones, solicitudes, reportes y webhook
├── robot/            Comandos, catálogo, prestadores, publicaciones, solicitudes, reportes, asistente y mini apps
├── utilidades/       Normalización de texto
├── permisos.py       Matriz de capacidades por rol
├── semilla.py        Datos de demostración
├── respaldos.py      Respaldo de base de datos y medios
├── trabajador.py     Vencimientos y entrega de la bandeja de salida
└── servidor.py
migraciones/          Migraciones de Alembic
miniapp/              Galería, mapa y formulario largo (HTML, CSS y JavaScript)
medios/               Imágenes cargadas en desarrollo (ignorada por git)
respaldos/            Respaldos locales (ignorados por git)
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
- [Guía de inicio](docs/GUIA_INICIO.md)
- [Plan y evidencias de pruebas](docs/PRUEBAS.md)
- [Plan de desarrollo](docs/PLAN_DESARROLLO.md)
- [Guion de demostración](docs/GUION_DEMOSTRACION.md)
- [Evidencias de agentes](docs/AGENTES.md)
