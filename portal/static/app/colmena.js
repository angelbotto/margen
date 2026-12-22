/* Ajustes → Agentes: la cuenta de Colmena conectada y los avisos a un canal. Sin Colmena configurada, nada de esto aparece. */
import { api, h, icon, portal, safe, state, toast, when } from "./core.js?v=869e9463bb0d";
const button = (label, ic, act, more = {}) => {
  const b = h("button", { type: "button", class: "ui-btn", ...more }, ic && icon(ic), label);
  b.addEventListener("click", safe(async () => {
    b.disabled = true;
    try { await act(b); } finally { b.disabled = false; }
  }));
  return b;
};
const row = (title, sub, ...controls) => h("div", { class: "srow" }, h("span", { class: "bd" }, h("b", null, title), sub), h("span", { class: "sacts" }, controls));
const send = (path, method, body = {}) => api(path, { method, body: JSON.stringify(body) });

function accounts({ identities }, redraw) {
  return h("section", { class: "ui-card colmena" }, h("h2", null, "Entrar con Colmena"),
    identities.length ? identities.map((i) => row("Colmena en " + i.server, h("small", null, "Conectada: " + when(i.created, false) + (identities.length > 1 ? " · persona " + i.person : "") + ". Quien entre a esa cuenta puede entrar a esta."),
      button("Quitar", "x", async () => {
        await send("/api/me/identities/" + i.id, "DELETE");
        toast("Conexión quitada. Esa cuenta de Colmena ya no entra aquí; las sesiones abiertas siguen.");
        await redraw();
      }, { "aria-label": "Quitar la conexión con Colmena en " + i.server })))
      : h("p", { class: "ui-fine" }, "Aún no conectas una cuenta. Abre Margen desde Colmena y te preguntará si quieres conectarlas."));
}

const STATE = { "": ["good", "Activo"], user: ["", "En pausa"], gone: ["warn", "En pausa"] };
function hookRow(hook, redraw) {
  const [tone, label] = STATE[hook.paused] || STATE.user, path = "/api/me/channel-hooks/" + hook.id;
  const about = [
    h("small", null, hook.host + " · termina en " + hook.tail + " · " + (hook.last_sent ? "último envío: " + when(hook.last_sent) : "sin envíos todavía")),
    hook.error && h("small", { class: "serr" }, hook.error)];
  const named = (verb) => ({ "aria-label": verb + " el aviso de " + hook.space });
  return row(h("span", null, hook.space, " ", h("span", { class: "ui-tag " + tone }, label)), about,
    button("Probar", "send", async () => {
      const result = await send(path + "/test", "POST");
      toast(result.ok ? "Mensaje de prueba enviado. Míralo en el canal." : result.detail);
      await redraw();
    }, named("Probar")),
    button(hook.paused ? "Reanudar" : "Pausar", null, async () => { await send(path, "PATCH", { paused: !hook.paused }); await redraw(); }, named(hook.paused ? "Reanudar" : "Pausar")),
    button("Borrar", "x", async () => { await send(path, "DELETE"); toast("Aviso borrado."); await redraw(); }, named("Borrar")));
}
function notices({ hooks, spaces }, redraw) {
  const space = h("select", { id: "channel-space" }, spaces.map((s) => h("option", { value: s }, s)));
  const url = h("input", { id: "channel-url", type: "url", required: true, autocomplete: "off", spellcheck: "false", placeholder: "https://…/api/hooks/…", "aria-describedby": "channel-help" });
  const create = h("button", { type: "submit", class: "ui-btn pri" }, icon("plus"), "Crear aviso");
  const form = h("form", { class: "sform" },
    h("label", null, "Espacio", space), h("label", { class: "grow" }, "Dirección del webhook", url), create);
  form.addEventListener("submit", safe(async (event) => {
    event.preventDefault();
    create.disabled = true;
    try {
      await send("/api/me/channel-hooks", "POST", { space: space.value, url: url.value });
      toast("Aviso creado. Pruébalo para confirmar que llega.");
      await redraw();
    } finally { create.disabled = false; }
  }));
  return h("section", { class: "ui-card colmena" }, h("h2", null, "Avisos a un canal"),
    h("p", { class: "ui-fine slead" }, "Avisa en un canal de Colmena cuando publicas una versión o alguien comenta. Solo cuenta lo de tus artefactos de un espacio."),
    hooks.map((hook) => hookRow(hook, redraw)),
    spaces.length ? [form, h("p", { class: "ui-fine", id: "channel-help" }, "Copia la dirección del webhook en los ajustes del canal. Es secreta: después solo verás el final. El canal recibe el título y el enlace, también de artefactos privados; nunca el texto de los comentarios.")]
      : h("p", { class: "ui-fine" }, "Publica tu primer artefacto para elegir de qué espacio avisar."));
}
async function colmenaCards() {
  if (!state.authOptions.colmena || !state.user?.verified) return [];
  const box = h("div", { class: "scolmena" });
  const redraw = async () => {
    const [mine, channels] = await Promise.all([api("/api/me/identities"), api("/api/me/channel-hooks")]);
    box.replaceChildren(accounts(mine, redraw), notices(channels, redraw));
  };
  await redraw();
  return [box];
}
Object.assign(portal, { colmenaCards });
