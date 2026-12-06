# Cafetur — Plan de desarrollo

## 1. Propósito

Definir cómo se construye Cafetur: forma de trabajo, reglas de colaboración, documentación, incrementos, pruebas y asuntos abiertos. Es el documento operativo del proyecto.

## 2. Forma de trabajo

Desarrollo guiado por especificaciones (SDD) con **incrementos verticales**: cada incremento entrega una rebanada que funciona de punta a punta (interfaz → servidor → base de datos), no una capa aislada.

Los incrementos **no tienen calendario**: se cierran cuando cumplen la definición de terminado. La rama `main` debe quedar siempre en un estado demostrable.

```mermaid
flowchart LR
    E["1. Especificar"] --> D["2. Diseñar"]
    D --> I["3. Implementar"]
    I --> P["4. Probar"]
    P --> R["5. Revisar contra criterios"]
    R --> M["6. Demostrar"]
    M --> A["7. Actualizar especificaciones"]
    A --> E
```

Si cambia un requisito, **primero se actualiza la especificación** y después el código.

## 3. Reglas de colaboración

| Regla | Detalle |
|---|---|
| Rama única | Todo se integra en `main`. |
| Commits | Pequeños y frecuentes; mensajes en español. |
| Estado de `main` | Siempre demostrable; nunca se deja roto. |
| Push | Solo en hitos validados (incremento cerrado o corrección verificada), nunca a mitad de un cambio roto. |
| Identidad | Los envíos se hacen con la identidad del estudiante. |
| Secretos | Nunca se versionan; van en configuración externa. |
| Evidencia | Cada hito se registra en [`AGENTES.md`](AGENTES.md). |

Convención de mensajes: `incremento N: descripción`, `arreglo: descripción`, `documentación: descripción`.

## 4. Reglas de documentación

Ni demasiados documentos, ni documentos demasiado largos. El criterio es que un agente pueda leer cada documento en una sola pasada.

| Criterio | Regla |
|---|---|
| Propósito | Un documento, una responsabilidad y una audiencia. |
| Tamaño objetivo | Hasta ~15 KB por documento (unas 3.500 palabras). |
| Límite | Si supera ~20 KB, se divide en un punto de corte estable (por dominio o anexo). |
| Mínimo | Si dos documentos son cortos (< 4 KB) y comparten audiencia, se fusionan. |
| Duplicación | Prohibida: se enlaza, no se copia. |
| Cabecera | Cada documento empieza con propósito, audiencia y enlaces. |
| Navegación | Índice numerado si supera ~100 líneas; nombres estables; enlaces relativos. |
| Compresión | Tablas y diagramas en Mermaid antes que párrafos largos. |

### Mapa de documentos

| Documento | Responde a | Audiencia | Cambia |
|---|---|---|---|
| [`NEGOCIO.md`](NEGOCIO.md) | Qué es el proyecto y su alcance | Todos | Rara vez |
| [`ESPECIFICACION_FUNCIONAL.md`](ESPECIFICACION_FUNCIONAL.md) | Qué debe hacer | Producto y pruebas | Por incremento |
| [`ESPECIFICACION_TECNICA.md`](ESPECIFICACION_TECNICA.md) | Cómo se construye | Desarrollo | Por incremento |
| [`MODELO_DE_DATOS.md`](MODELO_DE_DATOS.md) | Con qué datos | Desarrollo | Por incremento |
| [`DECISIONES_ARQUITECTURA.md`](DECISIONES_ARQUITECTURA.md) | Por qué se decidió así | Desarrollo y evaluación | Al decidir |
| [`PLAN_DESARROLLO.md`](PLAN_DESARROLLO.md) | En qué orden y con qué reglas | Todos | Frecuente |
| [`AGENTES.md`](AGENTES.md) | Evidencia de uso de agentes | Evaluación | Cada tarea |

## 5. Incrementos

| N.º | Objetivo | Valor demostrable | Cierre |
|---|---|---|---|
| 0 | Repositorio, contenedores, base de datos, migraciones, configuración, registro de eventos y robot que responde. | La aplicación arranca y el robot contesta. | Entorno reproducible y verificación de salud. |
| 1 | Municipios, categorías, publicaciones publicadas y fichas de detalle. | El visitante explora y consulta. | Historias A1–A3 aprobadas con datos sembrados. |
| 2 | Roles, solicitud de cuenta, aprobación y propiedad de recursos. | Un prestador se registra y el administrador lo aprueba. | Matriz de permisos probada. |
| 3 | Crear y editar publicaciones propias, imágenes y máquina de estados. | El prestador publica y el administrador modera. | Transiciones y duplicados probados. |
| 4 | Solicitudes de información y reserva, radicado, bandeja de salida, vencimiento y autoaceptación. | El visitante solicita y el prestador responde. | Máquina de estados y vencimiento probados. |
| 5 | Galería, mapa con OpenStreetMap y formularios largos. | Experiencia visual dentro de Telegram. | Validación de `initData` y atribución del mapa. |
| 6 | Reportes, seguridad, respaldos, documentación y guion de demostración. | Paquete final listo para evaluar. | Revisión de seguridad y demostración completa. |
| 7 | Asistente conversacional, menú simplificado del visitante y renombrado de solicitudes. | El visitante escribe y recibe respuestas y botones relevantes. | Asistente, fallback con Destinos y Agenda, etiquetas y comandos probados. |

