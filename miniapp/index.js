import { cerrar, configurarBotonAtras, iniciarTelegram } from "./comun.js";

iniciarTelegram();
configurarBotonAtras(cerrar);

const entrada = document.querySelector("#publicacion");
const galeria = document.querySelector("#enlace-galeria");
const mapa = document.querySelector("#enlace-mapa");

function actualizar() {
  const valor = entrada.value.trim();
  const sufijo = valor ? `?id=${encodeURIComponent(valor)}` : "";
  galeria.href = `galeria.html${sufijo}`;
  mapa.href = `mapa.html${sufijo}`;
}

entrada.addEventListener("input", actualizar);
actualizar();
