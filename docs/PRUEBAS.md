# Cafetur — Plan y evidencias de pruebas

## 1. Propósito

Dejar constancia de la estrategia de pruebas, de los comandos de ejecución y del resultado final de la suite automatizada y de la validación manual en Telegram.

## 2. Estrategia

| Nivel | Qué cubre | Cómo se ejecuta |
|---|---|---|
| Unitaria | Reglas de estado, permisos, validaciones, radicado, vencimiento, acciones del asistente y etiquetas. | `pytest` |
| Integración | API, base de datos, servicios y manejadores del robot con sesiones simuladas. | `pytest` |
| Extremo a extremo | Flujos principales del robot: explorar, publicar, moderar, solicitar, atender, reportar y conversar. | Demostración manual en Telegram |
| Manual | Mini Apps, mapa, formulario, reporte visual, respaldo y asistente con proveedores reales. | Guion de demostración |

Las pruebas automatizadas usan una base SQLite temporal por caso. No llaman a Telegram ni a Gemini/Groq, y no requieren claves.

## 3. Comandos

```powershell
.venv\Scripts\pytest
.venv\Scripts\ruff check src pruebas
.venv\Scripts\ruff format --check src pruebas
```

## 4. Resultado final

- **128 pruebas aprobadas.**
- **0 fallos.**
- **1 advertencia no bloqueante:** `StarletteDeprecationWarning` por el uso de `httpx` con `TestClient`.
- `ruff check`: limpio.
- `ruff format --check`: 83 archivos ya formateados.
- Entorno: Windows, Python 3.13, SQLite temporal.
- Fecha de la ejecución: 2026-12-05.

## 5. Cobertura funcional

| Área | Archivos principales |
|---|---|
| Catálogo, fichas, municipios y eventos | `pruebas/test_catalogo.py` |
| Identidad, roles y prestadores | `pruebas/test_identidad.py` |
| Publicaciones, imágenes y estados | `pruebas/test_publicaciones.py` |
| Solicitudes, avisos y vencimiento | `pruebas/test_solicitudes.py` |
| Reportes operativos | `pruebas/test_reportes.py` |
| Seguridad y cabeceras | `pruebas/test_seguridad.py` |
| Mini Apps, `initData` y URLs | `pruebas/test_miniapp.py` |
| Robot de catálogo y comandos | `pruebas/test_robot.py`, `pruebas/test_robot_catalogo.py` |
| Robot de prestadores y publicaciones | `pruebas/test_robot_prestadores.py`, `pruebas/test_robot_publicaciones.py` |
| Robot de solicitudes y reportes | `pruebas/test_robot_solicitudes.py` |
| Asistente y proveedores simulados | `pruebas/test_asistente.py` |
| Salud, webhook de Telegram y texto | `pruebas/test_salud.py`, `pruebas/test_telegram.py`, `pruebas/test_texto.py` |

## 6. Validación manual

La validación manual sigue el [`GUION_DEMOSTRACION.md`](GUION_DEMOSTRACION.md):

1. Visitante: catálogo, ficha, galería, mapa, formulario y solicitud.
2. Prestador: cuenta, publicación, imágenes, bandeja y respuesta.
3. Administrador: aprobaciones, moderación, reportes y respaldo.
4. Asistente: consulta libre, botones contextuales, resultados vacíos y fallback.
5. Mini Apps nativas con HTTPS.
6. `/solicitudes` y `/bandeja` en los tres roles.

Cada validación humana se registra en [`AGENTES.md`](AGENTES.md).

## 7. Limitaciones conocidas

- Las pruebas automatizadas no abren Telegram ni llaman a Gemini/Groq.
- La apertura de Mini Apps nativas y el envío real de mensajes se validan manualmente.
- El respaldo se verifica manualmente; su ejecución depende del motor de base de datos y de `pg_dump` en PostgreSQL.
- Las pruebas de rendimiento y carga no forman parte de este alcance.
- La calidad de las respuestas del asistente depende del proveedor y de sus límites gratuitos.
