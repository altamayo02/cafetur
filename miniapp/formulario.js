import {
  cerrar,
  configurarAccionPrincipal,
  configurarBotonAtras,
  crearElemento,
  fechaLegible,
  iniciarTelegram,
  limpiarError,
  mainButtonDisponible,
  mostrarBotonPrincipal,
  mostrarError,
  obtenerInitData,
  ocultarBotonPrincipal,
  pedirJson,
} from "./comun.js";

iniciarTelegram();

const ETIQUETAS_TIPO = {
  atractivo: "Atractivo",
  establecimiento: "Establecimiento",
  ruta: "Ruta o experiencia",
  evento: "Evento",
};

const ETIQUETAS_CONTACTO = {
  telefono: "Teléfono",
  correo: "Correo",
  sitio_web: "Sitio web",
  red_social: "Red social",
};

const error = document.querySelector("#error");
const cargando = document.querySelector("#cargando");
const formulario = document.querySelector("#formulario");
const exito = document.querySelector("#exito");
const exitoTexto = document.querySelector("#exito-texto");
const barra = document.querySelector("#barra");
const progresoTexto = document.querySelector("#progreso-texto");
const municipio = document.querySelector("#municipio");
const categoria = document.querySelector("#categoria");
const ayudaCategoria = document.querySelector("#ayuda-categoria");
const contactos = document.querySelector("#contactos");
const botonAgregarContacto = document.querySelector("#agregar-contacto");
const anterior = document.querySelector("#anterior");
const siguiente = document.querySelector("#siguiente");
const guardar = document.querySelector("#guardar");
const guardarEnviar = document.querySelector("#guardar-enviar");
const resumen = document.querySelector("#resumen");
const usarUbicacion = document.querySelector("#usar-ubicacion");
const cerrarBoton = document.querySelector("#cerrar");
const cerrarExito = document.querySelector("#cerrar-exito");

let paso = 1;
let municipios = [];
let categorias = [];
const nativo = mainButtonDisponible();

cerrarBoton.addEventListener("click", cerrar);
cerrarExito.addEventListener("click", cerrar);
configurarBotonAtras(() => {
  if (paso > 1) {
    paso -= 1;
    actualizarPaso();
  } else {
    cerrar();
  }
});

formulario.addEventListener("submit", (evento) => evento.preventDefault());
document.querySelectorAll('input[name="tipo"]').forEach((radio) => {
  radio.addEventListener("change", () => {
    filtrarCategorias();
    actualizarSeccionesTipo();
  });
});

botonAgregarContacto.addEventListener("click", () => agregarContacto());
anterior.addEventListener("click", () => {
  if (paso > 1) {
    paso -= 1;
    actualizarPaso();
  }
});
siguiente.addEventListener("click", avanzar);
guardar.addEventListener("click", () => enviar(false));
guardarEnviar.addEventListener("click", () => enviar(true));
usarUbicacion.addEventListener("click", usarMiUbicacion);

agregarContacto();
cargarOpciones();

async function cargarOpciones() {
  try {
    const [listaMunicipios, listaCategorias] = await Promise.all([
      pedirJson("/api/v1/municipios/activos"),
      pedirJson("/api/v1/categorias"),
    ]);
    municipios = listaMunicipios;
    categorias = listaCategorias;
    if (!municipios.length) {
      throw new Error("No hay municipios activos para publicar.");
    }
    municipio.replaceChildren();
    municipio.append(crearElemento("option", null, "Elige un municipio"));
    municipio.firstElementChild.value = "";
    municipios.forEach((item) => {
      const opcion = crearElemento("option", null, item.nombre);
      opcion.value = String(item.identificador);
      municipio.append(opcion);
    });
    cargando.classList.add("oculto");
    formulario.classList.remove("oculto");
    actualizarSeccionesTipo();
    actualizarPaso();
  } catch (fallo) {
    cargando.classList.add("oculto");
    mostrarError(error, fallo.message);
  }
}

function tipoSeleccionado() {
  return document.querySelector('input[name="tipo"]:checked')?.value || "";
}

