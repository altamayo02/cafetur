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

## 3. Flujo de demostración

```mermaid
flowchart LR
    A[Visitante explora] --> B[Prestador solicita cuenta]
    B --> C[Administrador aprueba]
    C --> D[Prestador publica]
    D --> E[Administrador modera]
    E --> F[Visitante solicita información o reserva]
    F --> G[Prestador responde]
    G --> H[Administrador consulta reportes]
```

### 3.1 Visitante (5 minutos)

1. Abre el robot y usa `/destinos`.
2. Elige un municipio y navega atractivos, establecimientos, rutas y eventos.
3. Abre una ficha y revisa descripción, horarios, dirección, contactos e imagen.
4. Abre **Galería** y **Ver mapa**; confirma que se abren como Mini Apps nativas y que el mapa muestra una sola atribución de OpenStreetMap.
5. En una ficha con prestador, usa **Pedir información** o **Reservar**.
6. Recibe el radicado `CAF-AAAA-NNNNNN` y consúltalo en `/misolicitudes`.

### 3.2 Prestador (5 minutos)

1. Usa `/prestador` y solicita una cuenta con municipio y nombre de negocio.
2. Tras la aprobación, usa `/publicaciones` o `/formulario`.
3. Crea una publicación, carga hasta 8 imágenes y envíala a validación.
4. Revisa `/bandeja` y atiende las solicitudes recibidas.

### 3.3 Administrador (5 minutos)

1. Usa `/pendientes` y aprueba o rechaza la cuenta del prestador.
2. Usa `/moderar` y aprueba o rechaza la publicación.
3. Usa `/autoaceptadas` para moderar reservas autoaceptadas.
4. Usa `/solicitudes` para consultar todas las solicitudes.
5. Usa `/reportes`, abre **📊 Reporte visual** y cambia el periodo entre 7, 30 y 90 días.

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
- Los secretos viven en `.env`, fuera del repositorio.

## 6. Cierre

```powershell
.venv\Scripts\pytest
.venv\Scripts\ruff check src pruebas
.venv\Scripts\ruff format --check src pruebas
```

La demostración se considera completa cuando pasan las pruebas y el estudiante valida el recorrido. La evidencia se registra en [`AGENTES.md`](AGENTES.md).
