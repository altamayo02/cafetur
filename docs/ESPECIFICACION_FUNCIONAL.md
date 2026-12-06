# Cafetur — Especificación funcional

## 1. Propósito

Definir el comportamiento verificable de Cafetur: actores, permisos, estados, historias de usuario y criterios de aceptación. Este documento es la base para la especificación técnica, el modelo de datos, las pruebas y la demostración.

## 2. Glosario

| Préstamo evitado | Término adoptado |
|---|---|
| bot | robot de Telegram |
| backend / frontend | servidor / interfaz |
| Mini App | mini aplicación integrada |
| link | enlace |
| login | inicio de sesión |
| dashboard | panel |
| feedback | retroalimentación |
| upload | carga de archivos |
| deploy | despliegue |
| status | estado |
| tag | etiqueta |
| user | usuario |
| admin | administrador |
| booking engine | motor de reservas |
| LLM / large language model | modelo de lenguaje |
| prompt | instrucción |
| fallback | respaldo |

Regla de idioma: documentación, interfaz, mensajes y código en español. En código, nombres de variables, funciones, tablas, rutas y textos en español, sin abreviaturas anglicistas.

## 3. Alcance

**En alcance:** consulta del catálogo, fichas de detalle, solicitudes de información y de reserva, registro y validación de prestadores, administración del catálogo, reportes básicos y asistente conversacional sobre el catálogo.

**Fuera de alcance inicial:** motor de reservas con disponibilidad en tiempo real, pagos en línea, administración hotelera, aplicación móvil independiente, multilenguaje, reservas o pagos gestionados por el asistente, voz e imágenes en el asistente, memoria persistente y búsqueda web.

## 4. Actores y roles

```mermaid
flowchart LR
    V([Visitante]) --> C[Consultar catálogo]
    V --> S[Enviar solicitud]
    V --> AS[Conversar con el asistente]
    P([Prestador]) --> G[Gestionar sus publicaciones]
    P --> R[Atender solicitudes]
    A([Administrador]) --> M[Moderar y validar]
    A --> K[Gestionar catálogo y usuarios]
    A --> T[Consultar reportes]
    G -. requiere .-> M
```

- **Visitante:** explora el catálogo, consulta fichas, envía solicitudes y conversa con el asistente para descubrir el catálogo.
- **Prestador:** operador aprobado que publica y mantiene sus propios registros, sujetos a validación.
- **Administrador:** gestiona municipios, categorías, publicaciones, cuentas, solicitudes y reportes.

## 5. Matriz de permisos

| Capacidad | Visitante | Prestador | Administrador |
|---|:--:|:--:|:--:|
| Explorar municipios, atractivos, establecimientos, rutas y eventos | ✅ | ✅ | ✅ |
| Consultar ficha, ubicación y datos de contacto | ✅ | ✅ | ✅ |
| Conversar con el asistente sobre el catálogo | ✅ | ✅ | ✅ |
| Consultar sus solicitudes enviadas | ✅ | ✅ | ✅ |
| Consultar la bandeja de solicitudes (recibidas en prestador; todas en administrador) | — | ✅ | ✅ |
| Enviar solicitud de información | ✅ | ✅ | ✅ |
| Enviar solicitud de reserva | ✅ | ✅ | ✅ |
| Solicitar cuenta de prestador | ✅ | — | ✅ |
| Crear y editar sus propias publicaciones | — | ✅ | ✅ |
| Cargar y retirar imágenes de sus publicaciones | — | ✅ | ✅ |
| Aprobar o rechazar cuentas de prestador | — | — | ✅ |
| Aprobar, rechazar o archivar publicaciones | — | — | ✅ |
| Gestionar municipios y categorías | — | — | ✅ |
| Gestionar usuarios y roles | — | — | ✅ |
| Atender solicitudes de reserva propias | — | ✅ | ✅ |
| Moderar solicitudes autoaceptadas | — | — | ✅ |
| Consultar reportes operativos | — | — | ✅ |

Toda autorización se valida en el servidor; la interfaz nunca es la única barrera. El prestador solo accede a registros de su propiedad.

La solicitud de cuenta la hace un visitante, o un administrador que también quiera operar como prestador. Un prestador ya aprobado no la repite.

## 6. Modelo de estados

### 6.1 Publicaciones

```mermaid
stateDiagram-v2
    [*] --> Borrador
    Borrador --> Pendiente: enviar a validación
    Pendiente --> Publicado: aprobar
    Pendiente --> Rechazado: rechazar con motivo
    Rechazado --> Pendiente: corregir y reenviar
    Publicado --> Pendiente: editar
    Publicado --> Archivado: archivar
    Archivado --> [*]
```

