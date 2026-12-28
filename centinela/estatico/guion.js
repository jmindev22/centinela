// Actualiza la portada y las caídas sin recargar. Solo cambia las partes que son distintas.
const partes = ["dicho", "flota", "lista", "caidas"];

// Todas las animaciones cuentan desde el mismo momento: al cambiar una parte, las olas no saltan.
function acompasar(parte) {
  for (const animacion of parte.getAnimations({ subtree: true })) animacion.startTime = 0;
}

async function actualizar() {
  if (document.hidden) return;
  try {
    const respuesta = await fetch(location.pathname, { headers: { Accept: "text/html" } });
    if (respuesta.redirected) return location.assign("/entrar");
    if (!respuesta.ok) return;
    const nueva = new DOMParser().parseFromString(await respuesta.text(), "text/html");
    for (const id of partes) {
      const antes = document.getElementById(id);
      const ahora = nueva.getElementById(id);
      // Si alguien está usando un botón de esa parte, se espera a la próxima vez.
      if (!antes || !ahora || antes.contains(document.activeElement)) continue;
      if (antes.innerHTML === ahora.innerHTML) continue;
      antes.replaceWith(document.adoptNode(ahora));
      acompasar(ahora);
    }
  } catch {
    // Sin conexión con Centinela: se vuelve a intentar en la próxima vuelta.
  }
}

if (partes.some((id) => document.getElementById(id))) {
  acompasar(document.documentElement);
  setInterval(actualizar, 10000);
  document.addEventListener("visibilitychange", actualizar);
}

// El puerto solo hace falta en el tipo Puerto.
const tipo = document.querySelector("select[name=tipo]");
if (tipo) {
  const puerto = document.getElementById("campo-puerto");
  const mostrar = () => { puerto.hidden = tipo.value !== "puerto"; };
  tipo.addEventListener("change", mostrar);
  mostrar();
}
