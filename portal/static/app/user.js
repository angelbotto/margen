/* Lo que ve cada persona alrededor de sus vistas: pestañas y fichas de cada lugar, lo que espera en Mis documentos,
   «Nuevo» con tres caminos, Ajustes por secciones y la barra inferior del teléfono. Estilos en portal-user.css. */
import { $, $$, api, avatar, h, icon, portal, safe, state, toast } from "./core.js?v=869e9463bb0d";

const INSIDE = { archived: "mine", notifications: "inbox", themes: "public", components: "public", connections: "settings" };
const place = (view) => INSIDE[view] || view;
const click = (view) => $('[data-view="' + view + '"]')?.click();

/* ---------- Pestañas y fichas de cada lugar ---------- */
const CHIPS = [
  ["all", "Todos"],
  ["drafts", "Borradores"],
  ["sharedby", "Compartidos por mí"],
  ["archived", "Archivados"],
];
const TABS = {
  inbox: [["notifications", "Para ti", "bell"], ["inbox", "Todos los comentarios", "msg"]],
  public: [["public", "Públicos", "globe"], ["themes", "Estilos", "palette"], ["components", "Componentes", "layers"]],
};
function chip() {
  if (state.view === "archived") return "archived";
  if ($("#pending-filter").value === "drafts") return "drafts";
  if ($("#access-filter").value === "shared") return "sharedby";
  return "all";
}
function setChip(key) {
  if (key === "archived") return click("archived");
  if (state.view !== "mine") {
    state.pendingChip = key;
    return click("mine");
  }
  $("#pending-filter").value = key === "drafts" ? "drafts" : "";
  $("#access-filter").value = key === "sharedby" ? "shared" : "";
  $("#access-filter").dispatchEvent(new Event("change"));
  drawTabs();
}
function drawTabs() {
  const box = $("#view-tabs");
  const where = place(state.view);
  box.replaceChildren();
  if (!state.user?.verified && where !== "public") { box.hidden = true; return; }
  if (where === "mine") {
    const now = chip();
    box.append(h("div", { class: "ui-chips", role: "group", "aria-label": "Mostrar" },
      CHIPS.map(([key, label]) => h("button", { type: "button", class: "ui-chip", "data-chip": key, "aria-pressed": String(now === key), onclick: () => setChip(key) }, label))));
  } else if (TABS[where]) {
    box.append(h("div", { class: "ui-seg", role: "group", "aria-label": $("#library-title").textContent },
      TABS[where].map(([view, label, ic]) => h("button", { type: "button", "data-tab-view": view, "aria-pressed": String(state.view === view), onclick: () => state.view !== view && click(view) },
        icon(ic), label))));
  }
  box.hidden = !box.children.length;
}
function viewChanged() {
  if (state.pendingChip) {
    $("#pending-filter").value = state.pendingChip === "drafts" ? "drafts" : "";
    $("#access-filter").value = state.pendingChip === "sharedby" ? "shared" : "";
    state.pendingChip = null;
  }
  document.body.dataset.place = place(state.view);
  drawTabs();
  $("#attention").hidden = true;
  $("#shell-count").textContent = "";
  for (const b of $$("#tabbar [data-tab]")) {
    const tab = b.dataset.tab, where = place(state.view);
    b.setAttribute("aria-current", String(tab === "more" ? !["mine", "shared", "inbox"].includes(where) : tab === where));
  }
}