- Solo `Publicado` es visible para el visitante.
- Cada transición registra responsable, fecha y motivo.
- Editar un `Publicado` lo devuelve a `Pendiente`.

### 6.2 Solicitudes de información y reserva

**Solicitud de información**

```mermaid
stateDiagram-v2
    [*] --> Recibida
    Recibida --> EnRevision: el prestador la toma
    EnRevision --> Respondida: el prestador escribe la respuesta
    Recibida --> Rechazada: el prestador rechaza con motivo
    EnRevision --> Rechazada: el prestador rechaza con motivo
    Recibida --> Cancelada: cancela el visitante
    EnRevision --> Cancelada: cancela el visitante
    Respondida --> [*]
    Rechazada --> [*]
    Cancelada --> [*]
```

- La respuesta se guarda en la solicitud y se envía al visitante por Telegram.
- Una solicitud de información no se autoacepta ni vence.
- Solo las publicaciones con prestador asignado admiten solicitudes.

**Solicitud de reserva**

```mermaid
stateDiagram-v2
    [*] --> Recibida
    Recibida --> EnRevision: el prestador la toma
    Recibida --> AceptadaAuto: prestador de confianza
    Recibida --> Cancelada: cancela el visitante
    EnRevision --> Aceptada: el prestador acepta
    EnRevision --> Rechazada: el prestador rechaza
    EnRevision --> Cancelada: cancela el visitante
    AceptadaAuto --> Aceptada: moderación conforme
    AceptadaAuto --> Anulada: moderación revierte
    Recibida --> Vencida: plazo cumplido
    EnRevision --> Vencida: plazo cumplido
    Aceptada --> [*]
    Rechazada --> [*]
    Cancelada --> [*]
    Anulada --> [*]
    Vencida --> [*]
```

- La reserva debe solicitarse con al menos 48 horas de anticipación; si el plazo ya venció, se rechaza al crearla indicando la fecha mínima.
- El vencimiento se calcula sobre el final del día deseado en la zona horaria configurada.
- La **autoaceptación** expresa el compromiso del prestador de gestionar la reserva; **no garantiza cupo ni disponibilidad**.
- Toda solicitud conserva historial de estados con fecha y responsable.

## 7. Historias de usuario y criterios de aceptación

### Épica A — Descubrimiento

**HU-A1 · Explorar por municipio**
*Como visitante quiero ver los destinos agrupados por municipio para orientarme en el Eje Cafetero.*
- **Dado** que existen municipios con publicaciones publicadas, **cuando** abro el menú de destinos, **entonces** veo los municipios agrupados con nombre y descripción breve.
- **Dado** que selecciono un municipio, **entonces** veo sus atractivos, establecimientos, rutas y eventos publicados, separados por categoría.
- Solo aparecen registros en estado `Publicado`.

**HU-A2 · Consultar ficha de detalle**
- **Dado** un registro publicado, **cuando** lo abro, **entonces** veo descripción, al menos una imagen si existe, dirección o enlace de mapa, horarios y canales de contacto.
- La ubicación se ofrece como enlace que abre en Telegram o en la aplicación de mapas.
- Los campos ausentes se omiten sin mostrar vacíos ni errores.

**HU-A3 · Consultar agenda de eventos**
- **Dado** que existen eventos publicados, **cuando** abro la agenda, **entonces** veo los próximos ordenados por fecha, con lugar y enlace al detalle.
- Los eventos pasados se ocultan o se marcan como finalizados.

### Épica B — Prestador

**HU-B1 · Solicitar cuenta de prestador**
- **Dado** que envío mis datos de negocio, **entonces** se crea una cuenta en estado `Pendiente` y se notifica al administrador.
- Mientras no esté aprobada no puedo publicar; la interfaz lo indica con un mensaje claro.

**HU-B2 · Registrar y editar publicaciones propias**
- **Dado** un prestador aprobado, **cuando** creo o edito un registro, **entonces** se guarda como `Borrador` (nuevo) o pasa a `Pendiente` (existente) y se validan los campos obligatorios: nombre, municipio, categoría, descripción y al menos un canal de contacto.
- Solo veo y edito registros de mi propiedad.
- Antes de guardar recibo confirmación cuando la operación es irreversible.

**HU-B3 · Cargar imágenes**
- **Dado** un registro propio, **cuando** cargo una imagen, **entonces** se valida tipo y tamaño, se asocia al registro y aparece en la ficha una vez publicada.
- Puedo retirar imágenes propias; se recomienda al menos una para publicar.

