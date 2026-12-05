# Cafetur — Especificación técnica

## 1. Propósito

Describir la arquitectura, los componentes, las integraciones y las decisiones técnicas de Cafetur, en coherencia con la especificación funcional y el modelo de datos.

**Estado:** arquitectura ratificada. El detalle de cada decisión está en [`DECISIONES_ARQUITECTURA.md`](DECISIONES_ARQUITECTURA.md); el plan y los asuntos pendientes, en [`PLAN_DESARROLLO.md`](PLAN_DESARROLLO.md).

## 2. Principios de diseño

- **El servidor manda.** Autenticación, autorización, validación, persistencia y reglas de negocio viven en el servidor; la interfaz del robot y las mini aplicaciones son solo clientes.
- **Un solo dominio.** Robot, mini aplicaciones y panel administrativo consumen la misma interfaz de programación.
- **Idioma único.** Documentación, mensajes, nombres de tablas, rutas y código en español.
- **Trazabilidad por defecto.** Todo cambio de estado relevante se audita.
- **Proveedores sustituibles.** Mapas, almacenamiento y mensajería se encapsulan tras adaptadores.

## 3. Arquitectura general

```mermaid
flowchart TB
    subgraph TG[Telegram]
        U[Usuario]
        ROB[Robot]
        MINI[Mini aplicación]
    end
    subgraph SRV[Servidor de Cafetur]
        API[Interfaz de programación]
        SES[Servicio de sesión]
        DOM[Lógica de negocio]
        MED[Servicio de medios]
        REP[Servicio de reportes]
    end
    BD[(Base de datos)]
    ARC[(Almacén de archivos)]
    MAP[OpenStreetMap]
    U --> ROB --> API
    U --> MINI --> API
    API --> SES
    API --> DOM
    DOM --> BD
    DOM --> MED --> ARC
    REP --> BD
    MINI --> MAP
```

## 4. Componentes

| Componente | Responsabilidad |
|---|---|
| Robot de Telegram | Menús, botones, formularios conversacionales, notificaciones. |
| Mini aplicaciones | Galería, mapa y formularios largos; consumen la interfaz de programación. |
| Interfaz de programación | Punto único de entrada; valida sesión y autorización. |
| Servicio de sesión | Vincula el identificador de Telegram con el usuario y resuelve su rol; valida la firma de las mini aplicaciones. |
| Control de acceso | Matriz de capacidades por rol y verificación de propiedad de los recursos. |
| Lógica de negocio | Catálogo, publicaciones, solicitudes, validación y estados. |
| Servicio de medios | Carga, validación y entrega de imágenes. |
| Servicio de reportes | Consultas agregadas por rango de fechas. |
| Trabajador | Planificador de vencimientos y entrega reintentable de la bandeja de salida. |
| Base de datos | Persistencia relacional. |
| Almacén de archivos | Imágenes y documentos. |

## 5. Pila tecnológica propuesta

| Capa | Tecnología | Motivo |
|---|---|---|
| Lenguaje | Python 3.12 | Ecosistema maduro para robots y servidores. |
| Servidor | FastAPI | Rápido, tipado y con documentación automática. |
| Robot | aiogram 3 | Asíncrono y alineado con Telegram. |
| Base de datos | PostgreSQL 16 | Relacional, sólida, con tipos y restricciones. |
| Acceso a datos | SQLAlchemy 2 + Alembic | Modelo claro y migraciones versionadas. |
| Caché y colas | Redis | Sesiones temporales y tareas diferidas. |
| Contenedores | Docker + Compose | Entornos reproducibles. |
| Pruebas | pytest + httpx | Pruebas unitarias y de integración. |

> Pila ratificada en [`DECISIONES_ARQUITECTURA.md`](DECISIONES_ARQUITECTURA.md). Puede sustituirse manteniendo los principios de la sección 2.

## 6. Integración con Telegram