/* ---------- Lo que espera en Mis documentos ---------- */
function attention(summary) {
  const box = $("#attention");
  const items = [];
  const open = summary?.open_comments || 0, notices = Number($("#notification-count").textContent) || 0;
  if (notices) items.push(["notifications", "bell", "info", notices === 1 ? "1 aviso nuevo para ti" : notices + " avisos nuevos para ti", "Menciones, respuestas y comentarios asignados"]);
  if (open) items.push(["inbox", "msg", "warn", open === 1 ? "1 comentario espera respuesta" : open + " comentarios esperan respuesta", "Hilos abiertos en tus documentos"]);
  box.replaceChildren(...items.map(([view, ic, tone, title, sub]) => h("button", { type: "button", class: "attn " + tone, onclick: () => click(view) },
    h("span", { class: "ic" }, icon(ic, "")), h("span", null, h("b", null, title), h("small", null, sub)), h("span", { class: "go" }, icon("chev")))));
  box.hidden = !items.length || state.view !== "mine" || chip() !== "all" || !!$("#space-filter").value || !!$("#search").value;
}

/* ---------- Nuevo: subir, empezar con un estilo o pedírselo a tu agente ---------- */
const ESTILOS = [
  ["producto", "Producto", "Sobria y neutra, como una herramienta"],
  ["tecnica", "Técnica oscura", "Mono para cifras, fondo oscuro"],
  ["calida", "Cálida de marca", "Redonda, con color y cercana"],
  ["editorial", "Editorial refinada", "Serif para ensayos y memos"],
];
const PREF = "margen-estilo-preferido";
const PATHS = [
  ["upload", "upload", "Subir un archivo", "HTML, PDF o ZIP"],
  ["style", "palette", "Empezar con un estilo", "Elige cómo se verá"],
  ["agent", "bot", "Pedírselo a tu agente", "Claude, Codex o Hermes"],
];
const N = { path: "style", estilo: "producto", dialog: null, agents: null };
const mini = (key) => h("span", { class: "estilo-mini", "data-estilo-mini": key, "aria-hidden": "true" }, h("i"), h("b"), h("b"), h("span", null, h("s"), h("s")));
const estiloName = () => (ESTILOS.find(([k]) => k === N.estilo) || ESTILOS[0])[1];
function instruction() {
  return "Crea en Margen un documento con el estilo «" + estiloName() + "» (estilo: " + N.estilo + ") sobre: …\nPublícalo privado en mi espacio Personal.";
}
async function copyText(text, done) {
  try { await navigator.clipboard.writeText(text); toast(done); }
  catch { $("#copy-text").value = text; $("#text-dialog").showModal(); }
}
function drawNew() {
  const d = N.dialog;
  const paths = h("div", { class: "nd-paths", role: "group", "aria-label": "Cómo quieres empezar" },
    PATHS.map(([key, ic, label, sub]) => h("button", { type: "button", class: "nd-path", "data-path": key, "aria-pressed": String(N.path === key), onclick: () => { N.path = key; drawNew(); } },
      h("span", { class: "ic" }, icon(ic, "")), h("span", null, h("b", null, label), h("small", null, sub)))));
  let body, actions;
  if (N.path === "upload") {
    const input = h("input", { type: "file", accept: ".html,.htm,.pdf,.zip", "aria-label": "Elegir HTML, PDF o ZIP" });
    const hand = (files) => { if (!files?.length) return; d.close(); portal.openUpload(files); };
    input.addEventListener("change", () => hand(input.files));
    const drop = h("label", { class: "nd-drop" }, h("span", { class: "ic" }, icon("upload", "")), h("b", null, "Arrastra tu archivo aquí"), h("span", null, "o haz clic para elegirlo"), h("small", null, "HTML o ZIP hasta 15 MB · PDF hasta 12 MB"), input);
    drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.dataset.dragging = ""; });
    drop.addEventListener("dragleave", () => delete drop.dataset.dragging);
    drop.addEventListener("drop", (e) => { e.preventDefault(); hand(e.dataTransfer.files); });
    body = [drop, h("p", { class: "ui-fine" }, "Margen revisa el formato, el tamaño y los recursos antes de crear nada. Tu diseño se conserva; a un PDF o a un documento de Margen le puedes elegir estilo.")];
    actions = [h("button", { type: "button", class: "ui-btn", onclick: () => d.close() }, "Cancelar"),
      h("button", { type: "button", class: "ui-btn pri", onclick: () => input.click() }, icon("upload"), "Elegir archivo")];
  } else if (N.path === "style") {
    body = [h("div", { class: "nd-gallery", role: "radiogroup", "aria-label": "Estilo" },
      ESTILOS.map(([key, name, sub]) => h("button", { type: "button", class: "nd-style", role: "radio", "data-estilo": key, "aria-checked": String(N.estilo === key), onclick: () => { N.estilo = key; drawNew(); } },
        key === "producto" ? h("span", { class: "ui-tag new nd-rec" }, "Por defecto") : null, mini(key), h("b", null, name), h("small", null, sub)))),
      h("p", { class: "ui-fine" }, "Tu agente escribe el documento con este estilo y llega privado a Mis documentos. Si ya tienes un PDF o un documento de Margen, súbelo y Margen le aplica el estilo.")];
    actions = [h("button", { type: "button", class: "ui-btn", onclick: () => { try { localStorage.setItem(PREF, N.estilo); } catch {} d.close(); portal.openUpload(); } }, icon("upload"), "Subir con este estilo"),
      h("button", { type: "button", class: "ui-btn pri", onclick: () => copyText(instruction(), "Instrucción copiada. Pégala en tu agente.") }, icon("copy"), "Copiar instrucción")];
  } else {
    const agents = N.agents == null ? "Revisando tus agentes conectados…"
      : N.agents ? (N.agents === 1 ? "Tienes 1 agente conectado." : "Tienes " + N.agents + " agentes conectados.") : "Aún no conectas un agente.";
    body = [h("p", { class: "nd-lead" }, "Copia esto en tu agente. Publica en tu cuenta y el documento llega privado a Mis documentos."),
      h("pre", { class: "nd-code" }, instruction()),
      h("p", { class: "nd-note" }, icon("bot"), h("span", null, agents + " ", h("a", { href: "/?view=settings&section=agentes", "data-settings": "agentes" }, N.agents ? "Conectar otro" : "Conectar uno")))];
    actions = [h("button", { type: "button", class: "ui-btn", onclick: () => d.close() }, "Cerrar"),
      h("button", { type: "button", class: "ui-btn pri", onclick: () => copyText(instruction(), "Instrucción copiada. Pégala en tu agente.") }, icon("copy"), "Copiar instrucción")];
    if (N.agents == null) api("/api/tokens").then((r) => { N.agents = r.tokens.filter((t) => !t.access).length; if (d.open && N.path === "agent") drawNew(); }).catch(() => { N.agents = 0; });
  }
  d.replaceChildren(
    h("div", { class: "nd-head" }, h("h2", { id: "new-heading" }, "Nuevo documento"), h("button", { type: "button", class: "ui-iconbtn", "aria-label": "Cerrar", onclick: () => d.close() }, icon("x", ""))),
    h("div", { class: "nd-body" }, paths, ...body, h("p", { class: "nd-private" }, icon("lock"), "Empieza privado. Tú decides después con quién compartirlo.")),
    h("div", { class: "nd-foot" }, h("span", { class: "sp" }), ...actions));
  d.querySelector("[data-path][aria-pressed=true]")?.focus({ preventScroll: true });
}
function openNew() {
  if (!state.user?.verified) return location.assign("/login");
  if (!N.dialog) {
    N.dialog = h("dialog", { id: "new-dialog", class: "ui new-dialog", "aria-labelledby": "new-heading" });
    document.body.append(N.dialog);
  }
  N.path = "style";
  try { const saved = localStorage.getItem(PREF); if (ESTILOS.some(([k]) => k === saved)) N.estilo = saved; } catch {}
  drawNew();
  N.dialog.showModal();
}

