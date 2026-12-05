# Cafetur — Evidencias del uso de agentes

## 1. Propósito

Dejar constancia verificable del uso de agentes de inteligencia artificial en el proyecto, conforme a lo exigido en la definición del proyecto.

## 2. Reglas

- Cada uso relevante se registra como una fila.
- La validación la realiza siempre una persona; no se registra como validado lo que no se revisó.
- Se describe el contexto suficiente para reproducir la tarea.
- No se incluyen datos personales ni secretos.

## 3. Estructura del registro

| Campo | Descripción |
|---|---|
| Identificador del agente | Nombre o código del agente. |
| Fecha | Cuándo se realizó la tarea. |
| Tarea asignada | Qué se le pidió. |
| Contexto suministrado | Documentos e instrucciones entregados. |
| Resultado obtenido | Qué produjo el agente. |
| Validación del estudiante | Qué se aceptó, corrigió o rechazó. |
| Evidencia | Enlace o ruta al artefacto resultante. |

## 4. Registro

| Identificador del agente | Fecha | Tarea asignada | Contexto suministrado | Resultado obtenido | Validación del estudiante | Evidencia |
|---|---|---|---|---|---|---|
| OpenCode — agente de especificación | 2026-12-03 | Redactar especificaciones funcional y técnica, modelo de datos, decisiones y plan | `docs/NEGOCIO.md` y decisiones acordadas en conversación | Documentos de especificación, modelo, decisiones y plan, con diagramas en Mermaid | Pendiente de validación del estudiante | `docs/ESPECIFICACION_FUNCIONAL.md`, `docs/ESPECIFICACION_TECNICA.md`, `docs/MODELO_DE_DATOS.md`, `docs/DECISIONES_ARQUITECTURA.md`, `docs/PLAN_DESARROLLO.md` |
| OpenCode — agente de codificación | 2026-12-03 | Implementar el incremento 0 (cimientos) | Plan de desarrollo, especificación técnica y modelo de datos | Servidor FastAPI con `/` y `/salud`, migración inicial de municipios, robot de Telegram, pruebas y contenedores | Validado por el estudiante el 2026-12-04 | `src/`, `migraciones/`, `pruebas/`, `compose.yaml` |
| OpenCode — agente de codificación | 2026-12-03 | Implementar el incremento 1 (catálogo público) | Plan de desarrollo, especificaciones funcional y técnica, modelo de datos y decisiones de arquitectura | Modelos de categoría, publicación y detalles; migración `0002`; API `/api/v1`; exploración y fichas en el robot; datos de demostración y 39 pruebas | Validado por el estudiante el 2026-12-03 | `src/cafetur/`, `migraciones/versions/0002_crear_catalogo_publico.py`, `pruebas/`, `src/cafetur/semilla.py` |
| OpenCode — agente de codificación | 2026-12-03 | Ajustar la agenda del robot tras una revisión del estudiante | Observación del estudiante sobre la información repetida entre el mensaje y los botones | Botones de la agenda solo con el nombre del evento, aviso cuando hay más de 20 eventos y tres pruebas nuevas | Validado por el estudiante el 2026-12-04 | `src/cafetur/robot/catalogo.py`, `pruebas/test_robot_catalogo.py` |
| OpenCode — agente de codificación | 2026-12-03 | Implementar el incremento 2 (identidad y prestadores) | Plan de desarrollo, especificación funcional (épicas B y C), modelo de datos y decisiones de arquitectura | Modelos de usuario y prestador; migración `0003`; matriz de permisos; servicio de identidad; validación de `initData`; rutas `/api/v1/yo` y `/api/v1/prestadores/solicitud`; flujo de solicitud y aprobación en el robot; datos de demostración y 54 pruebas | Validado por el estudiante el 2026-12-05 | `src/cafetur/permisos.py`, `src/cafetur/servicios/identidad.py`, `src/cafetur/robot/prestadores.py`, `migraciones/versions/0003_crear_identidad_y_prestadores.py`, `pruebas/test_identidad.py` |
| OpenCode — agente de codificación | 2026-12-04 | Corregir el bloqueo del flujo de prestador reportado por el estudiante | Reporte: «Salgo como Visitante y cuando elijo un municipio para ser prestador se atasca» | El contexto FSM se inyecta en aiogram con el nombre `state`; los manejadores usaban `estado` y lanzaban `TypeError`. Se renombró el parámetro en los cinco manejadores y se agregaron tres pruebas de regresión que ejecutan el flujo completo con una sesión de Telegram falsa; 57 pruebas pasan | Validado por el estudiante el 2026-12-05 | `src/cafetur/robot/prestadores.py`, `pruebas/test_robot_prestadores.py` |
| OpenCode — agente de codificación | 2026-12-05 | Implementar el incremento 3 (publicaciones propias, imágenes y máquina de estados) | Plan de desarrollo, especificación funcional (HU-B2, HU-B3 y HU-C2), modelo de datos y decisiones de arquitectura | Servicio de publicaciones con máquina de estados, validaciones, duplicados, imágenes e historial; migración `0004`; rutas REST de gestión y moderación; flujos del robot para prestadores y administrador; adaptador local de medios montado en `/medios`; 69 pruebas | Validado por el estudiante el 2026-12-05 | `src/cafetur/servicios/publicaciones.py`, `src/cafetur/rutas/publicaciones.py`, `src/cafetur/robot/publicaciones.py`, `migraciones/versions/0004_crear_historial_estado.py`, `pruebas/test_publicaciones.py`, `pruebas/test_robot_publicaciones.py` |
| OpenCode — agente de codificación | 2026-12-05 | Publicar el menú de comandos en Telegram y corregir el comando de moderación | Reporte del estudiante: `/publicaciones` no aparece en el menú ni se reconoce; `/pendientes-publicaciones` usa guion medio y Telegram no lo interpreta bien | Módulo `comandos.py` que publica `set_my_commands` con alcance por rol al iniciar el sondeo o registrar el webhook; `/moderar` reemplaza a `/pendientes-publicaciones`; el menú del prestador se actualiza al aprobar su cuenta y al abrir `/inicio` o `/cuenta`; cuatro pruebas nuevas y 73 en total | Validado por el estudiante el 2026-12-05 | `src/cafetur/robot/comandos.py`, `src/cafetur/robot/principal.py`, `src/cafetur/robot/prestadores.py`, `pruebas/test_robot.py` |
| OpenCode — agente de codificación | 2026-12-05 | Implementar el incremento 4 (solicitudes, radicado, bandeja de salida, vencimiento y autoaceptación) | Plan de desarrollo, especificación funcional (HU-D1 a HU-D5 y HU-B4), modelo de datos y decisiones DA-06/DA-07 | Modelos de solicitud y aviso; historial compartido con publicaciones; migración `0005`; servicio con radicado secuencial, ventana antiduplicados, máquina de estados, autoaceptación y moderación; trabajador de vencimientos y reintentos; rutas REST; flujos de visitante, prestador y administrador en el robot; 90 pruebas | Validado por el estudiante el 2026-12-05 | `src/cafetur/servicios/solicitudes.py`, `src/cafetur/servicios/avisos.py`, `src/cafetur/trabajador.py`, `src/cafetur/rutas/solicitudes.py`, `src/cafetur/robot/solicitudes.py`, `migraciones/versions/0005_crear_solicitudes_y_avisos.py`, `pruebas/test_solicitudes.py`, `pruebas/test_robot_solicitudes.py` |
| OpenCode — agente de codificación | 2026-12-05 | Corregir el flujo de solicitudes y separar los roles del robot según la validación del estudiante | Observaciones del estudiante: la información no tenía respuesta escrita, una reserva para hoy nacía vencida, `/solicitudes` y `/misolicitudes` se solapaban y los tres flujos aparecían juntos en el mismo Telegram | Respuesta de información con estado `respondida` y migración `0006`; autoaceptación y vencimiento solo para reservas; anticipación mínima de 48 horas con zona `America/Bogota`; comandos y menús por rol visible; `.env` con `CAFETUR_ROL_VISIBLE` y comando `/rol` en desarrollo; 94 pruebas | Validado por el estudiante el 2026-12-05 | `src/cafetur/servicios/solicitudes.py`, `src/cafetur/robot/roles.py`, `src/cafetur/robot/manejadores.py`, `src/cafetur/robot/solicitudes.py`, `migraciones/versions/0006_agregar_respuesta_solicitud.py`, `pruebas/test_solicitudes.py`, `pruebas/test_robot_solicitudes.py` |
| OpenCode — agente de codificación | 2026-12-05 | Generalizar la compuerta de rol y los avisos, restringir solicitudes a publicaciones con prestador y habilitar autosolicitudes de desarrollo | Observaciones del estudiante: los avisos administrativos aparecían en rol visitante, las autosolicitudes estaban bloqueadas y las publicaciones sin prestador generaban solicitudes huérfanas | Middleware de rol para mensajes y callbacks; `AVISO_SALIDA.rol_destino` y migración `0007` con entrega pendiente por rol; ocultamiento y rechazo de solicitudes sin prestador; autosolicitudes solo en desarrollo con advertencia `[DEV]`; 99 pruebas. Además se ajustó la base local de validación: publicaciones asignadas al perfil del administrador y ficha Café de la Plaza en Pereira | Validado por el estudiante el 2026-12-05 | `src/cafetur/robot/compuertas.py`, `src/cafetur/robot/entrega.py`, `src/cafetur/servicios/avisos.py`, `src/cafetur/servicios/solicitudes.py`, `migraciones/versions/0007_agregar_rol_destino_aviso.py`, `pruebas/test_solicitudes.py`, `pruebas/test_robot_solicitudes.py` |

## 5. Enlaces

- Especificación funcional: [`ESPECIFICACION_FUNCIONAL.md`](ESPECIFICACION_FUNCIONAL.md)
- Especificación técnica: [`ESPECIFICACION_TECNICA.md`](ESPECIFICACION_TECNICA.md)
- Decisiones de arquitectura: [`DECISIONES_ARQUITECTURA.md`](DECISIONES_ARQUITECTURA.md)
