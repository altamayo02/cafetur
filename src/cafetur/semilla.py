"""Datos de demostración para el catálogo de Cafetur.

Los nombres y descripciones son ilustrativos. Los teléfonos, correos e
imágenes son marcadores de posición para las pruebas y la demostración.
"""

import asyncio
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .base_datos import crear_fabrica_sesiones, crear_motor
from .configuracion import Configuracion, obtener_configuracion
from .modelos import (
    Atractivo,
    Categoria,
    Contacto,
    Establecimiento,
    Evento,
    Imagen,
    Municipio,
    Prestador,
    Publicacion,
    Ruta,
    Usuario,
)
from .registro import configurar_registro
from .utilidades.texto import normalizar_texto


def _medios(
    publicacion: Publicacion,
    semilla: str,
    contactos: list[tuple[str, str]],
) -> Publicacion:
    """Asocia una imagen ilustrativa y canales de contacto."""
    publicacion.imagenes = [
        Imagen(
            ruta=f"https://picsum.photos/seed/{semilla}/1200/800",
            texto_alternativo=f"Imagen ilustrativa de {publicacion.nombre}",
            orden=0,
            principal=True,
        )
    ]
    publicacion.contactos = [Contacto(tipo=tipo, valor=valor) for tipo, valor in contactos]
    return publicacion


def _atractivo(
    nombre: str,
    municipio: Municipio,
    categoria: Categoria,
    descripcion: str,
    tipo_atractivo: str,
    direccion: str,
    latitud: str,
    longitud: str,
) -> Atractivo:
    return Atractivo(
        nombre=nombre,
        nombre_normalizado=normalizar_texto(nombre),
        descripcion=descripcion,
        municipio_id=municipio.identificador,
        categoria_id=categoria.identificador,
        estado="publicado",
        direccion=direccion,
        latitud=Decimal(latitud),
        longitud=Decimal(longitud),
        tipo_atractivo=tipo_atractivo,
    )


def _establecimiento(
    nombre: str,
    municipio: Municipio,
    categoria: Categoria,
    descripcion: str,
    tipo_establecimiento: str,
    horario: str,
    servicios: str,
    direccion: str,
    latitud: str,
    longitud: str,
) -> Establecimiento:
    return Establecimiento(
        nombre=nombre,
        nombre_normalizado=normalizar_texto(nombre),
        descripcion=descripcion,
        municipio_id=municipio.identificador,
        categoria_id=categoria.identificador,
        estado="publicado",
        direccion=direccion,
        latitud=Decimal(latitud),
        longitud=Decimal(longitud),
        tipo_establecimiento=tipo_establecimiento,
        horario=horario,
        servicios=servicios,
    )


def _ruta(
    nombre: str,
    municipio: Municipio,
    categoria: Categoria,
    descripcion: str,
    duracion: str,
    dificultad: str,
    precio_referencia: str,
) -> Ruta:
    return Ruta(
        nombre=nombre,
        nombre_normalizado=normalizar_texto(nombre),
        descripcion=descripcion,
        municipio_id=municipio.identificador,
        categoria_id=categoria.identificador,
        estado="publicado",
        duracion=duracion,
        dificultad=dificultad,
        precio_referencia=Decimal(precio_referencia),
    )


def _evento(
    nombre: str,
    municipio: Municipio,
    categoria: Categoria,
    descripcion: str,
    fecha_inicio: date,
    fecha_fin: date,
    lugar: str,
) -> Evento:
    return Evento(
        nombre=nombre,
        nombre_normalizado=normalizar_texto(nombre),
        descripcion=descripcion,
        municipio_id=municipio.identificador,
        categoria_id=categoria.identificador,
        estado="publicado",
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        lugar=lugar,
    )


async def _sembrar_prestadores_demo(sesion: AsyncSession) -> None:
    """Crea cuentas de demostración y asigna el hotel a un prestador aprobado."""
    existe = await sesion.scalar(
        select(Usuario.identificador).where(Usuario.identificador_telegram == 900000001)
    )
    if existe is not None:
        print("Las cuentas de prestador de demostración ya existen.")
        return

    manizales = await sesion.scalar(
        select(Municipio).where(Municipio.nombre_normalizado == "manizales")
    )
    villamaria = await sesion.scalar(
        select(Municipio).where(Municipio.nombre_normalizado == "villamaria")
    )
    if manizales is None or villamaria is None:
        print("No se encontraron los municipios para las cuentas de demostración.")
        return

    aprobado = Usuario(
        identificador_telegram=900000001,
        nombre="Prestador de demostración",
        rol="prestador",
        estado="activo",
    )
    pendiente = Usuario(
        identificador_telegram=900000002,
        nombre="Solicitante de demostración",
        rol="visitante",
        estado="activo",
    )
    sesion.add_all([aprobado, pendiente])
    await sesion.flush()

    prestador_aprobado = Prestador(
        usuario_id=aprobado.identificador,
        municipio_id=villamaria.identificador,
        nombre_negocio="Hotel Termales El Otoño",
        nombre_negocio_normalizado=normalizar_texto("Hotel Termales El Otoño"),
        estado="aprobado",
        confianza=True,
    )
    prestador_pendiente = Prestador(
        usuario_id=pendiente.identificador,
        municipio_id=manizales.identificador,
        nombre_negocio="Café de la Plaza",
        nombre_negocio_normalizado=normalizar_texto("Café de la Plaza"),
        estado="pendiente",
        confianza=False,
    )
    sesion.add_all([prestador_aprobado, prestador_pendiente])
    await sesion.flush()

    hotel = await sesion.scalar(
        select(Publicacion).where(
            Publicacion.nombre_normalizado == normalizar_texto("Hotel Termales El Otoño")
        )
    )
    if hotel is not None and hotel.prestador_id is None:
        hotel.prestador = prestador_aprobado

    await sesion.commit()
    print("Cuentas de demostración: 1 prestador aprobado y 1 solicitud pendiente.")