/* ---------- Ajustes ---------- */
const SECTIONS = [
  ["cuenta", "Cuenta", "user"],
  ["lectura", "Lectura", "type"],
  ["privacidad", "Privacidad", "eyeoff"],
  ["avisos", "Avisos", "bell"],
  ["agentes", "Agentes", "bot"],
  ["dev", "Desarrolladores", "code"],
];
const PREFS = [
  ["size", "Tamaño del texto", [["s", "Pequeño"], ["m", "Normal"], ["l", "Grande"], ["xl", "Muy grande"]], "m"],
  ["measure", "Ancho de línea", [["narrow", "Estrecha"], ["normal", "Normal"], ["wide", "Ancha"]], "normal"],
  ["leading", "Interlineado", [["tight", "Junto"], ["normal", "Normal"], ["loose", "Amplio"]], "normal"],
  ["contrast", "Contraste", [["normal", "Normal"], ["high", "Alto"]], "normal"],
  ["mode", "Modo", [["doc", "Del documento"], ["light", "Claro"], ["dark", "Oscuro"]], "doc"],
];
const row = (title, sub, control) => h("div", { class: "srow" }, h("span", { class: "bd" }, h("b", null, title), sub ? h("small", null, sub) : null), control);
const seg = (label, options, current, pick) => h("div", { class: "ui-seg", role: "group", "aria-label": label },
  options.map(([value, text]) => h("button", { type: "button", "aria-pressed": String(current === value), onclick: () => pick(value) }, text)));
