# Cafetur — Registro de decisiones de arquitectura

## 1. Propósito

Registrar las decisiones de arquitectura ratificadas, junto con su contexto, las alternativas evaluadas y sus consecuencias. Es un anexo de soporte de la especificación técnica.

## 2. Formato

Cada decisión incluye: identificador, título, estado, contexto, decisión, alternativas y consecuencias. Las decisiones abiertas o aún no ratificadas se registran en [`PLAN_DESARROLLO.md`](PLAN_DESARROLLO.md).

## 3. Resumen

| N.º | Decisión | Estado |
|---|---|---|
| DA-01 | Monolito modular en dos procesos | Ratificada |
| DA-02 | PostgreSQL con SQLAlchemy y Alembic | Ratificada |
| DA-03 | API REST/JSON versión `/api/v1`, rutas en español | Ratificada |
| DA-04 | Webhook en producción y sondeo en desarrollo | Ratificada |
| DA-05 | Identidad por Telegram con ficha firmada | Ratificada |
| DA-06 | Bandeja de salida para avisos | Ratificada |
| DA-07 | Trabajador con planificador para vencimientos | Ratificada |
| DA-08 | Medios tras adaptador; disco local en el curso | Ratificada |
| DA-09 | Mini aplicación estática sin compilación | Ratificada |
| DA-10 | Mapas de OpenStreetMap en el cliente | Ratificada |
| DA-11 | Administración solo por Telegram | Ratificada |
| DA-12 | Notificaciones solo por Telegram en el primer incremento | Ratificada |
| DA-13 | Respaldo local con `pg_dump` y copia de medios | Ratificada |
| DA-14 | Asistente con Gemini principal y Groq de respaldo | Ratificada |

## 4. Detalle

### DA-01 · Monolito modular en dos procesos

- **Estado:** Ratificada.
- **Contexto:** equipo pequeño, proyecto de curso, necesidad de transacciones simples y bajo costo operativo.
- **Decisión:** un solo código organizado por dominios, ejecutado en dos procesos: **web** (API, webhook y estáticos) y **trabajador** (cola y planificador).
- **Alternativas:** microservicios (sobrecarga operativa); sin servidor (arranques en frío y conexiones).
- **Consecuencias:** despliegue simple; la escala es por unidad; se puede separar un dominio más adelante.

### DA-02 · PostgreSQL con SQLAlchemy y Alembic

- **Estado:** Ratificada.
- **Contexto:** datos relacionales con integridad, unicidad normalizada y auditoría.
- **Decisión:** PostgreSQL como base de datos; SQLAlchemy para el acceso; Alembic para migraciones.
- **Alternativas:** MySQL; MongoDB.
- **Consecuencias:** restricciones e índices sólidos; migraciones versionadas.

### DA-03 · API REST/JSON versión `/api/v1`, rutas en español

- **Estado:** Ratificada.
- **Contexto:** una sola interfaz para robot y mini aplicaciones; idioma único.
- **Decisión:** API REST con JSON, versionada en `/api/v1`, con rutas y mensajes en español.
- **Alternativas:** GraphQL.
- **Consecuencias:** resultados cacheables y fáciles de documentar; menos flexibilidad que GraphQL.

### DA-04 · Webhook en producción y sondeo en desarrollo

- **Estado:** Ratificada.
- **Contexto:** Telegram debe entregar actualizaciones de forma confiable; el desarrollo no debe requerir dominio público.
- **Decisión:** **webhook** con token secreto en producción; **sondeo** en desarrollo.
- **Alternativas:** solo sondeo; solo webhook.
- **Consecuencias:** producción eficiente y desarrollo sencillo; requiere túnel solo si se prueba webhook en local.

### DA-05 · Identidad por Telegram con ficha firmada

- **Estado:** Ratificada.
- **Contexto:** no se deben construir cuentas con contraseña para el primer incremento.
- **Decisión:** la identidad proviene de Telegram. La mini aplicación valida `initData` y recibe una ficha firmada de corta duración; el robot verifica el token secreto del webhook.
- **Alternativas:** cuentas propias con contraseña.
- **Consecuencias:** menos fricción y menos datos sensibles; dependencia de Telegram para iniciar sesión.

### DA-06 · Bandeja de salida para avisos

- **Estado:** Ratificada.
- **Contexto:** un envío directo puede perderse si Telegram falla.
- **Decisión:** guardar el aviso en una tabla de salida dentro de la misma transacción; el trabajador lo envía y reintenta.
- **Alternativas:** envío directo.
- **Consecuencias:** avisos duraderos y reintentables; una tabla y un proceso más.

### DA-07 · Trabajador con planificador para vencimientos

