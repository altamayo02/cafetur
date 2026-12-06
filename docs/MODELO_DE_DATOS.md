# Cafetur — Modelo de datos

## 1. Propósito

Definir las entidades, relaciones, restricciones e índices de Cafetur, en coherencia con la especificación funcional.

## 2. Diagrama de entidades

```mermaid
erDiagram
    USUARIO ||--o| PRESTADOR : "tiene perfil"
    MUNICIPIO ||--o{ PRESTADOR : "opera en"
    MUNICIPIO ||--o{ PUBLICACION : "ubica"
    CATEGORIA ||--o{ PUBLICACION : "clasifica"
    PRESTADOR ||--o{ PUBLICACION : "publica"
    PUBLICACION ||--o{ IMAGEN : "muestra"
    PUBLICACION ||--o{ CONTACTO : "ofrece"
    PUBLICACION ||--o{ SOLICITUD : "recibe"
    PUBLICACION ||--o| ATRACTIVO_DETALLE : "detalla"
    PUBLICACION ||--o| ESTABLECIMIENTO_DETALLE : "detalla"
    PUBLICACION ||--o| RUTA_DETALLE : "detalla"
    PUBLICACION ||--o| EVENTO_DETALLE : "detalla"
    PUBLICACION ||--o{ HISTORIAL_ESTADO : "audita"
    SOLICITUD ||--o{ HISTORIAL_ESTADO : "audita"
    USUARIO ||--o{ SOLICITUD : "envía"
    USUARIO ||--o{ HISTORIAL_ESTADO : "responde"
    SOLICITUD ||--o{ AVISO_SALIDA : "origina"
    USUARIO ||--o{ AVISO_SALIDA : "recibe"

    USUARIO {
        entero identificador PK
        entero identificador_telegram UK
        texto nombre
        texto rol
        texto estado
        fecha creado_en
        fecha actualizado_en
    }
    PRESTADOR {
        entero identificador PK
        entero usuario_id FK, UK
        entero municipio_id FK
        texto nombre_negocio
        texto nombre_negocio_normalizado
        texto estado
        booleano confianza
        texto motivo_rechazo
        fecha creado_en
        fecha actualizado_en
    }
    MUNICIPIO {
        entero identificador PK
        texto nombre UK
        texto descripcion
        booleano activo
    }
    CATEGORIA {
        entero identificador PK
        texto nombre UK
        texto tipo
        booleano activo
    }
    PUBLICACION {
        entero identificador PK
        texto tipo
        texto nombre
        texto descripcion
        entero municipio_id FK
        entero categoria_id FK
        entero prestador_id FK
        texto estado
        texto direccion
        decimal latitud
        decimal longitud
        fecha creado_en
        fecha actualizado_en
    }
    ATRACTIVO_DETALLE {
        entero identificador PK, FK
        texto tipo_atractivo
    }
    ESTABLECIMIENTO_DETALLE {
        entero identificador PK, FK
        texto tipo_establecimiento
        texto horario
        texto servicios
    }
    RUTA_DETALLE {
        entero identificador PK, FK
        texto duracion
        texto dificultad
        decimal precio_referencia
    }
    EVENTO_DETALLE {
        entero identificador PK, FK
        fecha fecha_inicio
        fecha fecha_fin
        texto lugar
    }
    IMAGEN {
        entero identificador PK
        entero publicacion_id FK
        texto ruta
        texto texto_alternativo
        entero orden
        booleano principal
    }
    CONTACTO {
        entero identificador PK
        entero publicacion_id FK
        texto tipo
        texto valor
    }
    SOLICITUD {
        entero identificador PK
        entero publicacion_id FK
        entero usuario_id FK
        texto tipo
        texto radicado UK
        fecha fecha_deseada
        entero cantidad_personas
        texto observaciones
        texto respuesta
        texto estado
        fecha_hora vence_en
        fecha creado_en
        fecha actualizado_en
    }
    HISTORIAL_ESTADO {
        entero identificador PK
        entero publicacion_id FK
        entero solicitud_id FK
        texto estado_anterior
        texto estado_nuevo
        texto motivo
        entero responsable_id FK
        fecha creado_en
        fecha actualizado_en
    }
    AVISO_SALIDA {
        entero identificador PK
        entero usuario_id FK
        entero solicitud_id FK
        texto texto
        texto rol_destino
        texto estado
        entero intentos
        texto error
        fecha_hora enviado_en
        fecha creado_en
        fecha actualizado_en
    }
```