**HU-B4 · Atender solicitudes**
- **Dado** que recibo una solicitud de reserva, **cuando** la tomo, **entonces** pasa a `En revisión`.
- **Cuando** la acepto o rechazo con motivo, **entonces** el visitante es notificado.
- Si soy prestador de confianza, las solicitudes se aceptan automáticamente, pero siguen sujetas a moderación.

### Épica C — Administración

**HU-C1 · Validar cuentas de prestador**
- **Dado** que existen cuentas `Pendiente`, **cuando** apruebo o rechazo con motivo, **entonces** el estado y el motivo quedan registrados y el solicitante es notificado.

**HU-C2 · Validar publicaciones**
- **Dado** que existen publicaciones `Pendiente`, **cuando** apruebo o rechazo con motivo, **entonces** el estado y el motivo quedan registrados y el prestador es notificado.

**HU-C3 · Gestionar municipios y categorías**
- **Dado** que creo o edito un municipio o categoría, **entonces** se valida que el nombre no se repita.
- **Dado** que intento eliminar una categoría en uso, **entonces** el sistema exige reasignar los registros antes de continuar.

**HU-C4 · Reportes básicos**
- **Dado** un rango de fechas, **cuando** consulto reportes, **entonces** veo cantidad de publicaciones pendientes, prestadores activos y solicitudes recibidas.

### Épica D — Solicitudes

**HU-D1 · Solicitud de información**
- **Dado** un registro publicado con prestador asignado, **cuando** envío una solicitud, **entonces** se guarda con mi identificador de Telegram, el registro de destino, el mensaje y la fecha.
- El prestador y/o el administrador reciben notificación.
- El prestador responde con un texto que se guarda y se envía al visitante.
- Envíos repetidos dentro de una ventana corta se agrupan o se rechazan.

**HU-D2 · Solicitud de reserva**
- **Dado** un registro publicado con prestador asignado que admite reservas, **cuando** envío una solicitud, **entonces** indico fecha deseada, cantidad de personas y observaciones; la solicitud se crea en estado `Recibida`.
- El sistema valida que la fecha deje al menos 48 horas de anticipación y que la cantidad sea mayor que cero.
- Recibo un número de radicado visible.
- La solicitud se remite al prestador para su confirmación; no se cobra ni se garantiza cupo.

**HU-D3 · Gestión de la solicitud por el prestador**
- **Dado** que recibo una solicitud, **cuando** la tomo, **entonces** pasa a `En revisión`.
- **Cuando** la acepto o rechazo con motivo, **entonces** el visitante es notificado.
- Si la fecha solicitada llega a **48 horas antes** sin respuesta, la solicitud pasa a `Vencida` y se notifica a ambas partes.

**HU-D4 · Cancelación por el visitante**
- **Dado** que mi solicitud está en `Recibida` o `En revisión`, **cuando** la cancelo, **entonces** pasa a `Cancelada` y ambas partes son notificadas.
- No se puede cancelar una solicitud ya `Aceptada` o `Vencida` desde este flujo.

**HU-D5 · Trazabilidad de solicitudes**
- Toda solicitud conserva historial de estados con fecha y responsable.
- El administrador puede consultar solicitudes por estado, municipio y rango de fechas.

### Épica E — Mini aplicaciones integradas

**HU-E1 · Galería visual**
- **Cuando** un registro tiene varias imágenes, **entonces** se abre una mini aplicación con galería navegable dentro de Telegram.
- La mini aplicación consume los mismos datos y permisos del servidor; no replica reglas de negocio.

**HU-E2 · Mapa y ubicación**
- **Cuando** el visitante elige «ver ubicación», **entonces** se muestra un mapa interactivo en mini aplicación o un enlace externo si la integración no está disponible.

**HU-E3 · Formulario largo**
- **Cuando** el registro requiere muchos campos, **entonces** se ofrece una mini aplicación con formulario por pasos, con validación en el servidor y confirmación final.

### Épica F — Asistente conversacional

**HU-F1 · Consulta libre al asistente**
- **Dado** un usuario en chat privado, **cuando** envía un mensaje libre sobre turismo en el Eje Cafetero, **entonces** el asistente responde en español con datos del catálogo.
- La respuesta es breve, útil y no inventa lugares, horarios, contactos, precios ni disponibilidad.
- Si la consulta es ambigua, el asistente pide una aclaración.
- Si no hay datos suficientes, ofrece búsqueda, destinos o agenda.
- Cuando una búsqueda no devuelve resultados, no afirma que no hay publicaciones registradas: decide si ofrece **Mis Solicitudes**, **Solicitar cuenta**, **Destinos**, **Agenda** o si pide una aclaración.

