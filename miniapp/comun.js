// Utilidades compartidas por las mini aplicaciones de Cafetur.

export const tg = window.Telegram?.WebApp;

export function iniciarTelegram() {
  try {
    tg?.ready();
    tg?.expand();
  } catch {
    // Fuera de Telegram la aplicación sigue funcionando en el navegador.
  }
}

export function parametro(nombre) {
  return new URLSearchParams(window.location.search).get(nombre);
}

export function cerrar() {
  try {
    tg?.close();
  } catch {
    window.close();
  }
}

export function vibrar() {
  try {
    tg?.HapticFeedback?.impactOccurred("light");
  } catch {
    // Sin respuesta háptica disponible.
  }
}

export function urlMedio(ruta) {
  if (!ruta) return "";
  if (ruta.startsWith("http://") || ruta.startsWith("https://")) return ruta;
  return `${window.location.origin}${ruta.startsWith("/") ? "" : "/"}${ruta}`;
}

export async function pedirJson(url, opciones = {}) {
  const respuesta = await fetch(url, opciones);
  let cuerpo = null;
  const texto = await respuesta.text();
  if (texto) {
    try {
      cuerpo = JSON.parse(texto);
    } catch {
      cuerpo = texto;
    }
  }
  if (!respuesta.ok) {
    throw new Error(mensajeDeError(cuerpo) || `Error ${respuesta.status}`);
  }
  return cuerpo;
}

export function mensajeDeError(detalle) {
  if (!detalle) return "No se pudo completar la operación.";
  if (typeof detalle === "string") return detalle;
  if (Array.isArray(detalle)) {
    return detalle.map((item) => item.msg || item.detail || String(item)).join(" ");
  }
  if (typeof detalle === "object") {
    return detalle.detail || detalle.msg || JSON.stringify(detalle);
  }
  return String(detalle);
}

export async function obtenerInitData() {
  if (tg?.initData) return tg.initData;
  try {
    const datos = await pedirJson("/api/v1/dev/init-data");
    return datos.init_data || "";
  } catch {
    return "";
  }
}

export function crearElemento(etiqueta, clase, texto) {
  const elemento = document.createElement(etiqueta);
  if (clase) elemento.className = clase;
  if (texto !== undefined && texto !== null) elemento.textContent = texto;
  return elemento;
}

export function mostrarError(contenedor, mensaje) {
  if (!contenedor) return;
  contenedor.textContent = mensaje;
  contenedor.classList.remove("oculto");
}

export function limpiarError(contenedor) {
  if (!contenedor) return;
  contenedor.textContent = "";
  contenedor.classList.add("oculto");
}

export function fechaLegible(valor) {
  if (!valor) return "";
  const [anio, mes, dia] = valor.split("-");
  if (!anio || !mes || !dia) return valor;
  return `${dia}/${mes}/${anio}`;
}