## 3. Descripción de entidades

| Entidad | Descripción |
|---|---|
| `USUARIO` | Persona que interactúa con Cafetur; su identidad proviene de Telegram. |
| `PRESTADOR` | Perfil de negocio vinculado a un usuario; puede tener varias publicaciones. |
| `MUNICIPIO` | División territorial que agrupa publicaciones. |
| `CATEGORIA` | Clasificación temática de publicaciones. |
| `PUBLICACION` | Registro central; su tipo determina el detalle asociado. |
| `ATRACTIVO_DETALLE` | Datos propios de atractivos. |
| `ESTABLECIMIENTO_DETALLE` | Datos propios de establecimientos y gastronomía. |
| `RUTA_DETALLE` | Datos propios de rutas y experiencias. |
| `EVENTO_DETALLE` | Datos propios de eventos. |
| `IMAGEN` | Archivo visual asociado a una publicación. |
| `CONTACTO` | Canal de contacto de una publicación. |
| `SOLICITUD` | Solicitud de información o de reserva. |
| `HISTORIAL_ESTADO` | Registro de auditoría de cambios de estado; pertenece a una publicación o a una solicitud. |
| `AVISO_SALIDA` | Bandeja de salida duradera: aviso pendiente, enviado o fallido. |

## 4. Enumeraciones

| Campo | Valores |
|---|---|
| `USUARIO.rol` | `visitante`, `prestador`, `administrador` |
| `USUARIO.estado` | `activo`, `inactivo` |
| `PRESTADOR.estado` | `pendiente`, `aprobado`, `rechazado` |
| `PUBLICACION.tipo` | `atractivo`, `establecimiento`, `ruta`, `evento` |
| `PUBLICACION.estado` | `borrador`, `pendiente`, `publicado`, `rechazado`, `archivado` |
| `SOLICITUD.tipo` | `informacion`, `reserva` |
| `SOLICITUD.estado` | `recibida`, `en_revision`, `respondida`, `aceptada`, `aceptada_auto`, `rechazada`, `cancelada`, `anulada`, `vencida` |
| `CONTACTO.tipo` | `telefono`, `correo`, `sitio_web`, `red_social` |
| `AVISO_SALIDA.estado` | `pendiente`, `enviado`, `fallido` |
| `AVISO_SALIDA.rol_destino` | `visitante`, `prestador`, `administrador` o nulo |

## 5. Restricciones de unicidad

| Restricción | Campos |
|---|---|
| Usuario único por Telegram | `USUARIO.identificador_telegram` |
| Una cuenta por usuario | `PRESTADOR.usuario_id` |
| Municipio único | `MUNICIPIO.nombre` normalizado |
| Categoría única | `CATEGORIA.nombre` normalizado |
| Negocio único por municipio | `(PRESTADOR.municipio_id, PRESTADOR.nombre_negocio_normalizado)` |
| Publicación única por municipio | `(PUBLICACION.municipio_id, PUBLICACION.nombre)` normalizado |
| Radicado único | `SOLICITUD.radicado` |

Normalización: recortar espacios, minúsculas, quitar tildes y signos antes de comparar.

## 6. Índices recomendados