```mermaid
flowchart LR
    I0["0 · Cimientos"] --> I1["1 · Catálogo público"]
    I0 --> I2["2 · Identidad y prestadores"]
    I1 --> I3["3 · Publicaciones y validación"]
    I2 --> I3
    I2 --> I4["4 · Solicitudes y avisos"]
    I3 --> I4
    I1 --> I5["5 · Mini aplicaciones"]
    I3 --> I5
    I4 --> I6["6 · Reportes y entrega"]
    I5 --> I6
    I6 --> I7["7 · Asistente conversacional"]
```

Los incrementos 1 y 2 pueden avanzar en paralelo tras los cimientos; el 5 puede adelantarse en cuanto exista algo que mostrar. El 7 depende del catálogo, las solicitudes y la entrega del 6.

## 6. Definición de terminado

Un incremento está terminado cuando:

- Todos sus criterios de aceptación pasan.
- Las pruebas automatizadas pasan.
- La documentación y las especificaciones están actualizadas.
- Hay evidencia registrada en [`AGENTES.md`](AGENTES.md) con validación humana.
- Existe una demostración reproducible del flujo.

## 7. Estrategia de pruebas

| Nivel | Qué cubre | Cuándo |
|---|---|---|
| Unitaria | Reglas de estado, duplicados, vencimiento y permisos. | En cada incremento. |
| Integración | Interfaz de programación, base de datos y manejadores del robot. | En cada incremento. |
| Extremo a extremo | Flujos principales: explorar, publicar, validar y solicitar. | Al cerrar cada incremento. |
| Manual | Guion de demostración y casos límite. | Antes de cada entrega. |

## 8. Uso de agentes

| Agente | Responsabilidad | Evidencia |
|---|---|---|
| Especificación | Redactar y actualizar especificaciones y decisiones. | Documentos resultantes. |
| Construcción | Implementar un incremento aprobado. | Código y pruebas. |
| Revisión | Contrastar resultados contra criterios. | Informe de validación. |

La validación humana es obligatoria antes de dar por bueno un resultado; queda registrada en [`AGENTES.md`](AGENTES.md). Ningún agente cierra un incremento sin cumplir la definición de terminado.

## 9. Asuntos abiertos

Registro único de asuntos pendientes de decisión.

| N.º | Asunto | Tipo | Origen | Estado | Responsable | Decisión |
|---|---|---|---|---|---|---|
| 1 | ¿Autoaceptación configurable por publicación o solo por cuenta? | Funcional | Especificación funcional | Descartado | Agente de especificación | Se mantiene por cuenta con `PRESTADOR.confianza`; no se implementa por publicación (2026-12-05). |
| 2 | ¿Qué mapa alternativo se usa cuando la mini aplicación no está disponible? | Técnica | Especificación funcional y técnica | Resuelto | Agente de especificación | Enlace de respaldo a OpenStreetMap y, si aplica, la aplicación de mapas del dispositivo; no se adopta otro proveedor (2026-12-05). |
| 3 | ¿Se permite más de una imagen principal por publicación? | Funcional | Especificación funcional | Descartado | Agente de especificación | Se mantiene una sola imagen principal (2026-12-05). |
| 4 | ¿Se añaden notificaciones por correo en algún momento? | Técnica | Especificación técnica | Descartado | Agente de especificación | Solo Telegram en el alcance actual (2026-12-05). |
| 5 | ¿Qué proveedor de almacenamiento de imágenes se adopta? | Técnica | Especificación técnica | Resuelto | Agente de especificación | Disco local con adaptador (DA-08); S3 queda como evolución (2026-12-05). |
| 6 | ¿Cuál es la estrategia de respaldo y restauración? | Técnica | Especificación técnica | Resuelto | Agente de codificación | DA-13: `cafetur-respaldo` con `pg_dump`/copia SQLite, medios y manifiesto; restauración documentada (2026-12-05). |
| 7 | ¿Qué proveedor y modelos usa el asistente conversacional? | Técnica | Especificación funcional y técnica | Resuelto | Agente de especificación | DA-14: Gemini `gemini-3.5-flash-lite` principal; Groq `openai/gpt-oss-120b` y `qwen/qwen3.8-27b` de respaldo; sin modelos locales (2026-12-05). |

### Estados

| Estado | Significado |
|---|---|
| Abierto | Aún no se decide. |
| En análisis | Hay una propuesta en revisión. |
| Resuelto | Decidido y documentado. |
| Descartado | No aplica al alcance actual. |

Regla: al resolverse, se registra la decisión, la fecha y el responsable. Si es de arquitectura, se traslada a [`DECISIONES_ARQUITECTURA.md`](DECISIONES_ARQUITECTURA.md).

## 10. Enlaces

- Especificación funcional: [`ESPECIFICACION_FUNCIONAL.md`](ESPECIFICACION_FUNCIONAL.md)
- Especificación técnica: [`ESPECIFICACION_TECNICA.md`](ESPECIFICACION_TECNICA.md)
- Modelo de datos: [`MODELO_DE_DATOS.md`](MODELO_DE_DATOS.md)
- Decisiones de arquitectura: [`DECISIONES_ARQUITECTURA.md`](DECISIONES_ARQUITECTURA.md)
- Evidencias de agentes: [`AGENTES.md`](AGENTES.md)