const toggle = (label, on, flip) => {
  const b = h("button", { type: "button", class: "sw", role: "switch", "aria-checked": String(on), "aria-label": label });
  b.addEventListener("click", safe(async () => { b.disabled = true; try { await flip(b.getAttribute("aria-checked") !== "true", b); } finally { b.disabled = false; } }));
  return b;
};
function theme() {
  try { const v = localStorage.getItem("bottifact-portal-dark"); return v === "true" ? "dark" : v === "false" ? "light" : "system"; } catch { return "system"; }
}
function setTheme(mode) {
  try { if (mode === "system") localStorage.removeItem("bottifact-portal-dark"); else localStorage.setItem("bottifact-portal-dark", String(mode === "dark")); } catch {}
  document.documentElement.toggleAttribute("data-dark", mode === "dark" || (mode === "system" && matchMedia("(prefers-color-scheme:dark)").matches));
}
const card = (title, ...kids) => h("section", { class: "ui-card" }, h("h2", null, title), ...kids);
const SETTINGS = {
  cuenta() {
    const u = state.user;
    const appearance = seg("Apariencia de Margen", [["system", "Sistema"], ["light", "Claro"], ["dark", "Oscuro"]], theme(), (mode) => { setTheme(mode); draw("cuenta"); });
    const out = h("button", { type: "button", class: "ui-btn" }, icon("logout"), "Salir");
    out.addEventListener("click", safe(async () => { await api("/api/logout", { method: "POST", body: "{}" }); location.assign("/login"); }));
    return [card("Cuenta",
      h("div", { class: "srow" }, avatar(u.name, u.id, true), h("span", { class: "bd" }, h("b", null, u.name || u.email), h("small", null, u.email || "Entras con Colmena"))),
      row("Apariencia de Margen", "La biblioteca y los menús. Cada documento conserva su propio diseño.", appearance),
      row("Cerrar sesión", "En este navegador.", out))];
  },
  async lectura() {
    const saved = (await api("/api/me/preferences")).preferences || {};
    const value = (key, fallback) => (key === "mode" ? saved.mode || "doc" : saved[key] || fallback);
    const preview = h("p", { class: "sprev" }, "Cerramos 2026 por encima del plan. La propuesta es subir la meta para 2027 y abrir el canal de socios en el segundo trimestre.");
    const paint = () => {
      preview.dataset.size = value("size", "m");
      preview.dataset.measure = value("measure", "normal");
      preview.dataset.leading = value("leading", "normal");
      preview.dataset.contrast = value("contrast", "normal");
      preview.dataset.mode = value("mode", "doc");
    };
    paint();
    const save = async (key, v) => {
      const next = { ...saved };
      if (key === "mode" && v === "doc") delete next.mode;
      else next[key] = v;
      await api("/api/me/preferences", { method: "PUT", headers: { "X-Margen-Reader-Action": "1" }, body: JSON.stringify({ preferences: next }) });
      Object.keys(saved).forEach((k) => delete saved[k]);
      Object.assign(saved, next);
      toast("Preferencia guardada para todos tus documentos.");
    };
    const rows = PREFS.map(([key, label, options, fallback]) => {
      const holder = h("div");
      const paintRow = () => holder.replaceChildren(seg(label, options, value(key, fallback), safe(async (v) => { await save(key, v); paintRow(); paint(); })));
      paintRow();
      return row(label, null, holder);
    });
    return [card("Cómo lees los documentos", h("p", { class: "ui-fine slead" }, "Se aplica a todos los documentos que abras. También lo cambias desde la barra de cualquier documento."), ...rows, h("div", { class: "sprev-box" }, preview))];
  },
  async privacidad() {
    const { hide_reads } = await api("/api/me/privacy");
    return [card("Privacidad",
      row("Ocultar mis lecturas", "Quien comparte un documento contigo te verá como «Lector anónimo» en su Actividad. Tus lecturas siguen contando en los totales.",
        toggle("Ocultar mis lecturas", hide_reads, async (next, b) => {
          await api("/api/me/privacy", { method: "PUT", body: JSON.stringify({ hide_reads: next }) });
          b.setAttribute("aria-checked", String(next));
          $("#hide-reads")?.setAttribute("aria-checked", String(next));
          toast(next ? "Tus lecturas se verán como anónimas." : "Tus lecturas vuelven a mostrar tu nombre.");
        })),
      row("Tus notas privadas", "Solo tú las ves. Nunca salen de tu cuenta, salvo que las incluyas a propósito al copiar contexto para tu agente.", h("span", { class: "ui-tag good" }, icon("lock"), "Solo tú")),
      row("Guardados y me gusta", "Tu lista de guardados es privada. Los «me gusta» los ve quien creó el documento.", null))];
  },
  async avisos() {
    const { frequency } = await api("/api/notifications");
    const holder = h("div");
    const paint = (current) => holder.replaceChildren(seg("Resumen por correo", [["off", "Apagado"], ["daily", "Una vez al día"]], current, safe(async (v) => {
      await api("/api/notifications/settings", { method: "PUT", body: JSON.stringify({ frequency: v }) });
      paint(v);
      toast(v === "daily" ? "Resumen diario activado para tu correo verificado." : "Resumen por correo desactivado.");
    })));
    paint(frequency);
    return [card("Avisos",
      row("Resumen por correo", "Un correo con lo pendiente en tus conversaciones: menciones, respuestas y comentarios asignados.", holder),
      row("En Margen", "Siempre ves en Comentarios → Para ti cuando te mencionan, te responden, te asignan un comentario o comentan en tus documentos.", h("span", { class: "ui-tag" }, "Siempre")))];
  },
  async agentes() {
    const box = h("div", { class: "sagents" });
    await portal.renderConnections(box);
    return [box, ...(await portal.colmenaCards())];
  },
  dev() {
    const go = (label, view, ic) => h("a", { class: "ui-btn", href: "/?view=" + view }, icon(ic), label);
    return [card("Desarrolladores",
      row("Documentación y comunidad", "Cómo funciona Margen, su formato y cómo construir con él. Código abierto, licencia MIT.", go("Abrir", "developers", "ext")),
      row("Aportar un estilo o un componente", "Envíalo para revisión; si se aprueba, aparece en Explorar para todos.", go("Ir a Explorar", "themes", "compass")))];
  },
};
let drawing = 0;
async function draw(section) {
  const root = $("#results");
  const turn = ++drawing;
  state.settingsSection = section;
  if (state.view === "settings")
    history.replaceState(null, "", "/?view=settings" + (section === "cuenta" ? "" : "&section=" + section));
  const nav = h("nav", { class: "snav", "aria-label": "Secciones de Ajustes" }, SECTIONS.map(([key, label, ic]) =>
    h("button", { type: "button", class: "ui-ni", "data-section": key, "aria-current": key === section ? "page" : "false", onclick: () => draw(key) }, icon(ic, ""), h("span", { class: "lbl" }, label))));
  const body = h("div", { class: "sbody", "aria-live": "polite", "aria-busy": "true" });
  root.className = "ui settings";
  root.replaceChildren(nav, body);
  try {
    const parts = await SETTINGS[section]();
    if (turn !== drawing) return;
    body.replaceChildren(...parts);
  } catch (error) {
    if (turn !== drawing) return;
    body.replaceChildren(h("p", { class: "ui-card" }, error.message));
  }
  body.setAttribute("aria-busy", "false");
}
function renderSettings(section) {
  if (!state.user?.verified) return location.assign("/login?next=" + encodeURIComponent(location.pathname + location.search));
  const asked = new URLSearchParams(location.search).get("section");
  const key = [section, state.settingsSection, asked].find((s) => SECTIONS.some(([k]) => k === s)) || "cuenta";
  return draw(key);
}
function openSettings(section) {
  state.settingsSection = section;
  if (document.body.classList.contains("reading")) return location.assign("/?view=settings&section=" + section);
  if (state.view === "settings") return draw(section);
  click("settings");
}