| Índice | Motivo |
|---|---|
| `PUBLICACION(estado, municipio_id)` | Consultas del catálogo público. |
| `PUBLICACION(prestador_id, estado)` | Panel del prestador. |
| `PRESTADOR(estado)` | Bandeja de solicitudes de cuenta. |
| `SOLICITUD(publicacion_id, estado)` | Bandeja de solicitudes. |
| `SOLICITUD(usuario_id, creado_en)` | Historial del visitante. |
| `SOLICITUD(estado, vence_en)` | Vencimiento de solicitudes abiertas. |
| `IMAGEN(publicacion_id, orden)` | Orden de la galería. |
| `HISTORIAL_ESTADO(publicacion_id, creado_en)` | Auditoría de publicaciones. |
| `HISTORIAL_ESTADO(solicitud_id, creado_en)` | Auditoría de solicitudes. |
| `AVISO_SALIDA(estado, creado_en)` | Entrega y reintento de avisos pendientes. |

## 7. Reglas de integridad

- Toda `PUBLICACION` tiene exactamente un detalle según su tipo.
- Cada cambio de estado de `PUBLICACION` genera una fila en `HISTORIAL_ESTADO` con el estado anterior, el nuevo, el responsable y el motivo cuando aplique.
- `IMAGEN.ruta` acepta una dirección `http(s)` o una ruta `/medios/<archivo>`; una publicación admite máximo 8 imágenes y solo una principal.
- `SOLICITUD.fecha_deseada` debe dejar al menos 48 horas de anticipación; si no, la creación se rechaza.
- `SOLICITUD.cantidad_personas` debe estar entre 1 y 100.
- `SOLICITUD.vence_en` se calcula como 48 horas antes del final del día deseado, en `CAFETUR_ZONA_HORARIA`.
- `SOLICITUD.respuesta` es obligatoria cuando una solicitud de información pasa a `respondida` y queda vacía en las reservas.
- Una fila de `HISTORIAL_ESTADO` referencia exactamente una publicación o una solicitud.
- Los avisos de `AVISO_SALIDA` se crean en la misma transacción del cambio de estado; se reintentan hasta cinco veces y luego quedan `fallido`.
- El asistente no crea entidades nuevas. Las consultas al administrador y sus respuestas usan `AVISO_SALIDA` con el destinatario correspondiente; no requieren migración.
- En desarrollo, los avisos dirigidos al administrador se entregan solo cuando su rol simulado coincide con `rol_destino`; mientras tanto quedan `pendiente`.
- `PRESTADOR.confianza` solo lo modifica el administrador.
- Un `PRESTADOR` rechazado debe registrar `motivo_rechazo`; al reenviar la solicitud se limpia el motivo.
- Un `PRESTADOR` aprobado no puede volver a solicitar cuenta; sus datos se editan desde su perfil.
- Borrar una categoría en uso está bloqueado; se exige reasignación.
- Borrar un usuario conserva su historial mediante baja lógica.

## 8. Radicado

Formato: `CAF-AAAA-NNNNNN`, por ejemplo `CAF-2026-000123`. Se genera de forma secuencial por año; el servicio calcula el siguiente número y reintenta con una transacción anidada si otro proceso tomó el mismo valor. La unicidad la garantiza la restricción de la base de datos.

## 9. Correspondencia con la especificación funcional

| Elemento funcional | Entidades |
|---|---|
| Explorar por municipio | `MUNICIPIO`, `PUBLICACION`, `CATEGORIA` |
| Ficha de detalle | `PUBLICACION`, detalle por tipo, `IMAGEN`, `CONTACTO` |
| Solicitudes y avisos | `SOLICITUD`, `HISTORIAL_ESTADO`, `AVISO_SALIDA` |
| Validación de publicaciones | `PUBLICACION`, `HISTORIAL_ESTADO` |
| Validación de prestadores | `PRESTADOR`, `USUARIO` |
| Reportes | `PUBLICACION`, `SOLICITUD`, `PRESTADOR` |
| Asistente conversacional | `PUBLICACION`, `MUNICIPIO`, `CATEGORIA`, `AVISO_SALIDA` |
