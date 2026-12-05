// Reporte operativo del administrador dentro de Telegram.

import {
  cerrar,
  configurarBotonAtras,
  crearElemento,
  enTelegram,
  fechaLegible,
  iniciarTelegram,
  mostrarError,
  obtenerInitData,
  pedirJson,
  vibrar,
} from "./comun.js";

const PERIODOS = [7, 30, 90];

const ETIQUETAS_ESTADO = {
  recibida: "Recibida",
  en_revision: "En revisión",
  respondida: "Respondida",
  aceptada: "Aceptada",
  aceptada_auto: "Aceptada automáticamente",
  rechazada: "Rechazada",
  cancelada: "Cancelada",
  anulada: "Anulada",
  vencida: "Vencida",
};

const subtitulo = document.querySelector("#subtitulo");
const periodos = document.querySelector("#periodos");
const resumen = document.querySelector("#resumen");
const estados = document.querySelector("#estados");
const sinEstados = document.querySelector("#sin-estados");
const cargando = document.querySelector("#cargando");
const contenido = document.querySelector("#contenido");
const error = document.querySelector("#error");
const cerrarBoton = document.querySelector("#cerrar");

let periodo = 30;

iniciarTelegram();
configurarBotonAtras(cerrar);
cerrarBoton.addEventListener("click", cerrar);
if (enTelegram()) cerrarBoton.classList.add("oculto");

function hoyEnBogota() {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "America/Bogota" }).format(new Date());
}

function restarDias(fecha, dias) {
  const [anio, mes, dia] = fecha.split("-").map(Number);
  const resultado = new Date(Date.UTC(anio, mes - 1, dia));
  resultado.setUTCDate(resultado.getUTCDate() - dias);
  return resultado.toISOString().slice(0, 10);
}

function rangoDelPeriodo() {
  const hasta = hoyEnBogota();
  return { desde: restarDias(hasta, periodo - 1), hasta };
}

function pintarPeriodos() {
  periodos.replaceChildren();
  for (const dias of PERIODOS) {
    const boton = crearElemento("button", "boton boton-secundario", `${dias} días`);
    boton.type = "button";
    boton.setAttribute("aria-pressed", String(dias === periodo));
    if (dias === periodo) boton.classList.add("activo");
    boton.addEventListener("click", () => {
      if (dias === periodo) return;
      periodo = dias;
      vibrar();
      pintarPeriodos();
      cargar();
    });
    periodos.appendChild(boton);
  }
}

function crearIndicador(etiqueta, valor, detalle) {
  const tarjeta = crearElemento("div", "kpi");
  tarjeta.appendChild(crearElemento("span", "kpi-etiqueta", etiqueta));
  tarjeta.appendChild(crearElemento("strong", "kpi-valor", String(valor)));
  if (detalle) tarjeta.appendChild(crearElemento("span", "kpi-detalle", detalle));
  return tarjeta;
}

function pintarResumen(datos) {
  resumen.replaceChildren(
    crearIndicador("Pendientes", datos.publicaciones_pendientes, "por revisar"),
    crearIndicador("Publicadas", datos.publicaciones_publicadas, "en el catálogo"),
    crearIndicador("Prestadores", datos.prestadores_activos, "activos"),
    crearIndicador("Solicitudes", datos.solicitudes_recibidas, "en el periodo"),
  );
}

function pintarEstados(datos) {
  estados.replaceChildren();
  const entradas = Object.entries(datos.solicitudes_por_estado || {});
  if (entradas.length === 0) {
    sinEstados.classList.remove("oculto");
    return;
  }
  sinEstados.classList.add("oculto");
  const maximo = Math.max(...entradas.map(([, total]) => total), 1);
  for (const [estado, total] of entradas) {
    const fila = crearElemento("div", "estado");
    const encabezado = crearElemento("div", "estado-fila");
    encabezado.appendChild(
      crearElemento("span", "estado-nombre", ETIQUETAS_ESTADO[estado] || estado),
    );
    encabezado.appendChild(crearElemento("span", "estado-total", String(total)));
    fila.appendChild(encabezado);
    const barra = crearElemento("div", "barra-estado");
    const relleno = crearElemento("span");
    relleno.style.width = `${Math.max((total / maximo) * 100, 4)}%`;
    barra.appendChild(relleno);
    fila.appendChild(barra);
    estados.appendChild(fila);
  }
}

function mensajeDeFallo(fallo) {
  const texto = String(fallo?.message || fallo || "");
  const minusculas = texto.toLowerCase();
  if (texto.includes("403") || minusculas.includes("permiso")) {
    return "Solo el administrador puede consultar reportes.";
  }
  if (texto.includes("401")) {
    return "Abre este reporte desde Telegram para autenticarte.";
  }
  return texto || "No se pudo cargar el reporte.";
}

async function cargar() {
  error.classList.add("oculto");
  contenido.classList.add("oculto");
  cargando.classList.remove("oculto");

  const initData = await obtenerInitData();
  if (!initData) {
    cargando.classList.add("oculto");
    mostrarError(error, "Abre este reporte desde Telegram para autenticarte.");
    return;
  }

  const { desde, hasta } = rangoDelPeriodo();
  try {
    const datos = await pedirJson(`/api/v1/reportes?desde=${desde}&hasta=${hasta}`, {
      headers: { "X-Telegram-Init-Data": initData },
    });
    subtitulo.textContent = `Del ${fechaLegible(datos.desde)} al ${fechaLegible(datos.hasta)}`;
    pintarResumen(datos);
    pintarEstados(datos);
    cargando.classList.add("oculto");
    contenido.classList.remove("oculto");
  } catch (fallo) {
    cargando.classList.add("oculto");
    mostrarError(error, mensajeDeFallo(fallo));
  }
}

pintarPeriodos();
cargar();