**HU-F2 · Botones contextuales**
- **Dado** un mensaje libre, **cuando** el asistente responde, **entonces** puede proponer entre una y cuatro acciones.
- El servidor valida el tipo y el identificador antes de construir los botones.
- Las acciones desconocidas o con identificadores inválidos se descartan.
- Si no queda ninguna acción válida, se agregan **Destinos** y **Agenda**.
- Cuando hay varias publicaciones, cada botón incluye el nombre y el municipio para diferenciarse.

**HU-F3 · Fallback del asistente**
- **Dado** que los proveedores del asistente fallan, agotan su cuota o devuelven una salida inválida, **entonces** el bot responde: «Ahora mismo no puedo responder esa consulta, pero no te preocupes: usa los botones para explorar destinos o revisar la agenda. 👇».
- Se muestran **Destinos** y **Agenda**; no hay reintento automático ni contacto con el administrador.
- El asistente no crea consultas ni escalamientos humanos.

**HU-F4 · Menú simplificado del visitante**
- **Dado** un visitante, **cuando** usa `/start` o `/inicio`, **entonces** recibe una bienvenida con ejemplos y sin teclado inline.
- Los comandos directos siguen disponibles.
- Prestador y administrador conservan sus menús operativos.
- El asistente ofrece botones contextuales como **Mis Solicitudes**, **Solicitar cuenta** o **Ver ficha**.

**HU-F5 · Renombrado de solicitudes**
- **`/solicitudes`** muestra siempre las solicitudes enviadas por el actor, en los tres roles.
- **`/bandeja`** muestra las recibidas: en el prestador, las de sus publicaciones; en el administrador, todas las de la plataforma.
- **`/misolicitudes`** desaparece.
- El botón conserva el texto **«Mis Solicitudes»**.

## 8. Reglas de negocio transversales

- **Validación de datos:** campos obligatorios, formatos y rangos verificados en el servidor.
- **Confirmaciones:** toda operación irreversible (archivar, eliminar, aprobar) pide confirmación explícita.
- **Trazabilidad:** se registran fecha, responsable y estado en cada cambio relevante.
- **Manejo de errores:** mensajes claros en español; toda cancelación deja el estado consistente.
- **Protección de datos:** acceso solo a información autorizada; se recoge la mínima cantidad necesaria.
- **Asistente:** responde solo con datos públicos del catálogo; no ejecuta escrituras ni inventa información. Las acciones que propone las valida el servidor.
- **Privacidad del asistente:** no se envía al proveedor del modelo el identificador de Telegram, el nombre ni los datos de sesión. No se registran conversaciones completas.
- **Indisponibilidad del asistente:** si los proveedores fallan, se ofrece navegación determinista con Destinos y Agenda; nunca se deja al usuario sin salida.

## 9. Prevención de duplicados

- **Cuenta de prestador:** única por identificador de Telegram; nombre de negocio único (normalizado) dentro de un municipio.
- **Publicaciones:** únicas por `(municipio, nombre normalizado)`; ante coincidencia se advierte y se bloquea hasta corregir.
- **Usuario:** único por identificador de Telegram.
- **Normalización:** recortar espacios, minúsculas, quitar tildes y signos antes de comparar.

## 10. Decisiones tomadas

| # | Decisión |
|---|---|
| 1 | Autoaceptación para prestadores de confianza; no garantiza cupo (opción a); siempre sujeta a moderación. |
| 2 | Vencimiento de solicitudes: 48 horas antes de la fecha pedida. |
| 3 | Una cuenta por prestador, varias publicaciones bajo ella. |
| 4 | Enlace de mapa obligatorio + mapa en mini aplicación con OpenStreetMap; atribución e identificación; autoalojar o proveedor si crece. |
| 5 | Asistente conversacional con Gemini como proveedor principal y Groq como respaldo; sin modelos locales (DA-14). |
| 6 | Sin cuota por usuario para el asistente; solo límites globales de concurrencia, tiempo y peticiones por minuto. |
| 7 | El visitante no tiene menú inline; los botones aparecen en la respuesta del asistente. |
| 8 | `/solicitudes` muestra las enviadas y `/bandeja` las recibidas; `/misolicitudes` se elimina. |
| 9 | Fallback del asistente sin reintento, con Destinos y Agenda. |

## 11. Plan y asuntos abiertos

El plan de incrementos y el registro de asuntos abiertos están en [`PLAN_DESARROLLO.md`](PLAN_DESARROLLO.md).