```mermaid
sequenceDiagram
    participant U as Usuario
    participant R as Robot
    participant S as Servidor
    participant P as Prestador
    participant A as Administrador
    U->>R: solicitud de reserva
    R->>S: crear solicitud
    S-->>U: número de radicado
    S->>P: notificación
    alt prestador de confianza
        S->>U: aceptada automáticamente
        S->>A: aviso para moderación
    else prestador normal
        P->>S: aceptar o rechazar con motivo
        S-->>U: resultado
    end
```

- El robot recibe la actualización de Telegram, verifica la firma y delega en el servidor.
- Las acciones sensibles exigen confirmación explícita.
- Las notificaciones se envían por el robot; si falla el envío, se reintenta.

## 7. Seguridad y autorización

```mermaid
flowchart LR
    T[Identificador de Telegram] --> F[Verificar firma de Telegram]
    F --> US[Buscar usuario]
    US --> RO[Resolver rol]
    RO --> AU[Autorizar acción]
    AU -->|permitido| EJ[Ejecutar]
    AU -->|denegado| ER[Rechazar y registrar]
```

- Cada petición se autentica con la identidad de Telegram verificada.
- En el robot, la identidad es el identificador de Telegram del remitente. En las mini aplicaciones, el cliente envía `initData` firmado y el servidor verifica la firma HMAC-SHA256 con el token del robot.
- La autorización se evalúa por rol y por propiedad del recurso. La matriz de capacidades vive en `permisos.py` y los servicios la consultan antes de actuar; la interfaz solo refleja lo permitido.
- El administrador se designa con `CAFETUR_IDENTIFICADOR_ADMINISTRADOR`; nadie más puede aprobar prestadores.
- Los secretos se guardan fuera del repositorio.
- Se registran intentos denegados para auditoría.
- Las respuestas agregan `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy` y una política de contenido que solo permite los orígenes necesarios (Telegram y Leaflet). En producción se agrega HSTS.
- La API y el panel de documentación no se publican en producción: `/docs`, `/redoc` y `/openapi.json` responden `404`. Las Mini Apps solo aceptan ser incrustadas por Telegram.
- `/api/v1/dev/init-data` firma una sesión de administrador solo en desarrollo y se desactiva con `CAFETUR_PERMITIR_INIT_DATA_DEV=false`.
- Cada usuario puede mantener como máximo 10 solicitudes abiertas; el servicio rechaza nuevas creaciones por encima de ese límite.

## 8. Mini aplicaciones

```mermaid
sequenceDiagram
    participant T as Telegram
    participant M as Mini aplicación
    participant S as Servidor
    T->>M: abre con initData firmado
    M->>S: GET /api/v1/publicaciones/{id}
    S-->>M: datos, imágenes y coordenadas
    M->>S: POST /api/v1/publicaciones
    S->>S: valida initData, permisos y campos
    S-->>M: borrador creado
```