function filtrarCategorias() {
  const tipo = tipoSeleccionado();
  const anteriorValor = categoria.value;
  categoria.replaceChildren();
  const inicial = crearElemento("option", null, "Elige una categoría");
  inicial.value = "";
  categoria.append(inicial);
  const disponibles = categorias.filter((item) => !item.tipo || item.tipo === tipo);
  disponibles.forEach((item) => {
    const opcion = crearElemento("option", null, item.nombre);
    opcion.value = String(item.identificador);
    categoria.append(opcion);
  });
  if (disponibles.some((item) => String(item.identificador) === anteriorValor)) {
    categoria.value = anteriorValor;
  }
  ayudaCategoria.textContent = disponibles.length
    ? ""
    : "No hay categorías disponibles para este tipo.";
}

function actualizarSeccionesTipo() {
  const tipo = tipoSeleccionado();
  document.querySelectorAll("[data-tipo]").forEach((seccion) => {
    seccion.classList.toggle("oculto", seccion.dataset.tipo !== tipo);
  });
}

function avanzar() {
  const problema = validarPaso(paso);
  if (problema) {
    mostrarError(error, problema);
    return;
  }
  limpiarError(error);
  if (paso < 6) {
    paso += 1;
    actualizarPaso();
  }
}

function actualizarPaso() {
  document.querySelectorAll("[data-paso]").forEach((seccion) => {
    seccion.classList.toggle("oculto", Number(seccion.dataset.paso) !== paso);
  });
  barra.style.width = `${(paso / 6) * 100}%`;
  progresoTexto.textContent = `Paso ${paso} de 6`;
  if (nativo) {
    anterior.classList.add("oculto");
    siguiente.classList.add("oculto");
    guardarEnviar.classList.add("oculto");
    guardar.classList.toggle("oculto", paso !== 6);
    configurarAccionPrincipal(() => {
      if (paso === 6) {
        enviar(true);
      } else {
        avanzar();
      }
    });
    mostrarBotonPrincipal(paso === 6 ? "Guardar y enviar" : "Siguiente →");
  } else {
    anterior.classList.toggle("oculto", paso === 1);
    siguiente.classList.toggle("oculto", paso === 6);
    guardar.classList.toggle("oculto", paso !== 6);
    guardarEnviar.classList.toggle("oculto", paso !== 6);
  }
  if (paso === 6) construirResumen();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function agregarContacto(tipo = "telefono", valor = "") {
  const fila = crearElemento("div", "contacto");
  fila.dataset.contacto = "1";

  const selector = crearElemento("select");
  selector.setAttribute("aria-label", "Tipo de contacto");
  Object.entries(ETIQUETAS_CONTACTO).forEach(([clave, etiqueta]) => {
    const opcion = crearElemento("option", null, etiqueta);
    opcion.value = clave;
    selector.append(opcion);
  });
  selector.value = tipo;

  const entrada = crearElemento("input");
  entrada.placeholder = "Dato de contacto";
  entrada.setAttribute("aria-label", "Dato de contacto");
  entrada.value = valor;

  const quitar = crearElemento("button", "boton boton-secundario boton-icono", "✕");
  quitar.type = "button";
  quitar.setAttribute("aria-label", "Quitar contacto");
  quitar.addEventListener("click", () => {
    if (contactos.children.length <= 1) return;
    fila.remove();
    actualizarBotonesContacto();
  });

  fila.append(selector, entrada, quitar);
  contactos.append(fila);
  actualizarBotonesContacto();
}

function actualizarBotonesContacto() {
  const filas = [...contactos.children];
  filas.forEach((fila) => {
    const boton = fila.querySelector("button");
    if (boton) boton.disabled = filas.length <= 1;
  });
}

function leerContactos() {
  return [...contactos.querySelectorAll("[data-contacto]")].map((fila) => ({
    tipo: fila.querySelector("select")?.value || "",
    valor: (fila.querySelector("input")?.value || "").trim(),
  }));
}

function validarPaso(numero) {
  if (numero === 1 && !tipoSeleccionado()) {
    return "Elige el tipo de publicación.";
  }
  if (numero === 2) {
    if (!municipio.value) return "Elige un municipio.";
    if (!categoria.value) return "Elige una categoría.";
  }
  if (numero === 3) {
    if ((document.querySelector("#nombre").value || "").trim().length < 3) {
      return "El nombre debe tener al menos 3 caracteres.";
    }
    if ((document.querySelector("#descripcion").value || "").trim().length < 10) {
      return "La descripción debe tener al menos 10 caracteres.";
    }
  }
  if (numero === 4) {
    if (tipoSeleccionado() === "evento") {
      const inicio = document.querySelector("#fecha_inicio").value;
      const fin = document.querySelector("#fecha_fin").value;
      if (!inicio) return "Los eventos necesitan una fecha de inicio.";
      if (fin && fin < inicio) {
        return "La fecha de fin no puede ser anterior a la de inicio.";
      }
    }
    const precio = document.querySelector("#precio_referencia").value;
    if (precio !== "" && Number(precio) < 0) {
      return "El precio no puede ser negativo.";
    }
  }
  if (numero === 5) {
    const lista = leerContactos().filter((item) => item.valor);
    if (!lista.length) return "Agrega al menos un canal de contacto.";
    for (const item of lista) {
      if (item.valor.length < 3) {
        return "Cada contacto debe tener al menos 3 caracteres.";
      }
      if (item.tipo === "correo" && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(item.valor)) {
        return "El correo electrónico no tiene un formato válido.";
      }
      if (item.tipo === "sitio_web" && !/^https?:\/\//i.test(item.valor)) {
        return "El sitio web debe empezar por http:// o https://.";
      }
    }
  }
  return "";
}

function construirResumen() {
  resumen.replaceChildren();
  const tipo = tipoSeleccionado();
  agregarResumen("Tipo", ETIQUETAS_TIPO[tipo] || tipo);
  agregarResumen("Municipio", municipio.selectedOptions[0]?.textContent || "");
  agregarResumen("Categoría", categoria.selectedOptions[0]?.textContent || "");
  agregarResumen("Nombre", document.querySelector("#nombre").value);
  agregarResumen("Descripción", document.querySelector("#descripcion").value);
  if (tipo === "atractivo") {
    agregarResumen("Tipo de atractivo", document.querySelector("#tipo_atractivo").value);
  }
  if (tipo === "establecimiento") {
    agregarResumen("Tipo de establecimiento", document.querySelector("#tipo_establecimiento").value);
    agregarResumen("Horario", document.querySelector("#horario").value);
    agregarResumen("Servicios", document.querySelector("#servicios").value);
  }
  if (tipo === "ruta") {
    agregarResumen("Duración", document.querySelector("#duracion").value);
    agregarResumen("Dificultad", document.querySelector("#dificultad").value);
    agregarResumen("Precio de referencia", document.querySelector("#precio_referencia").value);
  }
  if (tipo === "evento") {
    agregarResumen("Fecha de inicio", fechaLegible(document.querySelector("#fecha_inicio").value));
    agregarResumen("Fecha de fin", fechaLegible(document.querySelector("#fecha_fin").value));
    agregarResumen("Lugar", document.querySelector("#lugar").value);
  }
  agregarResumen(
    "Contactos",
    leerContactos()
      .filter((item) => item.valor)
      .map((item) => `${ETIQUETAS_CONTACTO[item.tipo] || item.tipo}: ${item.valor}`)
      .join(" · ")
  );
  agregarResumen("Dirección", document.querySelector("#direccion").value);
}

function agregarResumen(etiqueta, valor) {
  if (!valor) return;
  const bloque = crearElemento("div");
  bloque.append(crearElemento("dt", null, etiqueta));
  bloque.append(crearElemento("dd", null, valor));
  resumen.append(bloque);
}

function construirPayload() {
  const tipo = tipoSeleccionado();
  const numero = (selector) => {
    const valor = document.querySelector(selector).value;
    return valor === "" ? null : Number(valor);
  };
  const texto = (selector) => {
    const valor = (document.querySelector(selector).value || "").trim();
    return valor || null;
  };
  const payload = {
    tipo,
    nombre: (document.querySelector("#nombre").value || "").trim(),
    descripcion: (document.querySelector("#descripcion").value || "").trim(),
    municipio_id: Number(municipio.value),
    categoria_id: Number(categoria.value),
    direccion: texto("#direccion"),
    latitud: numero("#latitud"),
    longitud: numero("#longitud"),
    contactos: leerContactos().filter((item) => item.valor),
    tipo_atractivo: null,
    tipo_establecimiento: null,
    horario: null,
    servicios: null,
    duracion: null,
    dificultad: null,
    precio_referencia: null,
    fecha_inicio: null,
    fecha_fin: null,
    lugar: null,
  };
  if (tipo === "atractivo") {
    payload.tipo_atractivo = texto("#tipo_atractivo");
  } else if (tipo === "establecimiento") {
    payload.tipo_establecimiento = texto("#tipo_establecimiento");
    payload.horario = texto("#horario");
    payload.servicios = texto("#servicios");
  } else if (tipo === "ruta") {
    payload.duracion = texto("#duracion");
    payload.dificultad = texto("#dificultad");
    payload.precio_referencia = numero("#precio_referencia");
  } else if (tipo === "evento") {
    payload.fecha_inicio = texto("#fecha_inicio");
    payload.fecha_fin = texto("#fecha_fin");
    payload.lugar = texto("#lugar");
  }
  return payload;
}

async function enviar(guardarYEnviar) {
  limpiarError(error);
  for (let numero = 1; numero <= 5; numero += 1) {
    const problema = validarPaso(numero);
    if (problema) {
      paso = numero;
      actualizarPaso();
      mostrarError(error, problema);
      return;
    }
  }

  const initData = await obtenerInitData();
  if (!initData) {
    mostrarError(error, "Abre este formulario desde Telegram para autenticarte.");
    return;
  }

  if (nativo) mostrarBotonPrincipal("Guardando…", true);

  const botones = [guardar, guardarEnviar, anterior, siguiente];
  botones.forEach((boton) => {
    boton.disabled = true;
  });
  try {
    const cabeceras = {
      "Content-Type": "application/json",
      "X-Telegram-Init-Data": initData,
    };
    const creada = await pedirJson("/api/v1/publicaciones", {
      method: "POST",
      headers: cabeceras,
      body: JSON.stringify(construirPayload()),
    });
    let estado = "borrador";
    if (guardarYEnviar) {
      await pedirJson(`/api/v1/publicaciones/propias/${creada.identificador}/enviar`, {
        method: "POST",
        headers: { "X-Telegram-Init-Data": initData },
      });
      estado = "pendiente de revisión";
    }
    ocultarBotonPrincipal();
    configurarBotonAtras(cerrar);
    formulario.classList.add("oculto");
    exito.classList.remove("oculto");
    exitoTexto.textContent = `“${creada.nombre}” quedó como ${estado}.`;
    window.scrollTo({ top: 0, behavior: "smooth" });
  } catch (fallo) {
    mostrarError(error, fallo.message);
    if (nativo) {
      mostrarBotonPrincipal(paso === 6 ? "Guardar y enviar" : "Siguiente →");
    }
    botones.forEach((boton) => {
      boton.disabled = false;
    });
  }
}

function usarMiUbicacion() {
  if (!navigator.geolocation) {
    mostrarError(error, "Este dispositivo no permite obtener la ubicación.");
    return;
  }
  usarUbicacion.disabled = true;
  navigator.geolocation.getCurrentPosition(
    (posicion) => {
      document.querySelector("#latitud").value = posicion.coords.latitude.toFixed(6);
      document.querySelector("#longitud").value = posicion.coords.longitude.toFixed(6);
      usarUbicacion.disabled = false;
      limpiarError(error);
    },
    () => {
      usarUbicacion.disabled = false;
      mostrarError(error, "No se pudo obtener la ubicación. Escribe las coordenadas.");
    },
    { enableHighAccuracy: true, timeout: 10000 }
  );
}