async def _sembrar(config: Configuracion) -> None:
    motor = crear_motor(config)
    fabrica_sesiones = crear_fabrica_sesiones(motor)

    try:
        async with fabrica_sesiones() as sesion:
            ya_hay_datos = await sesion.scalar(select(func.count()).select_from(Municipio))
            if ya_hay_datos:
                print("Ya existen datos en la base. No se modificó el catálogo.")
                await _sembrar_prestadores_demo(sesion)
                return

            manizales = Municipio(
                nombre="Manizales",
                nombre_normalizado="manizales",
                descripcion="Capital de Caldas, ciudad de las puertas abiertas.",
            )
            villamaria = Municipio(
                nombre="Villamaría",
                nombre_normalizado="villamaria",
                descripcion="Tierra de aguas termales y paisajes cafeteros.",
            )
            neira = Municipio(
                nombre="Neira",
                nombre_normalizado="neira",
                descripcion="Municipio cafetero del norte de Caldas.",
            )
            chinchina = Municipio(
                nombre="Chinchiná",
                nombre_normalizado="chinchina",
                descripcion="Corazón cafetero del departamento de Caldas.",
            )
            palestina = Municipio(
                nombre="Palestina",
                nombre_normalizado="palestina",
                descripcion="Pueblo tranquilo entre montañas y cafetales.",
            )
            salamina = Municipio(
                nombre="Salamina",
                nombre_normalizado="salamina",
                descripcion="Patrimonio arquitectónico de Caldas.",
            )
            pereira = Municipio(
                nombre="Pereira",
                nombre_normalizado="pereira",
                descripcion="Capital de Risaralda y eje urbano del café.",
            )
            salento = Municipio(
                nombre="Salento",
                nombre_normalizado="salento",
                descripcion="Municipio de colores, artesanías y palmas de cera.",
            )

            naturaleza = Categoria(
                nombre="Naturaleza",
                nombre_normalizado="naturaleza",
                tipo="atractivo",
            )
            cultura = Categoria(
                nombre="Cultura y patrimonio",
                nombre_normalizado="cultura y patrimonio",
                tipo="atractivo",
            )
            gastronomia = Categoria(
                nombre="Gastronomía",
                nombre_normalizado="gastronomia",
                tipo="establecimiento",
            )
            alojamiento = Categoria(
                nombre="Alojamiento",
                nombre_normalizado="alojamiento",
                tipo="establecimiento",
            )
            experiencias = Categoria(
                nombre="Rutas y experiencias",
                nombre_normalizado="rutas y experiencias",
                tipo="ruta",
            )
            eventos = Categoria(
                nombre="Eventos",
                nombre_normalizado="eventos",
                tipo="evento",
            )

            sesion.add_all(
                [
                    manizales,
                    villamaria,
                    neira,
                    chinchina,
                    palestina,
                    salamina,
                    pereira,
                    salento,
                    naturaleza,
                    cultura,
                    gastronomia,
                    alojamiento,
                    experiencias,
                    eventos,
                ]
            )
            await sesion.flush()

            hoy = date.today()
            publicaciones = [
                _medios(
                    _atractivo(
                        "Recinto del Pensamiento",
                        manizales,
                        naturaleza,
                        "Jardín botánico, bosque y senderos para recorrer en familia.",
                        "natural",
                        "Vía al Magdalena, Manizales",
                        "5.056700",
                        "-75.466700",
                    ),
                    "cafetur-recinto",
                    [
                        ("telefono", "+57 606 000 0001"),
                        ("sitio_web", "https://cafetur.test/recinto"),
                    ],
                ),
                _medios(
                    _atractivo(
                        "Catedral Basílica de Manizales",
                        manizales,
                        cultura,
                        "Templo neogótico y mirador sobre el centro histórico.",
                        "cultural",
                        "Plaza de Bolívar, Manizales",
                        "5.067200",
                        "-75.517000",
                    ),
                    "cafetur-catedral",
                    [("telefono", "+57 606 000 0002")],
                ),
                _medios(
                    _atractivo(
                        "Nevado del Ruiz",
                        villamaria,
                        naturaleza,
                        "Volcán nevado y paisaje de páramo; el acceso depende "
                        "del estado del tiempo.",
                        "natural",
                        "Parque Nacional Natural Los Nevados",
                        "4.892500",
                        "-75.323900",
                    ),
                    "cafetur-nevado",
                    [("telefono", "+57 606 000 0003")],
                ),
                _medios(
                    _atractivo(
                        "Valle de Cocora",
                        salento,
                        naturaleza,
                        "Valle de palmas de cera, punto de partida de caminatas guiadas.",
                        "natural",
                        "Salento, Quindío",
                        "4.637500",
                        "-75.570300",
                    ),
                    "cafetur-cocora",
                    [("correo", "contacto@cafetur.test")],
                ),
                _medios(
                    _establecimiento(
                        "Hotel Termales El Otoño",
                        villamaria,
                        alojamiento,
                        "Alojamiento con piscinas de aguas termales.",
                        "hotel",
                        "Todos los días, 7:00 a 21:00",
                        "Hospedaje, restaurante, piscinas y senderos.",
                        "Vía Termales, Villamaría",
                        "5.016700",
                        "-75.483300",
                    ),
                    "cafetur-termales",
                    [
                        ("telefono", "+57 606 000 0004"),
                        ("sitio_web", "https://cafetur.test/termales"),
                    ],
                ),
                _medios(
                    _establecimiento(
                        "Restaurante La Gran Vía",
                        manizales,
                        gastronomia,
                        "Cocina regional y café de origen en el centro de Manizales.",
                        "restaurante",
                        "Lunes a sábado, 11:00 a 22:00",
                        "Almuerzos, cena y café de especialidad.",
                        "Carrera 23, Manizales",
                        "5.068900",
                        "-75.517500",
                    ),
                    "cafetur-granvia",
                    [("telefono", "+57 606 000 0005")],
                ),
                _medios(
                    _establecimiento(
                        "Café Cultor",
                        manizales,
                        gastronomia,
                        "Cafetería de especialidad con métodos filtrados.",
                        "cafeteria",
                        "Todos los días, 8:00 a 20:00",
                        "Café de origen, repostería y catas guiadas.",
                        "Barrio El Cable, Manizales",
                        "5.070100",
                        "-75.515300",
                    ),
                    "cafetur-cultor",
                    [("correo", "contacto@cafetur.test")],
                ),
                _medios(
                    _ruta(
                        "Ruta del Café",
                        manizales,
                        experiencias,
                        "Recorrido por fincas cafeteras con proceso de beneficio y cata.",
                        "4 horas",
                        "baja",
                        "85000",
                    ),
                    "cafetur-ruta-cafe",
                    [("telefono", "+57 606 000 0006")],
                ),
                _medios(
                    _ruta(
                        "Caminata al Nevado del Ruiz",
                        villamaria,
                        experiencias,
                        "Caminata guiada de altura; requiere aclimatación y ropa adecuada.",
                        "6 horas",
                        "alta",
                        "150000",
                    ),
                    "cafetur-caminata-nevado",
                    [("correo", "contacto@cafetur.test")],
                ),
                _medios(
                    _ruta(
                        "Recorrido histórico por Salamina",
                        salamina,
                        cultura,
                        "Caminata por calles patrimoniales, balcones y talleres artesanales.",
                        "2 horas",
                        "baja",
                        "45000",
                    ),
                    "cafetur-salamina",
                    [("telefono", "+57 606 000 0007")],
                ),
                _medios(
                    _evento(
                        "Feria de Manizales",
                        manizales,
                        eventos,
                        "Fiesta tradicional con desfiles, música y actividades culturales.",
                        hoy + timedelta(days=30),
                        hoy + timedelta(days=36),
                        "Plaza de Toros y centro histórico",
                    ),
                    "cafetur-feria",
                    [("sitio_web", "https://cafetur.test/feria")],
                ),
                _medios(
                    _evento(
                        "Festival de la Trova",
                        manizales,
                        eventos,
                        "Encuentro de trovadores y música de cuerda.",
                        hoy + timedelta(days=60),
                        hoy + timedelta(days=62),
                        "Teatro Los Fundadores",
                    ),
                    "cafetur-trova",
                    [("correo", "contacto@cafetur.test")],
                ),
                _medios(
                    _evento(
                        "Fiestas de Salento",
                        salento,
                        eventos,
                        "Celebración municipal con música, artesanías y gastronomía.",
                        hoy + timedelta(days=90),
                        hoy + timedelta(days=93),
                        "Parque principal de Salento",
                    ),
                    "cafetur-salento",
                    [("telefono", "+57 606 000 0008")],
                ),
            ]

            sesion.add_all(publicaciones)
            await sesion.commit()

            print(f"Datos sembrados: {len(publicaciones)} publicaciones.")
            print("Los contactos e imágenes son ilustrativos para la demostración.")
            await _sembrar_prestadores_demo(sesion)
    finally:
        await motor.dispose()


def ejecutar() -> None:
    """Punto de entrada para sembrar los datos de demostración."""
    config = obtener_configuracion()
    configurar_registro(config.nivel_registro)
    asyncio.run(_sembrar(config))


if __name__ == "__main__":
    ejecutar()