- Se sirven como archivos estáticos en `/mini` desde `CAFETUR_DIRECTORIO_MINIAPP`.
- **Galería:** consume la API pública, navega imágenes con miniaturas, teclado y gestos.
- **Mapa:** Leaflet con mosaicos de OpenStreetMap, marcador y una única atribución visible en el control de Leaflet. En el caso normal no ofrece un botón externo; solo muestra un enlace de respaldo, con su propia atribución, si faltan coordenadas o el mapa interactivo no carga.
- **Formulario largo:** pasos para tipo, municipio, categoría, datos, contactos e imágenes posteriores; valida en el servidor con la misma API de publicaciones. El navegador solo ofrece validaciones básicas.
- **Reportes:** `reportes.html` muestra tarjetas de publicaciones pendientes y publicadas, prestadores activos y solicitudes recibidas, con selector de 7, 30 o 90 días y desglose por estado. Consume `GET /api/v1/reportes` con `initData` firmado y solo responde al administrador.
- **Identidad:** la mini aplicación envía `Telegram.WebApp.initData` en `X-Telegram-Init-Data`; el servidor aplica la misma validación HMAC y la misma matriz de permisos.
- **Controles nativos:** `BackButton` en todas las páginas, `MainButton` en el formulario, colores del tema, háptica y `openLink` para abrir OpenStreetMap fuera de la mini app. Dentro de Telegram no se muestran botones de cierre duplicados; la X HTML solo queda como respaldo en el navegador. La dirección se muestra en el popup de Leaflet.
- **Desarrollo:** `/api/v1/dev/init-data` firma una sesión del administrador solo en `entorno=desarrollo`, para probar desde el navegador. Se desactiva con `CAFETUR_PERMITIR_INIT_DATA_DEV=false`; en producción responde 404.
- **HTTPS:** Telegram exige HTTPS para `web_app` y abre la mini app dentro de Telegram. Con una URL HTTP válida el robot muestra un enlace marcado como externo; con `localhost`, `127.0.0.1` o una URL inválida omite los botones para no romper la ficha. Para validar de forma nativa se usa un túnel HTTPS.
- No replican reglas de negocio; toda validación y persistencia ocurre en el servidor.

## 9. Mapas

- **Base obligatoria:** enlace de ubicación que abre en Telegram o en la aplicación de mapas del dispositivo.
- **Mejora:** mapa interactivo con OpenStreetMap dentro de una mini aplicación.
- **Atribución:** «© colaboradores de OpenStreetMap», enlazando a `https://www.openstreetmap.org/copyright`, e indicando la licencia ODbL.
- **Límites:** el servidor público de mosaicos es de mejor esfuerzo; no admite tráfico comercial intensivo ni descarga masiva. Si Cafetur crece, se autoalojan los mosaicos o se contrata un proveedor.
- **Adaptador:** la dirección del proveedor de mosaicos se configura, no se codifica en el cliente.

## 10. Flujo de validación de publicaciones

```mermaid
sequenceDiagram
    participant P as Prestador
    participant S as Servidor
    participant A as Administrador
    P->>S: enviar publicación
    S->>S: validar campos y duplicados
    alt datos válidos
        S->>A: notificar pendiente
        A->>S: aprobar o rechazar con motivo
        S-->>P: notificar resultado
        S->>S: registrar transición
    else datos inválidos
        S-->>P: devolver errores
    end
```

Reglas implementadas en el servicio de publicaciones:

- **Máquina de estados:** `borrador → pendiente`, `pendiente → publicado | rechazado`, `rechazado → pendiente`, `publicado → pendiente | archivado`; `archivado` es terminal. Cada transición queda en `HISTORIAL_ESTADO` con su responsable y motivo.
- **Autorización:** el prestador aprobado gestiona solo sus publicaciones; el administrador ve todas, aprueba, rechaza y archiva. Las rutas y el robot consultan la matriz de permisos antes de actuar.
- **Duplicados:** el nombre normalizado es único por municipio en cualquier estado, incluidos borradores y publicaciones archivadas.
- **Edición:** un borrador sigue en borrador y una publicación pendiente sigue pendiente; editar una publicada o rechazada la devuelve a `pendiente` para una nueva revisión.
- **Imágenes:** máximo 8 por publicación, con una principal; al retirar la principal se promueve la siguiente. Se aceptan direcciones `http(s)` o rutas `/medios/<archivo>`.
- **Medios (DA-08):** el adaptador local guarda las fotos en `CAFETUR_DIRECTORIO_MEDIOS`, las sirve en `/medios` y rechaza formatos distintos de JPG, PNG o WebP o archivos de más de 5 MB. El robot descarga la foto de Telegram y la envía después con `FSInputFile`.

## 11. Flujo de solicitudes, avisos y vencimiento

La reserva sigue esta máquina de estados; la información solo añade `respondida` y no usa autoaceptación ni vencimiento.

