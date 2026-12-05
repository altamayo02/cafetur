import {
  cerrar,
  configurarBotonAtras,
  crearElemento,
  enTelegram,
  iniciarTelegram,
  mostrarError,
  parametro,
  pedirJson,
  urlMedio,
  vibrar,
} from "./comun.js";

iniciarTelegram();

const titulo = document.querySelector("#titulo");
const subtitulo = document.querySelector("#subtitulo");
const error = document.querySelector("#error");
const cargando = document.querySelector("#cargando");
const contenido = document.querySelector("#contenido");
const imagen = document.querySelector("#imagen");
const alternativo = document.querySelector("#alternativo");
const contador = document.querySelector("#contador");
const miniaturas = document.querySelector("#miniaturas");
const anterior = document.querySelector("#anterior");
const siguiente = document.querySelector("#siguiente");
const cerrarBoton = document.querySelector("#cerrar");

let imagenes = [];
let indice = 0;

cerrarBoton.addEventListener("click", cerrar);
if (enTelegram()) cerrarBoton.classList.add("oculto");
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
    const partes = [publicacion.municipio, publicacion.categoria].filter(Boolean);
    subtitulo.textContent = partes.join(" · ");

    const lista = (publicacion.imagenes || []).map((item) => ({
      ruta: item.ruta,
      texto: item.texto_alternativo || publicacion.nombre,
      principal: Boolean(item.principal),
    }));
    if (lista.length === 0 && publicacion.imagen_principal) {
      lista.push({
        ruta: publicacion.imagen_principal,
        texto: publicacion.nombre,
        principal: true,
      });
    }
    if (lista.length === 0) {
      cargando.textContent = "Esta publicación todavía no tiene imágenes.";
      return;
    }

    imagenes = lista;
    indice = imagenes.findIndex((item) => item.principal);
    if (indice < 0) indice = 0;

    cargando.classList.add("oculto");
    contenido.classList.remove("oculto");
    render();

    anterior.addEventListener("click", () => mover(-1));
    siguiente.addEventListener("click", () => mover(1));
    document.addEventListener("keydown", (evento) => {
      if (evento.key === "ArrowLeft") mover(-1);
      if (evento.key === "ArrowRight") mover(1);
    });

    let inicio = null;
    contenido.addEventListener("touchstart", (evento) => {
      inicio = evento.touches[0]?.clientX ?? null;
    }, { passive: true });
    contenido.addEventListener("touchend", (evento) => {
      if (inicio === null) return;
      const fin = evento.changedTouches[0]?.clientX ?? inicio;
      const diferencia = fin - inicio;
      if (Math.abs(diferencia) > 40) mover(diferencia < 0 ? 1 : -1);
      inicio = null;
    }, { passive: true });
  } catch (fallo) {
    cargando.classList.add("oculto");
    mostrarError(error, fallo.message);
  }
}

function mover(delta) {
  indice = (indice + delta + imagenes.length) % imagenes.length;
  vibrar();
  pintar();
}

function render() {
  miniaturas.replaceChildren();
  imagenes.forEach((item, posicion) => {
    const boton = crearElemento("button");
    boton.type = "button";
    boton.setAttribute("aria-label", `Imagen ${posicion + 1}`);
    const miniatura = crearElemento("img");
    miniatura.src = urlMedio(item.ruta);
    miniatura.alt = item.texto;
    miniatura.loading = "lazy";
    boton.append(miniatura);
    boton.addEventListener("click", () => {
      indice = posicion;
      vibrar();
      pintar();
    });
    miniaturas.append(boton);
  });
  pintar();
}

function pintar() {
  const actual = imagenes[indice];
  imagen.src = urlMedio(actual.ruta);
  imagen.alt = actual.texto;
  alternativo.textContent = actual.texto;
  contador.textContent = `${indice + 1} de ${imagenes.length}`;
  [...miniaturas.children].forEach((boton, posicion) => {
    boton.classList.toggle("activa", posicion === indice);
  });
}

imagen.addEventListener("error", () => {
  alternativo.textContent = "No se pudo cargar esta imagen.";
});
