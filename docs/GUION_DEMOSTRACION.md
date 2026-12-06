# Cafetur — Guion de demostración

## 1. Propósito

Recorrer el flujo completo de Cafetur en una sesión corta, con evidencia verificable de cada historia de usuario. Sirve para la entrega final y para detectar regresiones antes de cada incremento.

## 2. Preparación

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[pruebas,desarrollo]"
Copy-Item .env.example .env
.venv\Scripts\alembic upgrade head
.venv\Scripts\python -m cafetur.semilla
```

Completa en `.env` el token del robot y el identificador del administrador. En desarrollo, el robot recibe actualizaciones por sondeo:

```powershell
.venv\Scripts\uvicorn cafetur.servidor:app --reload
.venv\Scripts\cafetur-robot
.venv\Scripts\cafetur-trabajador
```

Para probar las Mini Apps nativas, expón el servidor con un túnel HTTPS y configura `CAFETUR_URL_PUBLICA`:

```powershell
cloudflared tunnel --url http://localhost:8000
```

```text
CAFETUR_URL_PUBLICA=https://tu-subdominio.example
CAFETUR_PERMITIR_INIT_DATA_DEV=false
```

Para el asistente conversacional, completa en `.env` las claves de Gemini y Groq:

```text
CAFETUR_LLM_ACTIVO=true
CAFETUR_LLM_PROVEEDOR_PRINCIPAL=gemini
CAFETUR_LLM_MODELO_PRINCIPAL=gemini-3.5-flash-lite
CAFETUR_LLM_CLAVE_PRINCIPAL=...
CAFETUR_LLM_URL_PRINCIPAL=https://generativelanguage.googleapis.com/v1beta/openai
CAFETUR_LLM_PROVEEDOR_RESPALDO=groq
CAFETUR_LLM_MODELO_RESPALDO=openai/gpt-oss-120b
CAFETUR_LLM_CLAVE_RESPALDO=...
CAFETUR_LLM_URL_RESPALDO=https://api.groq.com/openai/v1
CAFETUR_LLM_MODELO_RESPALDO_2=qwen/qwen3.8-27b
```

## 3. Flujo de demostración

```mermaid
flowchart LR
    A[Visitante conversa con el asistente] --> B[Prestador solicita cuenta]
    B --> C[Administrador aprueba]
    C --> D[Prestador publica]
    D --> E[Administrador modera]
    E --> F[Visitante solicita información o reserva]
    F --> G[Prestador responde]
    G --> H[Administrador consulta reportes]
```

### 3.1 Visitante (5 minutos)

1. Abre `/start` y confirma que no hay menú inline: solo la bienvenida con ejemplos.
2. Escribe «¿Qué hacer en Salento?» y revisa la respuesta y los botones contextuales.
3. Abre una ficha y revisa descripción, horarios, dirección, contactos e imagen.
4. Abre **Galería** y **Ver mapa**; confirma que se abren como Mini Apps nativas y que el mapa muestra una sola atribución de OpenStreetMap.
5. En una ficha con prestador, usa **Pedir información** o **Reservar**.
6. Recibe el radicado `CAF-AAAA-NNNNNN` y consúltalo en `/solicitudes`.

### 3.2 Prestador (5 minutos)

1. Usa `/prestador` y solicita una cuenta con municipio y nombre de negocio.
2. Tras la aprobación, usa `/publicaciones` o `/formulario`.
3. Crea una publicación, carga hasta 8 imágenes y envíala a validación.
4. Revisa `/bandeja` y atiende las solicitudes recibidas.

### 3.3 Administrador (5 minutos)

1. Usa `/pendientes` y aprueba o rechaza la cuenta del prestador.
2. Usa `/moderar` y aprueba o rechaza la publicación.
3. Usa `/autoaceptadas` para moderar reservas autoaceptadas.
4. Usa `/bandeja` para consultar todas las solicitudes.
5. Usa `/solicitudes` para ver las solicitudes que enviaste.
6. Usa `/reportes`, abre **📊 Reporte visual** y cambia el periodo entre 7, 30 y 90 días.

### 3.4 Asistente conversacional (5 minutos)

1. Envía una consulta libre, por ejemplo «¿Qué hacer en Salento?».
2. Verifica que la respuesta use datos del catálogo y ofrezca botones como **Ver ficha** o **Ver mapa**.
3. Prueba una consulta ambigua, por ejemplo «Quiero ir a un lugar bonito», y confirma que pide aclaración.
4. Prueba una consulta fuera de alcance y confirma que redirige a destinos o agenda sin inventar datos.
5. Pregunta «¿Cómo va mi solicitud?» y abre **Mis Solicitudes**.
6. Si es posible, simula el fallo de los proveedores y confirma el mensaje «El asistente no está disponible en este momento.» con **Destinos**, **Agenda** y **Contactar admin**.
7. Pulsa **Contactar admin**, envía una consulta y confirma la recepción.
8. Cambia al rol administrador, abre `/bandeja` o `/inicio` para recibir el aviso y responde con `/responder <identificador de Telegram>`. Verifica que el usuario recibe la respuesta.

## 4. Respaldos

```powershell
.venv\Scripts\cafetur-respaldo
```

El comando crea `respaldos/respaldo-AAAAmmdd-HHMMSS/` con:

- `cafetur.db` (SQLite) o `cafetur.dump` (`pg_dump` en PostgreSQL).
- `medios/` con las imágenes cargadas.
- `respaldo.json` con fecha, motor y contenido.

Para restaurar en desarrollo:

1. Detén el servidor y el robot.
2. Reemplaza la base por el archivo del respaldo.
3. Copia `medios/` sobre el directorio configurado.
4. Aplica `alembic upgrade head` y vuelve a iniciar los procesos.

## 5. Revisión de seguridad

- Las rutas sensibles exigen `X-Telegram-Init-Data` firmado; sin firma responden `401`.
- El rol se evalúa en el servidor con `permisos.py`; la interfaz solo lo refleja.
- En producción se ocultan `/docs`, `/redoc` y `/openapi.json`.
- Las respuestas incluyen CSP, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy` y HSTS en producción.
- Las Mini Apps solo pueden incrustarse desde Telegram, nunca desde terceros.
- `/api/v1/dev/init-data` solo existe en desarrollo y se desactiva con `CAFETUR_PERMITIR_INIT_DATA_DEV=false`.
- Se limita a 10 el número de solicitudes abiertas por usuario para evitar abuso.
- El asistente no recibe el identificador de Telegram ni `initData`; solo el texto y el contexto público del catálogo.
- Las acciones del asistente se validan contra una lista permitida y los identificadores se comprueban en la base de datos.
- El asistente no ejecuta escrituras y su fallback no deja al usuario sin salida.
- Los secretos, incluidas las claves de Gemini y Groq, viven en `.env`, fuera del repositorio.

## 6. Cierre

```powershell
.venv\Scripts\pytest
.venv\Scripts\ruff check src pruebas
.venv\Scripts\ruff format --check src pruebas
```

La demostración se considera completa cuando pasan las pruebas y el estudiante valida el recorrido. La evidencia se registra en [`AGENTES.md`](AGENTES.md).