- **Estado:** Ratificada.
- **Contexto:** las solicitudes vencen 48 horas antes de la fecha pedida.
- **Decisión:** el trabajador revisa periódicamente las solicitudes abiertas y las pasa a `vencida`.
- **Alternativas:** tarea externa del sistema operativo.
- **Consecuencias:** lógica centralizada; requiere que el trabajador esté en ejecución.

### DA-08 · Medios tras adaptador; disco local en el curso

- **Estado:** Ratificada.
- **Contexto:** imágenes con posible crecimiento y cambio de proveedor.
- **Decisión:** encapsular el almacenamiento tras un adaptador; usar disco local en el curso y permitir un servicio compatible con S3 después.
- **Alternativas:** guardar en la base de datos.
- **Consecuencias:** migración sencilla; el respaldo debe incluir los archivos.

### DA-09 · Mini aplicación estática sin compilación

- **Estado:** Ratificada.
- **Contexto:** galería, mapa y formularios largos; simplicidad para el primer incremento.
- **Decisión:** mini aplicación en HTML, CSS y JavaScript con módulos nativos, sin paso de compilación.
- **Alternativas:** marco con compilación.
- **Consecuencias:** cero herramientas de construcción; se prevé migrar si la complejidad crece.

### DA-10 · Mapas de OpenStreetMap en el cliente

- **Estado:** Ratificada.
- **Contexto:** ubicación de publicaciones y límites del servidor público de mosaicos.
- **Decisión:** enlace de mapa obligatorio y mapa interactivo con OpenStreetMap en la mini aplicación; la dirección del proveedor de mosaicos es configurable; atribución visible.
- **Alternativas:** proxy propio de mosaicos desde el inicio.
- **Consecuencias:** sin costo inicial; si crece el tráfico, se autoalojan los mosaicos o se contrata un proveedor.

### DA-11 · Administración solo por Telegram

- **Estado:** Ratificada.
- **Contexto:** evitar un panel web adicional en el primer incremento.
- **Decisión:** la administración se realiza por el robot y la mini aplicación; no hay panel web aparte.
- **Alternativas:** panel web administrativo.
- **Consecuencias:** menos superficie que mantener; algunas tareas masivas pueden ser menos cómodas.

### DA-12 · Notificaciones solo por Telegram en el primer incremento

- **Estado:** Ratificada.
- **Contexto:** simplicidad y un solo canal.
- **Decisión:** los avisos se envían únicamente por Telegram; el correo queda como asunto abierto.
- **Alternativas:** correo desde el inicio.
- **Consecuencias:** menor costo; los usuarios sin Telegram no reciben avisos.

### DA-13 · Respaldo local con `pg_dump` y copia de medios

- **Estado:** Ratificada.
- **Contexto:** el proyecto de curso usa PostgreSQL en producción y SQLite en desarrollo; el respaldo debe cubrir la base y las imágenes.
- **Decisión:** el comando `cafetur-respaldo` crea una carpeta por ejecución con la base (`pg_dump` en PostgreSQL, copia del archivo en SQLite), una copia de `medios/` y un manifiesto `respaldo.json`. La restauración es manual y documentada.
- **Alternativas:** respaldo administrado del proveedor; volcado lógico sin medios.
- **Consecuencias:** respaldo reproducible y portable; requiere programar el comando en producción y coordinar la restauración con los procesos detenidos.

### DA-14 · Asistente con Gemini principal y Groq de respaldo

- **Estado:** Ratificada.
- **Contexto:** se requiere un asistente que responda mensajes libres sobre turismo, con buena calidad en español y bajo costo para un proyecto de curso.
- **Decisión:** usar Gemini `gemini-3.5-flash-lite` como proveedor principal, Groq `openai/gpt-oss-120b` como respaldo y Groq `qwen/qwen3.8-27b` como segundo respaldo. Sin modelos locales. Sin cuota por usuario; solo límites globales de concurrencia, tiempo y peticiones por minuto. El fallback no reintenta y ofrece contacto con el administrador.
- **Alternativas:** OpenCode Go (orientado a agentes de codificación y con monitoreo de abuso), OpenAI o Anthropic (mayor costo), modelos gratuitos de OpenCode Console (limitados a OpenCode y con posibles usos de datos), modelos locales (descartados por hardware y operación).
- **Consecuencias:** dependencia de capas gratuitas con límites y catálogos cambiantes; se necesita una abstracción de proveedor, métricas, aviso de privacidad y un fallback determinista. No hay cambios de esquema: las consultas al administrador usan `AVISO_SALIDA`.

## 5. Enlaces

- Especificación técnica: [`ESPECIFICACION_TECNICA.md`](ESPECIFICACION_TECNICA.md)
- Plan y asuntos abiertos: [`PLAN_DESARROLLO.md`](PLAN_DESARROLLO.md)