/* ---------- Arranque ---------- */
export function init() {
  document.addEventListener("click", (event) => {
    const target = event.target.closest("[data-new],[data-settings],#shell-account");
    if (target?.matches("[data-new]")) { event.preventDefault(); openNew(); }
    else if (target?.matches("[data-settings]")) { event.preventDefault(); openSettings(target.dataset.settings); }
    else if (target) openSettings("cuenta");
  });
  // Mientras se lee, el menú se abre encima del documento; elegir un lugar lleva a la biblioteca.
  $("#portal-sidebar").addEventListener("click", (event) => {
    if (!document.body.classList.contains("reading")) return;
    const view = event.target.closest("button[data-view]")?.dataset.view;
    const space = event.target.closest(".company-nav [data-value]")?.dataset.value;
    if (!view && !space) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    location.assign(space ? "/?view=mine&space=" + encodeURIComponent(space) : view === "mine" ? "/" : "/?view=" + view);
  }, true);
  for (const b of $$("#tabbar [data-tab]"))
    if (b.dataset.tab !== "more") b.addEventListener("click", () => click(b.dataset.tab));
  const badge = $("#tabbar .tabbar-badge"), notices = $("#notification-count");
  new MutationObserver(() => { badge.textContent = notices.textContent; badge.hidden = !notices.textContent.trim(); }).observe(notices, { childList: true, characterData: true, subtree: true });
  const count = $("#count");
  new MutationObserver(() => { $("#shell-count").textContent = count.textContent; }).observe(count, { childList: true, characterData: true, subtree: true });
  document.addEventListener("keydown", (event) => {
    if (event.key.toLowerCase() !== "n" || event.metaKey || event.ctrlKey || event.altKey || event.repeat) return;
    if (event.target.closest?.("input,textarea,select,[contenteditable]") || document.querySelector("dialog[open]")) return;
    if (document.body.classList.contains("reading") || !state.user?.verified) return;
    event.preventDefault();
    openNew();
  });
  const query = new URLSearchParams(location.search);
  if (query.get("space")) state.pendingSpace = query.get("space");
  if (query.get("view") === "settings" && SECTIONS.some(([k]) => k === query.get("section"))) state.settingsSection = query.get("section");
}
Object.assign(portal, { viewChanged, attention, renderSettings, openNew });