```mermaid
stateDiagram-v2
    [*] --> Recibida
    Recibida --> EnRevision: el prestador la toma
    Recibida --> AceptadaAuto: prestador de confianza
    Recibida --> Cancelada: cancela el visitante
    Recibida --> Vencida: plazo cumplido
    EnRevision --> Aceptada: el prestador acepta
    EnRevision --> Rechazada: el prestador rechaza
    EnRevision --> Cancelada: cancela el visitante
    EnRevision --> Vencida: plazo cumplido
    AceptadaAuto --> Aceptada: moderación conforme
    AceptadaAuto --> Anulada: moderación revierte
```

- **Radicado:** formato `CAF-AAAA-NNNNNN`, secuencial por año. El servicio calcula el siguiente número y reintenta dentro de una transacción anidada si otro proceso tomó el mismo valor; la unicidad la garantiza la base de datos.
- **Información:** la solicitud pasa por `recibida → en_revision → respondida` o `rechazada`. El prestador escribe un texto que se guarda en `respuesta` y se envía al visitante. No se autoacepta ni vence.
- **Validación de reservas:** la publicación debe estar `publicado` y no pertenecer al solicitante; la fecha debe dejar al menos 48 horas de anticipación y la cantidad debe estar entre 1 y 100. `vence_en` se calcula como 48 horas antes del final del día deseado en `CAFETUR_ZONA_HORARIA`. Si el plazo ya venció, la creación se rechaza con la fecha mínima.
- **Duplicados:** una misma persona no puede abrir dos solicitudes del mismo tipo sobre la misma publicación dentro de una ventana de 30 minutos si la anterior sigue abierta.
- **Autoaceptación:** solo aplica a reservas de publicaciones de prestadores aprobados con `confianza`; el estado queda en `aceptada_auto` y el administrador lo confirma como `aceptada` o lo revierte como `anulada` con motivo.
- **Cancelación:** el visitante solo cancela solicitudes `recibida` o `en_revision`; una solicitud aceptada, rechazada o vencida no se cancela desde este flujo.
- **Vencimiento (DA-07):** el trabajador revisa las solicitudes abiertas y pasa a `vencida` las reservas cuyo plazo ya expiró; avisa al visitante y al prestador.
- **Bandeja de salida (DA-06):** cada aviso se guarda en `aviso_salida` dentro de la misma transacción que el cambio de estado. El trabajador los entrega por Telegram, reintenta hasta cinco veces y conserva el error para diagnóstico.
- **Trazabilidad:** cada transición de solicitud genera una fila en `historial_estado` con estado anterior, nuevo, responsable y motivo cuando aplique.
- **Rutas:** `POST /api/v1/solicitudes`, `GET /api/v1/solicitudes/mias`, `/bandeja`, `/todas` y `/resumen`, además de `/{id}` y las acciones `cancelar`, `tomar`, `responder`, `responder-informacion` y `moderar`. La consulta `/todas` admite filtros por estado, municipio, publicación y rango de fechas.
- **Rol simulado del robot (desarrollo):** `CAFETUR_ROL_VISIBLE` fija el rol inicial del administrador y `/rol` lo cambia en caliente. Una compuerta de aiogram bloquea los comandos, botones y callbacks que pertenecen a otro rol antes de llegar al manejador. El estado conversacional se limpia al cambiar de rol.
- **Avisos por rol (desarrollo):** cada aviso guarda `rol_destino`. El trabajador deja pendientes los avisos del administrador y el robot entrega solo los que coinciden con su rol simulado; al cambiar de rol se entregan los pendientes. En producción se entregan todos.
- **Solicitudes y prestador:** solo las publicaciones con `prestador_id` admiten solicitudes. El robot oculta los botones y el servicio rechaza la creación como defensa de la API.
- **Autosolicitudes (desarrollo):** en `entorno=desarrollo` el prestador puede solicitar su propia publicación para probar el ciclo completo; la confirmación incluye una advertencia `[DEV]`. En producción se bloquea.

