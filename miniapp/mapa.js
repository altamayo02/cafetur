import {
  abrirEnlace,
  cerrar,
  configurarBotonAtras,
  enTelegram,
  iniciarTelegram,
  mostrarError,
  parametro,
  pedirJson,
  tg,
} from "./comun.js";

iniciarTelegram();

const titulo = document.querySelector("#titulo");
const subtitulo = document.querySelector("#subtitulo");
const error = document.querySelector("#error");
const cargando = document.querySelector("#cargando");
const contenido = document.querySelector("#contenido");
const mapaElemento = document.querySelector("#mapa");
const respaldo = document.querySelector("#respaldo");
const respaldoTexto = document.querySelector("#respaldo-texto");
const externo = document.querySelector("#externo");
const cerrarBoton = document.querySelector("#cerrar");

cerrarBoton.addEventListener("click", cerrar);
if (enTelegram()) cerrarBoton.classList.add("oculto");
externo.addEventListener("click", (evento) => {
  evento.preventDefault();
  abrirEnlace(externo.href);
});
configurarBotonAtras(cerrar);

const identificador = Number(parametro("id"));
if (!Number.isInteger(identificador) || identificador <= 0) {
  mostrarError(error, "Falta el identificador de la publicación.");
  cargando.classList.add("oculto");
} else {
  cargar(identificador);
}

async function cargar(publicacionId) {
  try {
    const publicacion = await pedirJson(`/api/v1/publicaciones/${publicacionId}`);
    titulo.textContent = publicacion.nombre;
    subtitulo.textContent = publicacion.municipio || "";
    const referencia = [publicacion.direccion, publicacion.municipio]
      .filter(Boolean)
      .join(", ");
    cargando.classList.add("oculto");

    const latitud = Number(publicacion.latitud);
    const longitud = Number(publicacion.longitud);
    const tieneUbicacion =
      Number.isFinite(latitud) &&
      Number.isFinite(longitud) &&
      !(latitud === 0 && longitud === 0);

    if (!tieneUbicacion) {
      respaldoTexto.textContent =
        `Esta publicación no tiene coordenadas${referencia ? ` (${referencia})` : ""}. ` +
        "Puedes buscarla en OpenStreetMap.";
      externo.href = `https://www.openstreetmap.org/search?query=${encodeURIComponent(
        [publicacion.nombre, publicacion.municipio, publicacion.direccion]
          .filter(Boolean)
          .join(", ")
      )}`;
      contenido.classList.remove("oculto");
      mapaElemento.classList.add("oculto");
      respaldo.classList.remove("oculto");
      return;
    }

    externo.href = `https://www.openstreetmap.org/?mlat=${latitud}&mlon=${longitud}#map=16/${latitud}/${longitud}`;
    contenido.classList.remove("oculto");

    if (typeof L === "undefined") {
      respaldoTexto.textContent =
        `No se pudo cargar el mapa interactivo${referencia ? ` (${referencia})` : ""}. ` +
        "Puedes abrirlo en OpenStreetMap.";
      mapaElemento.classList.add("oculto");
      respaldo.classList.remove("oculto");
      return;
    }

    respaldo.classList.add("oculto");

    const mapa = L.map(mapaElemento, {
      center: [latitud, longitud],
      zoom: 16,
      zoomControl: true,
      scrollWheelZoom: true,
    });

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">colaboradores de OpenStreetMap</a>, licencia ODbL',
    }).addTo(mapa);

    L.marker([latitud, longitud])
      .addTo(mapa)
      .bindPopup(
        `<strong>${escapar(publicacion.nombre)}</strong><br>${escapar(
          publicacion.direccion || publicacion.municipio || ""
        )}`
      )
      .openPopup();

    setTimeout(() => mapa.invalidateSize(), 80);
    window.addEventListener("resize", () => mapa.invalidateSize());
    tg?.onEvent?.("viewportChanged", () => mapa.invalidateSize());
  } catch (fallo) {
    cargando.classList.add("oculto");
    mostrarError(error, fallo.message);
  }
}

function escapar(valor) {
  return String(valor ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}
