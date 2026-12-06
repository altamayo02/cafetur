# **Cafetur**

# **Definición del proyecto**

## **Justificación**

La información turística suele estar dispersa en redes sociales, páginas y contactos individuales. El visitante necesita encontrar información organizada y confiable sobre lugares, actividades, servicios, ubicación y formas de contacto.

## **Objetivo general**

Facilitar la promoción, consulta y descubrimiento de destinos, atractivos, servicios y experiencias turísticas de  Manizales y los municipios del Eje Cafetero.

## **Actores**

- Administrador de la plataforma: Gestiona municipios, categorías, contenidos, publicaciones y usuarios  autorizados.  
- Prestador u operador turístico: Registra o actualiza la información de su establecimiento, servicio o  experiencia, sujeto a validación.  
- Visitante o turista: Explora destinos, consulta atractivos, revisa fotografías, ubicación, horarios y datos de  contacto.

## **Módulos y funcionalidades principales**

- Municipios y destinos: Información general de municipios, zonas y destinos turísticos.  
- Atractivos turísticos: Fichas de sitios naturales, culturales, históricos y patrimoniales.  
- Establecimientos y alojamientos: Hoteles, fincas cafeteras, alojamientos rurales y otros servicios turísticos.  
- Gastronomía y restaurantes: Directorio de restaurantes, cafés y experiencias gastronómicas.  
- Rutas y experiencias: Recorridos, actividades, guías, operadores y experiencias disponibles.  
- Eventos: Agenda de festividades, actividades culturales, ferias y eventos turísticos.  
- Galería y georreferenciación: Fotografías, mapas, ubicación y datos para orientar al visitante.  
- Contacto y solicitudes: Canales de contacto y formularios o conversaciones para solicitar información o  manifestar interés en una reserva.

## **Flujo general de operación**

1. El administrador o prestador autorizado registra la información del destino o servicio.  
2. La plataforma organiza el contenido por municipio, categoría y tipo de experiencia.  
3. El visitante consulta opciones mediante Telegram y revisa sus detalles.  
4. El visitante puede abrir la ubicación, consultar horarios y contactar al prestador.  
5. La plataforma registra solicitudes de información o interés cuando se habilite esta función.

## **Alcance**

Cafetur prioriza la promoción y el descubrimiento de la oferta turística. No es obligatorio construir un motor completo de reservas, pagos o administración hotelera. Si se incorporan solicitudes de reserva, estas pueden remitirse al prestador para su confirmación.

## **Metodología**

El trabajo se realizará mediante Spec-Driven Development (SDD), o desarrollo guiado por especificaciones. Esto significa que las decisiones y actividades de desarrollo deben partir de especificaciones claras,  verificables y actualizadas. No se debe iniciar la construcción del aplicativo únicamente a partir de instrucciones generales o prompts aislados.

1. **Comprensión del problema:** Identificar usuarios, necesidades, contexto, alcance y restricciones del  aplicativo.

2. **Especificación funcional:** Documentar módulos, actores, roles, historias de usuario, reglas de negocio y  criterios de aceptación.

3. **Especificación técnica:** Definir arquitectura, componentes, modelo de datos, servicios, integraciones y  tecnologías.

4. **Planificación:** Dividir el trabajo en tareas e incrementos verificables, priorizando las funcionalidades  esenciales.

5. **Desarrollo guiado por especificaciones:** Construir cada funcionalidad contrastando continuamente el  resultado con los requisitos aprobados.

6. **Pruebas y validación:** Verificar los criterios de aceptación, los permisos, los flujos principales y el manejo  de errores.

7. **Documentación y demostración:** Entregar la documentación y demostrar el funcionamiento del aplicativo  con escenarios representativos.

Se deberá dejar evidencia del uso de los agentes: nombre o identificación del agente, tarea asignada,  instrucciones o contexto suministrado, resultado obtenido y validación realizada por el estudiante.

## **Restricciones**

Telegram será la interfaz principal de interacción con los usuarios mediante un bot, utilizando comandos,  botones, menús, formularios conversacionales, mensajes y notificaciones. Cuando una funcionalidad requiera una experiencia visual más compleja, se podrá implementar una Telegram Mini App, siempre integrada al flujo de Telegram.

La lógica de negocio, la autenticación, la autorización, las validaciones, la persistencia de la información y comunicación con servicios externos deberán gestionarse en el backend. El aplicativo debe controlar los permisos de cada rol y proteger la información de cada negocio o establecimiento; no se deben confiar controles críticos únicamente a la interfaz del bot.

## **Características**

- Gestión de usuarios, roles y permisos según las responsabilidades reales.  
- Validación de datos y prevención de registros duplicados o inconsistentes.  
- Registro de fechas, estados y responsables para facilitar la trazabilidad.  
- Mensajes claros y confirmaciones antes de ejecutar operaciones importantes.  
- Manejo de errores, cancelaciones y situaciones excepcionales.  
- Reportes básicos que permitan consultar la operación y apoyar la toma de decisiones.  
- Asistente conversacional que interpreta consultas libres y responde con información del catálogo, con botones contextuales y respaldo determinista.
- Protección de datos personales y acceso únicamente a la información autorizada; las consultas al asistente no envían la identidad de Telegram al proveedor del modelo.

## **Productos entregables**

- Documento de especificación funcional y criterios de aceptación.

- Documento de especificación técnica y arquitectura propuesta.

- Modelo de datos y descripción de los componentes principales.

- Evidencias del uso de los agentes de IA creados en el primer proyecto.

- Código fuente organizado y ejecutable del aplicativo.

- Plan y evidencias de pruebas funcionales.

- Manual breve de uso y documentación técnica básica.

- Demostración funcional de los principales flujos del aplicativo.

## **Criterios de evaluación**

- Calidad, claridad y trazabilidad de las especificaciones.

- Correspondencia entre requisitos, implementación y criterios de aceptación.

- Funcionamiento de los procesos principales y validación de reglas de negocio.

- Calidad técnica, organización y mantenibilidad del código.

- Uso crítico, documentado y verificable de los agentes de IA.

- Pruebas, documentación y calidad de la demostración final.