## 12. Reportes operativos y respaldos

```mermaid
flowchart LR
    A[Administrador] --> B[GET /api/v1/reportes]
    A --> C[/reportes]
    B --> D[Servicio de reportes]
    C --> D
    D --> E[(Base de datos)]
    D --> F[Conteos por rango y estado]
```

- **Contrato:** `ReporteOperativo` devuelve publicaciones pendientes y publicadas, prestadores activos, solicitudes recibidas y el desglose por estado.
- **Rango:** por defecto los últimos 30 días; máximo 366. La fecha inicial no puede superar la final. Los conteos de publicaciones y prestadores son actuales; las solicitudes se filtran por fecha de creación.
- **Permiso:** exige la capacidad `consultar_reportes`, exclusiva del administrador, tanto en la API como en el robot.
- **Robot:** `/reportes` muestra el resumen y permite cambiar entre 7, 30 y 90 días con botones. Con HTTPS agrega **📊 Reporte visual**, que abre `reportes.html` como Mini App nativa; con HTTP lo marca como enlace externo y con localhost lo omite.
- **Mini App:** las tarjetas y el desglose por estado se calculan con el mismo contrato; las fechas se interpretan en `America/Bogota`. La X solo aparece en el navegador y dentro de Telegram se usa el `BackButton`.
- **Respaldos:** `cafetur-respaldo` crea una carpeta con la base de datos, los medios y un manifiesto `respaldo.json`. En SQLite copia el archivo; en PostgreSQL usa `pg_dump --format=custom`. El directorio se configura con `CAFETUR_DIRECTORIO_RESPALDOS`.
- **Restauración:** se detienen los procesos, se reemplaza la base, se copian los medios, se aplica `alembic upgrade head` y se reinicia. La copia es consistente porque se toma con los procesos detenidos o con `pg_dump`.

## 13. Despliegue

```mermaid
flowchart LR
    DEV[Desarrollo] --> REP[Repositorio]
    REP --> CI[Integración continua]
    CI --> IMG[Imágenes de contenedor]
    IMG --> APP[Servidor de aplicación]
    IMG --> ROB[Proceso del robot]
    IMG --> TRA[Proceso del trabajador]
    APP --> BD[(Base de datos)]
    APP --> ARC[(Almacén de archivos)]
    ROB --> APP
    TRA --> BD
    TRA --> TG[Telegram]
```

- **Desarrollo:** contenedores locales con Compose; el trabajador se ejecuta con `cafetur-trabajador` o el servicio correspondiente en Compose.
- **Producción:** un servidor de aplicación, un proceso de robot, un proceso de trabajador y una base de datos administrada.
- **Migraciones:** se aplican antes de iniciar la nueva versión.
- **Copias de seguridad:** diarias de la base de datos y del almacén de archivos con `cafetur-respaldo`; en producción se programan con el planificador del sistema o un cron externo.

## 14. Requisitos no funcionales

| Categoría | Requisito |
|---|---|
| Idioma | Interfaz y mensajes en español. |
| Rendimiento | Respuesta menor a 1 segundo en consultas de catálogo. |
| Disponibilidad | Servicio continuo; notificaciones reintentables. |
| Seguridad | Autorización en el servidor y secretos fuera del repositorio. |
| Privacidad | Mínima recolección de datos y acceso autorizado. |
| Observabilidad | Registro de errores y de transiciones de estado. |
| Mantenibilidad | Módulos por dominio, migraciones versionadas y pruebas. |

## 15. Plan y asuntos abiertos

El plan de incrementos y el registro de asuntos abiertos están en [`PLAN_DESARROLLO.md`](PLAN_DESARROLLO.md). Las decisiones de arquitectura ratificadas están en [`DECISIONES_ARQUITECTURA.md`](DECISIONES_ARQUITECTURA.md).
