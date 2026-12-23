/* Administración: seis secciones fijas con su propio menú, un período único y la actividad en un panel lateral.
   Estilos en ui-base.css (base del portal) y admin-v2.css, que se carga al abrir esta vista. Piezas comunes en core.js. */
import { $, api, portal, state, toast, NS, h, icon, num, plural, when, avatar, debounce } from "./core.js?v=869e9463bb0d";

const SECTIONS = [
  ["resumen", "Resumen", "home", "Lo importante de un vistazo"],
  ["lectura", "Lectura", "book", "Quién lee qué"],
  ["documentos", "Documentos", "file", "Qué hay y quién puede entrar"],
  ["personas", "Personas", "users", "Cuentas y accesos"],
  ["agentes", "Agentes", "bot", "Conexiones y aportes"],
  ["sistema", "Sistema", "pulse", "Copias, procesos y velocidad"],
];
const SHORT = { resumen: "Inicio", documentos: "Docs", personas: "Gente" };
const PERIODS = [["7", "7 d"], ["30", "30 d"], ["all", "Todo"]];
const PERIOD_LABEL = { 7: "últimos 7 días", 30: "últimos 30 días", all: "desde el inicio" };
const ACCESS = {
  private: ["Privados", "lock", "adm-s1"],
  invited: ["Personas y dominios", "team", "adm-s2"],
  unlisted: ["Con enlace", "link", "adm-s3"],
  public: ["Públicos", "globe", "adm-s4"],
};
const OPERATIONS = {
  backup: ["Respaldo automático", "shield", "El respaldo automático"],
  restore: ["Restauración ensayada", "restore", "La restauración ensayada"],
  external: ["Copia fuera del NAS", "cloud", "La copia fuera del NAS"],
  worker: ["Procesos programados", "timer", "Los procesos programados"],
};
const ROUTES = {
  "/api/artifacts/{aid}/render": "Abrir un documento",
  "/a/{aid}": "Página del lector",
  "/api/library": "Biblioteca",
  "/api/inbox": "Bandeja de comentarios",
  "/api/artifacts/{aid}/review": "Comentarios",
  "/api/artifacts": "Publicar versión",
  "/api/admin/readership": "Lecturas (admin)",
  "/api/admin/summary": "Administración",
  "/api/session": "Sesión",
  "/": "Portal",
  other: "Otras rutas",
};
const ACTIVITY = [["", "Todo"], ["versions", "Versiones"], ["access", "Accesos"], ["names", "Nombres"], ["organization", "Organización"]];

const S = {
  section: "resumen", days: "30", detail: false, actOpen: false, act: "",
  readTab: "docs", docSel: null, readerSel: null, personSel: null,
  docs: { q: "", access: "", state: "", sort: "updated", offset: 0 },
  people: { q: "", kind: "", offset: 0 },
};
let root = null, els = {}, ticket = 0, assets = null;

/* ---------- Utilidades ---------- */
function ago(seconds) {
  const s = Math.max(0, Date.now() / 1000 - seconds);
  if (s < 3600) return "hace " + plural(Math.max(1, Math.round(s / 60)), "minuto", "minutos");
  if (s < 86400) return "hace " + plural(Math.round(s / 3600), "hora", "horas");
  return "hace " + plural(Math.floor(s / 86400), "día", "días");
}
const created = (seconds) => { const day = when(seconds, false); return "creada " + (["Hoy", "Ayer"].includes(day) ? day.toLowerCase() : "el " + day); };
const megabytes = (bytes) => (bytes >= 1024 ** 3 ? (bytes / 1024 ** 3).toLocaleString("es-CO", { maximumFractionDigits: 1 }) + " GB" : num(Math.round(bytes / 1024 / 1024)) + " MB");
const person = (name, detail, id) => h("span", { class: "who" }, avatar(name, id), h("span", null, h("b", null, name), h("small", null, detail)));
const tag = (text, tone, ic) => h("span", { class: "ui-tag" + (tone ? " " + tone : "") }, ic && icon(ic), text);
const fine = (...kids) => h("p", { class: "ui-fine" }, ...kids);
const link = (text, href, cls) => h("a", { href, class: cls }, text);
function card(title, ic, ...kids) {
  return h("section", { class: "ui-card" }, h("h2", null, ic && icon(ic), title), ...kids);
}
function kpi(label, ic, value, sub, extra) {
  return h("div", { class: "ui-card adm-kpi" }, h("span", { class: "lab" }, icon(ic), label), h("span", { class: "val" }, value), h("span", { class: "sub" }, sub), extra);
}
function spark(values, label) {
  if (values.length < 2) return null;
  const w = 200, ht = 34, max = Math.max(1, ...values), step = w / (values.length - 1);
  const points = values.map((v, i) => [i * step, ht - 3 - (v / max) * (ht - 6)]);
  const d = points.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1)).join(" ");
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("class", "adm-spark");
  svg.setAttribute("viewBox", `0 0 ${w} ${ht}`);
  svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", label + ": " + values.map(num).join(", "));
  for (const [cls, path] of [["area", d + ` L${w} ${ht} L0 ${ht}Z`], ["line", d]]) {
    const p = document.createElementNS(NS, "path");
    p.setAttribute("class", cls);
    p.setAttribute("d", path);
    svg.append(p);
  }
  return svg;
}
function table(head, rows, label) {
  const t = h("table", { class: "ui-t" },
    h("thead", null, h("tr", null, head.map(([text, cls]) => h("th", { class: cls }, text)))),
    h("tbody", null, rows));
  return h("div", { class: "ui-tbx", tabindex: "0", "aria-label": label }, t);
}
const cell = (content, cls) => h("td", { class: cls }, content);
const mobile = () => matchMedia("(max-width:720px)").matches;
function bar(share) {
  const i = h("i");
  i.style.width = Math.max(2, Math.round(share * 100)) + "%";
  return h("span", { class: "bar", "aria-hidden": "true" }, i);
}

/* ---------- Marco ---------- */
function loadAssets() {
  assets ||= Promise.all([...$("#admin-assets").content.children].map((node) => new Promise((resolve, reject) => {
    const asset = node.cloneNode(true);
    asset.onload = resolve;
    asset.onerror = () => { assets = null; reject(Error("No se pudo cargar Administración. Recarga la página.")); };
    document.head.append(asset);
  })));
  return assets;
}
function mount() {
  if (root) return;
  const nav = h("nav", { class: "ui-nav", "aria-label": "Administración" });
  els.items = {};
  const brand = h("a", { class: "ui-brand", href: "/", title: "Volver a Margen" }, h("span", { class: "ui-mark", "aria-hidden": "true" }, "M"), h("span", null, "Margen", h("small", null, "Administración")));
  nav.append(brand);
  for (const [key, label, ic] of SECTIONS) {
    const badge = h("span", { class: "ui-badge", hidden: true });
    const item = h("a", { class: "ui-ni", href: "/?view=admin" + (key === "resumen" ? "" : "&section=" + key), "data-section": key },
      icon(ic, ""), h("span", { class: "lbl" }, label), h("span", { class: "lbs", "aria-hidden": "true" }, SHORT[key] || label), badge);
    item.addEventListener("click", (event) => {
      if (event.metaKey || event.ctrlKey || event.shiftKey) return;
      event.preventDefault();
      go(key);
    });
    els.items[key] = { item, badge };
    nav.append(item);
  }
  const theme = h("button", { class: "ui-ni aux", type: "button" });
  const paintTheme = () => {
    const dark = document.documentElement.hasAttribute("data-dark");
    theme.replaceChildren(icon(dark ? "sun" : "moon", ""), h("span", { class: "lbl" }, dark ? "Apariencia clara" : "Apariencia oscura"));
  };
  theme.addEventListener("click", () => {
    const dark = !document.documentElement.hasAttribute("data-dark");
    document.documentElement.toggleAttribute("data-dark", dark);
    try { localStorage.setItem("bottifact-portal-dark", String(dark)); } catch {}
    paintTheme();
  });
  paintTheme();
  els.whoRole = h("small", null, "Administrador");
  nav.append(h("div", { class: "grow" }),
    h("a", { class: "ui-ni aux", href: "/" }, icon("back", ""), h("span", { class: "lbl" }, "Volver a Margen")),
    theme,
    h("div", { class: "ui-who" }, avatar(state.user?.name, state.user?.id), h("span", null, h("b", null, state.user?.name || "Administración"), els.whoRole)));

  els.title = h("h1", { id: "admin-title" }, "Resumen");
  els.crumb = h("span", { class: "crumb" });
  els.find = findBox();
  els.period = h("div", { class: "ui-seg adm-period", role: "group", "aria-label": "Período" },
    PERIODS.map(([value, label]) => h("button", { type: "button", "data-days": value, "aria-pressed": String(value === S.days), onclick: () => setPeriod(value) }, label)));
  els.actBtn = h("button", { class: "ui-iconbtn", type: "button", "aria-pressed": "false", "aria-controls": "admin-activity", "aria-label": "Actividad reciente", title: "Actividad reciente", onclick: () => toggleActivity(!S.actOpen) }, icon("clock", ""));
  els.load = h("div", { class: "ui-load", "aria-hidden": "true" });
  const home = h("a", { class: "ui-iconbtn adm-home", href: "/", "aria-label": "Volver a Margen", title: "Volver a Margen" }, h("span", { class: "ui-mark", "aria-hidden": "true" }, "M"));
  els.view = h("div", { class: "adm-view", id: "admin-view", "aria-live": "polite", "aria-busy": "false" });
  els.main = h("div", { class: "ui-main", role: "main", "aria-labelledby": "admin-title" },
    h("div", { class: "ui-bar" }, home, els.title, els.crumb, h("span", { class: "sp" }), els.find, els.period, els.actBtn, els.load), els.view);
  els.actIn = h("div", { class: "in" });
  els.side = h("aside", { class: "ui-side adm-activity", id: "admin-activity", "aria-label": "Actividad reciente" }, els.actIn);
  els.app = h("div", { class: "ui-app" }, nav, els.main, els.side);
  root = h("div", { id: "admin-app", class: "ui adm" }, els.app);
  document.body.append(root);
  // En captura: ⌘K busca aquí y no abre el buscador de la biblioteca, que queda debajo.
  addEventListener("keydown", (event) => {
    if (state.view !== "admin") return;
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      event.stopPropagation();
      els.find.open();
    } else if (event.key === "Escape" && S.actOpen && !els.find.contains(document.activeElement)) toggleActivity(false);
  }, true);
}
function findBox() {
  const input = h("input", { type: "search", placeholder: "Buscar documento o persona", "aria-label": "Buscar documento o persona", autocomplete: "off" });
  const results = h("div", { class: "adm-results", hidden: true, role: "region", "aria-label": "Resultados" });
  const box = h("div", { class: "ui-search adm-find", role: "search" }, icon("search"), input, h("kbd", null, "⌘K"), results);
  let mine = 0;
  const close = () => { results.hidden = true; box.classList.remove("open"); };
  const search = debounce(async () => {
    const q = input.value.trim(), turn = ++mine;
    if (q.length < 2) { results.hidden = true; return; }
    try {
      const [docs, people] = await Promise.all([
        api("/api/admin/documents?q=" + encodeURIComponent(q)), api("/api/admin/people?q=" + encodeURIComponent(q))]);
      if (turn !== mine) return;
      const pick = (fn) => (event) => { event.preventDefault(); input.value = ""; close(); fn(); };
      results.replaceChildren(...[
        h("h3", null, "Documentos"),
        docs.items.length ? docs.items.slice(0, 5).map((d) => h("button", { type: "button", onclick: pick(() => openDocument(d.id)) },
          icon("file"), h("span", null, d.title, h("small", null, d.owner)))) : h("p", null, "Ningún documento coincide."),
        h("h3", null, "Personas"),
        people.items.length ? people.items.slice(0, 5).map((p) => h("button", { type: "button", onclick: pick(() => openPerson(p.id)) },
          avatar(p.name, p.id), h("span", null, p.name, h("small", null, p.email || "Invitado")))) : h("p", null, "Ninguna persona coincide."),
      ].flat());
      results.hidden = false;
    } catch (error) {
      results.replaceChildren(h("p", null, error.message));
      results.hidden = false;
    }
  }, 200);
  input.addEventListener("input", search);
  input.addEventListener("keydown", (event) => { if (event.key === "Escape") { input.value = ""; close(); input.blur(); } });
  box.addEventListener("focusout", () => setTimeout(() => { if (!box.contains(document.activeElement)) close(); }, 0));
  box.open = () => { box.classList.add("open"); input.focus(); };
  box.addEventListener("click", (event) => { if (!results.contains(event.target)) box.open(); });
  return box;
}
function setBadges(summary) {
  const pending = summary.submissions?.pending || 0;
  const failing = Object.keys(OPERATIONS).filter((key) => !summary.operations[key]?.fresh).length;
  for (const [key, count, bad] of [["agentes", pending, false], ["sistema", failing, true]]) {
    const { badge } = els.items[key];
    badge.hidden = !count;
    badge.textContent = count || "";
    badge.className = "ui-badge" + (bad ? " bad" : "");
    badge.setAttribute("aria-label", plural(count, "pendiente", "pendientes"));
  }
 els.whoRole.textContent = "Administrador · " + plural(summary.people.admins, "cuenta", "cuentas") + " con este permiso";
}
function writeURL() {
  const params = new URLSearchParams({ view: "admin" });
  if (S.section !== "resumen") params.set("section", S.section);
  if (S.days !== "30") params.set("days", S.days);
  history.replaceState(null, "", "/?" + params);
}
async function show(render, { keep = false } = {}) {
  const mine = ++ticket;
  els.load.classList.add("on");
  els.view.classList.add("busy");
  els.view.setAttribute("aria-busy", "true");
  if (!keep && !els.view.childElementCount) els.view.append(h("p", { class: "adm-empty" }, "Cargando…"));
  try {
    const nodes = await render();
    if (mine !== ticket) return;
    els.view.replaceChildren(...nodes.flat(Infinity).filter(Boolean));
  } catch (error) {
    if (mine !== ticket || state.view !== "admin") return;
    els.view.replaceChildren(h("div", { class: "adm-error", role: "status" }, h("p", null, error.message),
      h("button", { class: "ui-btn", type: "button", onclick: () => show(render) }, "Volver a intentar")));
  } finally {
    if (mine === ticket) {
      els.load.classList.remove("on");
      els.view.classList.remove("busy");
      els.view.setAttribute("aria-busy", "false");
    }
  }
}
function go(section, options = {}) {
  S.section = SECTIONS.some((s) => s[0] === section) ? section : "resumen";
  if (!options.keepDetail) S.detail = false;
  const [, label, , crumb] = SECTIONS.find((s) => s[0] === S.section);
  for (const [key, { item }] of Object.entries(els.items)) {
    if (key === S.section) item.setAttribute("aria-current", "page");
    else item.removeAttribute("aria-current");
  }
  els.title.textContent = label;
  els.crumb.textContent = crumb;
  els.period.hidden = !["resumen", "lectura"].includes(S.section);
  document.title = label + " · Administración · Margen";
  writeURL();
  els.view.replaceChildren();
  els.main.scrollTop = 0;
  return show(VIEWS[S.section]);
}
function setPeriod(days) {
  if (days === S.days) return;
  S.days = days;
  for (const b of els.period.children) b.setAttribute("aria-pressed", String(b.dataset.days === days));
  writeURL();
  show(VIEWS[S.section], { keep: true });
}
function openDocument(id) {
  Object.assign(S, { readTab: "docs", docSel: id, detail: true });
  return go("lectura", { keepDetail: true });
}
function openPerson(id) {
  Object.assign(S, { personSel: id, detail: true });
  Object.assign(S.people, { q: "", kind: "" });
  return go("personas", { keepDetail: true });
}

/* ---------- Resumen ---------- */
function attentionItem(item, operations) {
  let ic, title, detail;
  if (item.kind === "operation") {
    const [, opIcon, subject] = OPERATIONS[item.operation];
    const others = Object.keys(OPERATIONS).filter((k) => k !== item.operation).every((k) => operations[k]?.fresh);
    ic = opIcon;
    title = item.state === "missing" ? subject + " aún no tiene registro"
      : item.state === "failed" ? subject + " falló " + ago(item.at)
      : item.operation === "worker" ? subject + " no responden " + ago(item.at).replace("hace ", "desde hace ")
      : subject + " no se comprueba " + ago(item.at);
    detail = (others ? "Lo demás está al día. " : "") + "Revísalo en Sistema.";
  } else if (item.kind === "submissions") {
    ic = "pr";
    title = item.count === 1 ? "1 aporte de la comunidad espera tu revisión" : num(item.count) + " aportes de la comunidad esperan tu revisión";
    const names = item.authors.length > 1 ? item.authors.slice(0, -1).join(", ") + " y " + item.authors.at(-1) : item.authors[0];
    detail = names + (item.authors.length > 1 ? " enviaron" : " envió") + " componentes o temas.";
  } else {
    ic = "edit";
    title = plural(item.count, "borrador sin publicar", "borradores sin publicar");
    detail = "Versiones guardadas que nadie más ve todavía.";
  }
  return h("button", { class: "adm-ai " + item.tone, type: "button", onclick: () => {
    if (item.kind === "drafts") Object.assign(S.docs, { state: "draft", offset: 0 });
    go(item.section);
  } }, h("span", { class: "ic" }, icon(ic, "")), h("span", null, h("b", null, title), h("small", null, detail)), h("span", { class: "go" }, icon("chev")));
}
function rankDocs(docs, current, open) {
  const max = docs[0]?.visitors || 1;
  return h("ol", { class: "adm-rank" }, docs.map((d, i) => h("li", null,
    h("button", { class: "adm-rk", type: "button", "aria-current": current ? String(current === d.id) : null, onclick: () => open(d.id) },
      h("span", { class: "pos" }, i + 1), h("span", { class: "nm" }, h("b", null, d.title), h("small", null, d.owner + (current !== undefined ? " · " + when(d.last_seen) : ""))),
      h("span", { class: "v" }, num(d.visitors), h("small", null, "únicos")), bar(d.visitors / max)))));
}
function healthLine(key, op) {
  const [title, ic] = OPERATIONS[key];
  const tone = !op ? "idle" : op.fresh ? "ok" : "att";
  return h("div", { class: "adm-hl " + tone }, h("span", { class: "ic" }, icon(ic)),
    h("span", null, h("b", null, title), h("small", null, op?.at ? when(op.at) : "Sin registro")),
    op?.fresh ? tag("Al día", "good", "ok") : tag(op ? "Revisar" : "Sin registro", op ? "bad" : "", "alert"));
}
async function resumen() {
  const d = await api("/api/admin/summary?days=" + S.days);
  setBadges(d);
  const series = d.series.map((r) => r.visitors);
  const speed = d.speed && h("div", { class: "adm-hl " + (d.speed.p95_ms < 800 ? "ok" : "att") }, h("span", { class: "ic" }, icon("gauge")),
    h("span", null, h("b", null, "Abrir un documento"), h("small", null, "95 de cada 100 cargan en menos de " + num(Math.round(d.speed.p95_ms)) + " ms")),
    d.speed.p95_ms < 800 ? tag("Rápido", "good", "ok") : tag("Lento", "warn", "alert"));
  return [
    h("div", { class: "adm-attn", role: "list", "aria-label": "Necesita atención" },
      d.attention.length ? d.attention.map((item) => h("div", { role: "listitem" }, attentionItem(item, d.operations)))
        : h("div", { class: "adm-calm", role: "listitem" }, icon("ok", ""), "Nada necesita tu atención: copias, procesos y aportes están al día.")),
    h("div", { class: "adm-kpis" },
      kpi("Lectores únicos", "eye", num(d.readers.visitors), PERIOD_LABEL[S.days], spark(series, "Lectores únicos por día")),
      kpi("Vistas", "book", num(d.readers.views), "cada apertura cuenta"),
      kpi("Documentos", "file", num(d.counts.artifacts), plural(d.counts.drafts, "borrador", "borradores") + " · " + plural(d.counts.archived, "archivado", "archivados")),
      kpi("Personas", "users", num(d.people.verified + d.people.guests), plural(d.people.verified, "verificada", "verificadas") + " · " + plural(d.people.guests, "invitada", "invitadas"))),
    h("div", { class: "adm-two" },
      h("section", { class: "ui-card" }, h("h2", null, icon("book"), "Lo más leído", h("button", { class: "more", type: "button", onclick: () => go("lectura") }, "Ver lectura", icon("chev"))),
        d.top.length ? rankDocs(d.top, undefined, openDocument) : h("p", { class: "adm-empty" }, "Sin lecturas en este período.")),
      h("section", { class: "ui-card" }, h("h2", null, icon("pulse"), "Salud del sistema", h("button", { class: "more", type: "button", onclick: () => go("sistema") }, "Detalle", icon("chev"))),
        h("div", { class: "adm-health" }, Object.keys(OPERATIONS).map((key) => healthLine(key, d.operations[key])), speed))),
  ];
}

/* ---------- Lectura ---------- */
async function documentDetail(id) {
  const d = await api("/api/admin/readership/artifacts/" + encodeURIComponent(id) + "?days=" + S.days);
  const rows = d.readers.map((r) => h("tr", null, cell(person(r.name, r.email || "Invitado", r.id)), cell(num(r.views), "n"), cell(num(r.days), "n"), cell(when(r.last_seen), "n hide-m")));
  if (d.anonymous.visitors) rows.push(h("tr", null,
    cell(h("span", { class: "who" }, h("span", { class: "ui-av anon", "aria-hidden": "true" }, icon("eyeoff")), h("span", null, h("b", null, "Sin cuenta"), h("small", null, plural(d.anonymous.visitors, "navegador", "navegadores"))))),
    cell(num(d.anonymous.views), "n"), cell("—", "n"), cell("—", "n hide-m")));
  return [
    h("div", { class: "adm-dhead" }, h("div", null, h("h2", null, d.artifact.title),
      h("p", null, "De " + d.artifact.owner + " · " + (ACCESS[d.artifact.visibility]?.[0] || d.artifact.visibility).toLowerCase() + (d.last_seen ? " · última lectura " + when(d.last_seen).toLowerCase() : ""))),
      h("div", { class: "acts" }, h("a", { class: "ui-iconbtn", href: "/a/" + d.artifact.id, "aria-label": "Abrir documento", title: "Abrir documento" }, icon("ext", "")))),
    h("div", { class: "adm-mini" }, h("div", null, h("b", null, num(d.visitors)), h("span", null, "lectores únicos")),
      h("div", null, h("b", null, num(d.visits)), h("span", null, "visitas")), h("div", null, h("b", null, num(d.views)), h("span", null, "vistas"))),
    rows.length ? table([["Lector"], ["Vistas", "n"], ["Días", "n"], ["Última vez", "n hide-m"]], rows, "Lectores de " + d.artifact.title)
      : h("p", { class: "adm-empty" }, "Sin lecturas en este período."),
    d.reader_count > d.readers.length && fine("Mostrando " + d.readers.length + " de " + d.reader_count + " lectores."),
  ];
}
async function readerDetail(id) {
  const d = await api("/api/admin/readership/users/" + encodeURIComponent(id) + "?days=" + S.days);
  const views = d.documents.reduce((sum, x) => sum + x.views, 0), last = Math.max(0, ...d.documents.map((x) => x.last_seen));
  return [
    h("div", { class: "adm-dhead" }, avatar(d.user.name, d.user.id, true), h("div", null, h("h2", null, d.user.name),
      h("p", null, (d.user.email || "Invitado sin correo verificado") + " · " + plural(d.documents.length, "documento leído", "documentos leídos")))),
    h("div", { class: "adm-mini" }, h("div", null, h("b", null, num(d.documents.length)), h("span", null, "documentos")),
      h("div", null, h("b", null, num(views)), h("span", null, "vistas")), h("div", null, h("b", null, last ? when(last, false) : "—"), h("span", null, "última vez"))),
    d.documents.length ? table([["Documento"], ["Vistas", "n"], ["Días", "n"], ["Primera vez", "n hide-m"], ["Última vez", "n hide-m"]],
      d.documents.map((x) => h("tr", null, cell(link(x.title, "/a/" + x.id)), cell(num(x.views), "n"), cell(num(x.days), "n"), cell(when(x.first_seen), "n hide-m"), cell(when(x.last_seen), "n hide-m"))),
      "Documentos que leyó " + d.user.name) : h("p", { class: "adm-empty" }, "Sin lecturas en este período."),
    d.documents.length >= d.limit && fine("Mostrando los " + d.limit + " más recientes."),
  ];
}
function masterDetail(list, detailNodes, backLabel, onBack) {
  return h("div", { class: "adm-md", "data-detail": S.detail ? "on" : "off" }, list,
    h("section", { class: "ui-card detail-col", "aria-label": "Detalle" },
      h("button", { class: "adm-back", type: "button", onclick: onBack }, icon("back"), backLabel), detailNodes));
}
async function swapDetail(md, loader, backLabel) {
  const col = md.querySelector(".detail-col"), back = col.querySelector(".adm-back");
  col.classList.add("busy");
  els.load.classList.add("on");
  try {
    const nodes = await loader();
    col.replaceChildren(back, ...nodes.flat(Infinity).filter(Boolean));
  } catch (error) {
    col.replaceChildren(back, h("div", { class: "adm-error", role: "status" }, h("p", null, error.message)));
  } finally {
    col.classList.remove("busy");
    els.load.classList.remove("on");
  }
  if (S.detail) {
    md.dataset.detail = "on";
    if (mobile()) { els.main.scrollTop = 0; back.focus(); }
  }
  back.lastChild.textContent = backLabel;
}
async function lectura() {
  const d = await api("/api/admin/readership?days=" + S.days);
  const docs = S.readTab === "docs", t = d.totals;
  if (docs && !d.documents.some((x) => x.id === S.docSel) && !S.detail) S.docSel = d.documents[0]?.id || null;
  if (!docs && !d.users.some((x) => x.id === S.readerSel)) S.readerSel = d.users[0]?.id || null;
  const selected = docs ? S.docSel : S.readerSel;
  const detailNodes = selected ? await (docs ? documentDetail(selected) : readerDetail(selected)).catch((error) => [h("p", { class: "adm-empty" }, error.message)])
    : [h("p", { class: "adm-empty" }, "Elige un " + (docs ? "documento" : "lector") + " para ver el detalle.")];
  let md;
  const open = (id) => {
    if (docs) S.docSel = id; else S.readerSel = id;
    S.detail = true;
    for (const b of md.querySelectorAll(".adm-rk")) b.setAttribute("aria-current", String(b.dataset.id === id));
    swapDetail(md, () => (docs ? documentDetail(id) : readerDetail(id)), docs ? "Documentos" : "Lectores");
  };
  const maxUsers = d.users[0]?.documents || 1;
  const rows = docs ? rankDocs(d.documents, S.docSel, open)
    : h("ol", { class: "adm-rank" }, d.users.map((u, i) => h("li", null, h("button", { class: "adm-rk", type: "button", "aria-current": String(u.id === S.readerSel), onclick: () => open(u.id) },
      h("span", { class: "pos" }, i + 1), h("span", { class: "nm" }, h("b", null, u.name), h("small", null, (u.email || "Invitado") + " · " + when(u.last_seen))),
      h("span", { class: "v" }, num(u.documents), h("small", null, u.documents === 1 ? "documento" : "documentos")), bar(u.documents / maxUsers)))));
  for (const [i, b] of [...rows.querySelectorAll(".adm-rk")].entries()) b.dataset.id = (docs ? d.documents : d.users)[i].id;
  const tabs = h("div", { class: "ui-seg", role: "group", "aria-label": "Ranking" },
    [["docs", "Documentos", "file"], ["readers", "Lectores", "users"]].map(([key, label, ic]) => h("button", { type: "button", "aria-pressed": String(S.readTab === key), onclick: () => {
      if (S.readTab === key) return;
      S.readTab = key;
      S.detail = false;
      show(lectura, { keep: true });
    } }, icon(ic), label)));
  const list = h("section", { class: "ui-card list list-col", "aria-label": docs ? "Documentos más leídos" : "Lectores más activos" },
    h("div", { class: "lh" }, tabs, h("span", { class: "ui-muted" }, "Top " + d.limit)),
    (docs ? d.documents : d.users).length ? rows : h("p", { class: "adm-empty" }, "Sin lecturas en este período."));
  md = masterDetail(list, detailNodes, docs ? "Documentos" : "Lectores", () => { S.detail = false; md.dataset.detail = "off"; });
  return [
    h("div", { class: "adm-kpis" },
      kpi("Lectores únicos", "eye", num(t.visitors), PERIOD_LABEL[S.days], spark(d.series.map((r) => r.visitors), "Lectores únicos por día")),
      kpi("Vistas", "book", num(t.views), "cada apertura cuenta", spark(d.series.map((r) => r.views), "Vistas por día")),
      kpi("Documentos leídos", "file", num(t.documents), "con al menos una lectura"),
      kpi("Sin cuenta", "eyeoff", num(t.anonymous_visitors), num(t.anonymous_views) + " vistas · cuentan en los únicos")),
    md,
    fine("Una visita es un lector en un día; las vistas cuentan cada apertura. No incluye al creador ni a los agentes. Quien activa «Ocultar mis lecturas» cuenta como sin cuenta (" +
      plural(d.hidden_accounts, "cuenta lo tiene", "cuentas lo tienen") + " activo). Días en UTC" + (d.since ? ", del " + d.since + " al " + d.until : ", hasta " + d.until) + "."),
  ];
}

/* ---------- Documentos ---------- */
function filterPanel(groups, onPick) {
  return h("div", { class: "ui-chips", role: "group", "aria-label": "Filtros" }, groups.map(([key, options, current]) => options.map(([value, label]) =>
    h("button", { class: "ui-chip", type: "button", "aria-pressed": String(current === value), onclick: () => onPick(key, value) }, label))));
}
function pager(data, onPage) {
  if (data.total <= data.limit) return fine(plural(data.total, "resultado", "resultados"));
  const end = Math.min(data.offset + data.items.length, data.total);
  return h("div", { class: "adm-pager" }, h("span", null, num(data.offset + 1) + "–" + num(end) + " de " + num(data.total)),
    h("button", { class: "ui-btn", type: "button", disabled: data.offset === 0, onclick: () => onPage(Math.max(0, data.offset - data.limit)) }, icon("back"), "Anteriores"),
    h("button", { class: "ui-btn", type: "button", disabled: end >= data.total, onclick: () => onPage(data.offset + data.limit) }, "Siguientes", icon("chev")));
}
function searchInput(value, placeholder, onSearch) {
  const input = h("input", { type: "search", value, placeholder, "aria-label": placeholder, autocomplete: "off" });
  input.value = value;
  input.addEventListener("input", debounce(() => onSearch(input.value.trim()), 250));
  return h("label", { class: "ui-search" }, icon("search"), input);
}
async function documentos() {
  const f = S.docs;
  const fetchPage = () => api("/api/admin/documents?" + new URLSearchParams(Object.entries(f).filter(([, v]) => v !== "" && v !== 0)));
  f.offset = 0;
  const first = await fetchPage();
  const { counts, visibility } = first;
  const total = Object.values(visibility).reduce((a, b) => a + b, 0) || 1;
  const stack = h("div", { class: "adm-stack", role: "img", "aria-label": Object.entries(ACCESS).map(([k, [label]]) => label + " " + visibility[k]).join(", ") },
    Object.entries(ACCESS).map(([k, [label, , cls]]) => {
      const i = h("i", { class: cls, title: label + ": " + num(visibility[k]) });
      i.style.flex = String(visibility[k]);
      return i;
    }));
  const tableBox = h("div");
  const filters = h("div", { class: "adm-filters", hidden: true });
  const paint = (data) => {
    const rows = data.items.map((d) => h("tr", null,
      cell(h("span", { class: "adm-doc" }, link(d.title, "/a/" + d.id), (d.archived || d.drafts > 0) && h("small", null, [d.archived && "Archivado", d.drafts > 0 && plural(d.drafts, "borrador", "borradores")].filter(Boolean).join(" · ")))),
      cell(h("span", { class: "who" }, avatar(d.owner, d.owner_id), h("span", null, d.owner)), "hide-m"),
      cell(tag(ACCESS[d.visibility]?.[0] || d.visibility, "", ACCESS[d.visibility]?.[1])),
      cell(num(d.versions), "n hide-m"), cell(when(d.updated, false), "n")));
    tableBox.replaceChildren(
      rows.length ? table([["Documento"], ["Dueño", "hide-m"], ["Acceso"], ["Versiones", "n hide-m"], ["Actualizado", "n"]], rows, "Documentos")
        : h("p", { class: "adm-empty" }, "Ningún documento coincide con la búsqueda o el filtro."),
      pager(data, (offset) => { f.offset = offset; refresh(); }));
  };
  const refresh = async () => {
    els.load.classList.add("on");
    try { paint(await fetchPage()); } catch (error) { toast(error.message); } finally { els.load.classList.remove("on"); }
  };
  const drawFilters = () => filters.replaceChildren(filterPanel([
    ["access", [["", "Todos los accesos"], ...Object.entries(ACCESS).map(([k, [label]]) => [k, label])], f.access],
  ], pick), filterPanel([
    ["state", [["", "Todos"], ["draft", "Con borradores"], ["archived", "Archivados"]], f.state],
    ["sort", [["updated", "Recientes"], ["oldest", "Más antiguos"], ["title", "Por título"]], f.sort],
  ], pick));
  function pick(key, value) {
    f[key] = value;
    f.offset = 0;
    drawFilters();
    refresh();
  }
  const filterBtn = h("button", { class: "ui-iconbtn", type: "button", "aria-expanded": "false", "aria-label": "Filtrar y ordenar", title: "Filtrar por acceso o estado, y ordenar", onclick: () => {
    filters.hidden = !filters.hidden;
    filterBtn.setAttribute("aria-expanded", String(!filters.hidden));
  } }, icon("filter", ""));
  if (f.access || f.state || f.sort !== "updated") { filters.hidden = false; filterBtn.setAttribute("aria-expanded", "true"); }
  drawFilters();
  paint(first);
  return [
    h("div", { class: "adm-kpis" },
      kpi("Documentos", "file", num(counts.artifacts), "en toda la biblioteca"),
      kpi("Versiones", "layers", num(counts.versions), "historial conservado"),
      kpi("Borradores", "edit", num(counts.drafts), "pendientes de publicar"),
      kpi("Archivados", "folder", num(counts.archived), "conservan su enlace")),
    card("Quién puede entrar", "lock", stack,
      h("div", { class: "adm-legend" }, Object.entries(ACCESS).map(([k, [label, ic, cls]]) => h("div", null, h("span", { class: "sw " + cls }),
        h("span", null, h("b", null, num(visibility[k])), h("span", null, icon(ic), label + " · " + Math.round((visibility[k] / total) * 100) + " %"))))),
      fine("De más cerrado a más abierto. Incluye archivados: archivar conserva el acceso.")),
    h("section", { "aria-label": "Todos los documentos" },
      h("div", { class: "adm-tools" }, searchInput(f.q, "Buscar entre " + plural(counts.artifacts, "documento", "documentos"), (q) => { f.q = q; f.offset = 0; refresh(); }), filterBtn),
      filters, tableBox,
      fine("Es la vista «Todos los artefactos», traída aquí. Cada documento conserva su dueño y sus permisos. ", link("Abrir en la biblioteca", "/?view=all"))),
  ];
}

/* ---------- Personas ---------- */
async function personDetail(id) {
  const d = await api("/api/admin/people/" + encodeURIComponent(id));
  const u = d.user;
  return [
    h("div", { class: "adm-dhead" }, avatar(u.name, u.id, true), h("div", null, h("h2", null, u.name),
      h("p", null, u.verified ? (u.email + " · cuenta verificada") : "Invitado sin correo verificado")),
      u.admin && h("div", { class: "acts" }, tag("Administración", "good", "key"))),
    h("div", { class: "adm-mini" },
      h("div", null, h("b", null, d.reads ? num(d.reads.documents) : "—"), h("span", null, "documentos leídos")),
      h("div", null, h("b", null, num(d.token_count)), h("span", null, d.token_count === 1 ? "agente conectado" : "agentes conectados")),
      h("div", null, h("b", null, d.reads?.last_seen ? when(d.reads.last_seen, false) : "—"), h("span", null, "última vez"))),
    h("h3", { class: "adm-sub" }, "Lo último que leyó"),
    !d.reads ? h("p", { class: "adm-empty" }, "Oculta sus lecturas: en Lectura cuenta como visitante sin cuenta.")
      : d.reads.recent.length ? h("div", { class: "adm-feed" }, d.reads.recent.map((x) => h("div", { class: "adm-fe" }, h("span", { class: "fi" }, icon("file")),
        h("p", null, link(x.title, "/a/" + x.id), h("small", null, when(x.last_seen) + " · " + plural(x.views, "vista", "vistas"))))))
        : h("p", { class: "adm-empty" }, "Todavía no ha leído documentos de otras personas."),
    d.tokens.length > 0 && [h("h3", { class: "adm-sub" }, "Conexiones de agentes"), h("div", { class: "adm-feed" }, d.tokens.map((t) => h("div", { class: "adm-fe" }, h("span", { class: "fi" }, icon("bot")),
      h("p", null, h("b", null, t.label), h("small", null, created(t.created))))))],
    fine(plural(d.owned, "documento propio", "documentos propios") + " en la biblioteca."),
  ];
}
async function personas() {
  const f = S.people;
  const fetchPage = () => api("/api/admin/people?" + new URLSearchParams(Object.entries(f).filter(([, v]) => v !== "" && v !== 0)));
  f.offset = 0;
  const first = await fetchPage();
  const c = first.counts;
  if (!first.items.some((p) => p.id === S.personSel) && !S.detail) S.personSel = first.items[0]?.id || null;
  const detailNodes = S.personSel ? await personDetail(S.personSel).catch((error) => [h("p", { class: "adm-empty" }, error.message)])
    : [h("p", { class: "adm-empty" }, "Ninguna persona coincide.")];
  const tableBox = h("div"), filters = h("div", { class: "adm-filters", hidden: !f.kind });
  let md;
  const open = (id) => {
    S.personSel = id;
    S.detail = true;
    for (const tr of tableBox.querySelectorAll("tr[data-id]")) tr.setAttribute("aria-selected", String(tr.dataset.id === id));
    swapDetail(md, () => personDetail(id), "Personas");
  };
  const paint = (data) => {
    const rows = data.items.map((p) => {
      const name = h("button", { class: "link", type: "button", onclick: (event) => { event.stopPropagation(); open(p.id); } }, p.name);
      const tr = h("tr", { class: "go", "data-id": p.id, "aria-selected": String(p.id === S.personSel), onclick: () => open(p.id) },
        cell(h("span", { class: "who" }, avatar(p.name, p.id), h("span", null, h("b", null, name), h("small", null, (p.email || "Invitado") + (p.admin ? " · administración" : ""))))),
        cell(p.hidden ? tag("Oculto", "", "eyeoff") : num(p.documents), "n"), cell(p.hidden ? "—" : when(p.last_seen, false), "n"));
      return tr;
    });
    tableBox.replaceChildren(rows.length ? table([["Persona"], ["Leídos", "n"], ["Última vez", "n"]], rows, "Personas")
      : h("p", { class: "adm-empty" }, "Ninguna persona coincide con la búsqueda o el filtro."),
      pager(data, (offset) => { f.offset = offset; refresh(); }));
  };
  const refresh = async () => {
    els.load.classList.add("on");
    try { paint(await fetchPage()); } catch (error) { toast(error.message); } finally { els.load.classList.remove("on"); }
  };
  const drawFilters = () => filters.replaceChildren(filterPanel([["kind", [["", "Todas"], ["verified", "Verificadas"], ["guest", "Invitados"], ["admin", "Administración"], ["agents", "Con agentes"], ["hidden", "Ocultan lecturas"]], f.kind]],
    (key, value) => { f.kind = value; f.offset = 0; drawFilters(); refresh(); }));
  drawFilters();
  paint(first);
  const filterBtn = h("button", { class: "ui-iconbtn", type: "button", "aria-expanded": String(!filters.hidden), "aria-label": "Filtrar personas", title: "Filtrar: verificadas, invitados, administración…", onclick: () => {
    filters.hidden = !filters.hidden;
    filterBtn.setAttribute("aria-expanded", String(!filters.hidden));
  } }, icon("filter", ""));
  const list = h("div", { class: "list-col" }, h("div", { class: "adm-tools" }, searchInput(f.q, "Buscar por nombre o correo", (q) => { f.q = q; f.offset = 0; refresh(); }), filterBtn), filters, tableBox);
  md = masterDetail(list, detailNodes, "Personas", () => { S.detail = false; md.dataset.detail = "off"; });
  return [
    h("div", { class: "adm-kpis" },
      kpi("Cuentas verificadas", "users", num(c.verified), "entran con Google o código"),
      kpi("Invitados", "team", num(c.guests), "comentan con nombre, sin correo"),
      kpi("Con permiso de administrar", "key", num(c.admins), "se define en el servidor"),
      kpi("Ocultan sus lecturas", "eyeoff", num(c.hidden), "cuentan como visitantes sin cuenta")),
    md,
  ];
}

/* ---------- Agentes ---------- */
function submissionRow(s, after) {
  const note = h("textarea", { "aria-label": "Qué debe cambiar en «" + s.title + "»", placeholder: "Qué debe cambiar para publicarlo", maxlength: "2000" });
  const noteBox = h("div", { class: "adm-note", hidden: true }, note, h("div", null,
    h("button", { class: "ui-btn", type: "button", onclick: () => { noteBox.hidden = true; } }, "Cancelar"),
    h("button", { class: "ui-btn pri", type: "button", onclick: (event) => decide("changes_requested", note.value.trim(), event.currentTarget) }, "Enviar")));
  async function decide(status, text, button) {
    if (status === "changes_requested" && !text) { note.focus(); toast("Escribe qué debe cambiar."); return; }
    button.disabled = true;
    try {
      await api("/api/developers/submissions/" + encodeURIComponent(s.id) + "/review", { method: "PUT", body: JSON.stringify({ status, note: text, revision: s.revision }) });
      toast(status === "approved" ? "«" + s.title + "» ya está en el catálogo." : "Pediste cambios a " + s.author + ".");
      after();
    } catch (error) {
      button.disabled = false;
      toast(error.message);
    }
  }
  return [
    h("div", { class: "adm-sub-row" }, h("span", { class: "ic" }, icon(s.kind === "theme" ? "type" : "cols", "")),
      h("span", null, h("b", null, link(s.title, "/?view=developers&item=" + encodeURIComponent(s.id))), h("small", null, "v" + s.version + " · " + s.author + " · " + ago(s.created))),
      h("span", { class: "acts" },
        h("button", { class: "ui-btn", type: "button", onclick: () => { noteBox.hidden = false; note.focus(); } }, "Pedir cambios"),
        h("button", { class: "ui-btn pri", type: "button", onclick: (event) => decide("approved", "", event.currentTarget) }, icon("check"), "Publicar"))),
    noteBox,
  ];
}
async function agentes() {
  const d = await api("/api/admin/agents");
  const after = () => { show(agentes, { keep: true }); api("/api/admin/summary?days=" + S.days).then(setBadges).catch(() => {}); };
  return [
    h("div", { class: "adm-kpis" },
      kpi("Conexiones de agentes", "key", num(d.counts.tokens), "tokens personales activos"),
      kpi("Personas con agentes", "users", num(d.counts.people), "al menos una conexión"),
      kpi("Aportes por revisar", "pr", num(d.counts.pending), "temas y componentes de la comunidad"),
      kpi("Aportes publicados", "check", num(d.counts.approved), "en el catálogo")),
    h("div", { class: "adm-two" },
      h("section", { class: "ui-card" }, h("h2", null, icon("pr"), "Aportes de la comunidad", d.counts.pending ? h("span", { class: "ui-tag warn" }, plural(d.counts.pending, "espera", "esperan")) : null),
        d.pending.length ? d.pending.map((s) => submissionRow(s, after)) : h("p", { class: "adm-empty" }, "No hay aportes esperando revisión."),
        fine("También están en Developers → «Revisar aportes». ", link("Abrir Developers", "/?view=developers"))),
      h("section", { class: "ui-card" }, h("h2", null, icon("bot"), "Conexiones activas"),
        d.connections.length ? h("div", { class: "adm-feed" }, d.connections.map((t) => h("div", { class: "adm-fe" }, h("span", { class: "fi" }, icon("bot")),
          h("p", null, h("b", null, t.label), h("small", null, t.user.name + " · " + created(t.created))))))
          : h("p", { class: "adm-empty" }, "Nadie ha conectado un agente todavía."),
        d.counts.tokens > d.connections.length && fine("Mostrando las " + d.connections.length + " más recientes."),
        fine("Cada persona ve y revoca las suyas en «Conectar un agente». ", link("Abrir mis conexiones", "/?view=connections")))),
  ];
}

/* ---------- Sistema ---------- */
async function sistema() {
  const [d, perf] = await Promise.all([api("/api/admin/system"), api("/api/operations/performance").catch((error) => ({ error }))]);
  const routes = perf.error ? [] : [...perf.routes].sort((a, b) => b.samples - a.samples).slice(0, 12);
  const slowest = Math.max(1, ...routes.map((r) => r.p95_ms));
  const opsCards = Object.entries(OPERATIONS).map(([key, [title, ic]]) => {
    const op = d.operations[key];
    return h("section", { class: "ui-card adm-op" }, h("div", { class: "hd" }, h("span", { class: "ic" }, icon(ic, "")),
      op?.fresh ? tag("Verificado", "good", "ok") : op ? tag("Requiere atención", "bad", "alert") : tag("Sin registro", "", "info")),
      h("b", null, title), h("p", null, op?.detail || (op ? (op.ok ? "Al día." : "El último intento falló.") : "Aún no se ha registrado una ejecución.")),
      h("time", op?.at ? { datetime: new Date(op.at * 1000).toISOString() } : null, op?.at ? when(op.at) + " · " + ago(op.at) : "—"));
  });
  const perfTable = perf.error
    ? h("div", { class: "adm-error", role: "status" }, h("p", null, "No pudimos consultar el rendimiento."), h("button", { class: "ui-btn", type: "button", onclick: () => show(sistema, { keep: true }) }, "Volver a intentar"))
    : routes.length ? table([["Qué se mide"], ["Muestras", "n hide-m"], ["Típico", "n"], ["95 de 100", "n"], ["Errores", "n"]], routes.map((r) => {
      const i = h("i", { class: r.p95_ms > 800 ? "slow" : null });
      i.style.width = Math.max(4, Math.round((r.p95_ms / slowest) * 60)) + "px";
      return h("tr", null, cell(h("span", { class: "adm-route" }, ROUTES[r.route] || r.route, ROUTES[r.route] && r.route !== "other" && h("small", null, r.route))),
        cell(num(r.samples), "n hide-m"), cell(num(Math.round(r.p50_ms)) + " ms", "n"), cell(h("span", { class: "adm-pbar" }, i, num(Math.round(r.p95_ms)) + " ms"), "n"), cell(r.server_errors ? num(r.server_errors) : "—", "n"));
    }), "Tiempos del servicio") : h("p", { class: "adm-empty" }, "Aún no hay solicitudes medidas.");
  const s = d.storage;
  return [
    h("div", { class: "adm-ops" }, opsCards),
    fine("Respaldo, restauración y copia externa se consideran al día durante 48 horas; los procesos programados, durante 5 minutos."),
    h("div", { class: "adm-two" },
      h("div", null, perfTable, fine("Rutas con más solicitudes en los últimos 30 días (hasta 50.000 solicitudes; se conserva al desplegar). No incluye red ni dibujo del navegador.")),
      card("Almacenamiento", "db",
        h("div", { class: "adm-mini two" }, h("div", null, h("b", null, megabytes(s.file_bytes)), h("span", null, "archivos")), h("div", null, h("b", null, num(s.versions)), h("span", null, "versiones")),
          h("div", null, h("b", null, megabytes(s.database_bytes)), h("span", null, "base de datos")), h("div", null, h("b", null, num(s.files)), h("span", null, "archivos guardados"))),
        fine("Suma de los archivos guardados por el portal: documentos, versiones y adjuntos. Medido " + ago(s.measured) + "."))),
  ];
}

/* ---------- Actividad ---------- */
const VERBS = [
  [(a) => a.startsWith("release:"), "publicó una versión de", "send"],
  [(a) => a === "publish", "guardó una versión de", "edit"],
  [(a) => a.startsWith("editor-checkpoint"), "guardó un punto de edición en", "edit"],
  [(a) => a.startsWith("editor-restore"), "restauró una versión de", "restore"],
  [(a) => a.startsWith("access:"), "cambió el acceso de", "team"],
  [(a) => a === "rename", "renombró", "type"],
  [(a) => a === "organize", "organizó", "folder"],
  [(a) => a === "import-private", "importó", "file"],
];
const ACCOUNT_VERBS = { "merge-alias": "unió dos accesos de su cuenta", "link-identity": "conectó su cuenta de Colmena", "create-from-identity": "creó su cuenta desde Colmena", "unlink-identity": "quitó una conexión con Colmena" };
async function drawActivity() {
  const chips = h("div", { class: "ui-chips", role: "group", "aria-label": "Filtrar actividad" }, ACTIVITY.map(([key, label]) =>
    h("button", { class: "ui-chip", type: "button", "aria-pressed": String(S.act === key), onclick: () => { S.act = key; drawActivity(); } }, label)));
  const feed = h("div", { class: "adm-feed", "aria-live": "polite" }, h("p", { class: "adm-empty" }, "Cargando…"));
  els.actIn.replaceChildren(
    h("div", { class: "head" }, icon("clock", ""), h("h2", null, "Actividad reciente"),
      h("button", { class: "ui-iconbtn", type: "button", "aria-label": "Cerrar actividad", onclick: () => toggleActivity(false) }, icon("x", ""))),
    chips, feed, fine("Últimos 40 cambios de documentos y cuentas. Las notas personales siguen privadas."));
  try {
    const data = await api("/api/admin/activity" + (S.act ? "?kind=" + S.act : ""));
    feed.replaceChildren(...(data.items.length ? data.items.map((e) => {
      const [, verb, ic] = VERBS.find(([test]) => test(e.action)) || [null, null, "pulse"];
      const who = h("b", null, e.name || "Sistema");
      const sentence = verb ? [who, " " + verb + " ", e.artifact ? h("a", { href: "/a/" + e.artifact }, e.title) : h("b", null, e.title || "un documento borrado")]
        : [who, " · " + (ACCOUNT_VERBS[e.action] || e.action)];
      return h("div", { class: "adm-fe" }, h("span", { class: "fi" }, icon(ic)), h("p", null, sentence, h("time", { datetime: new Date(e.at * 1000).toISOString() }, when(e.at))));
    }) : [h("p", { class: "adm-empty" }, "Sin cambios de este tipo.")]));
  } catch (error) {
    feed.replaceChildren(h("p", { class: "adm-empty" }, error.message));
  }
}
function toggleActivity(open) {
  S.actOpen = open;
  els.side.classList.toggle("open", open);
  els.app.classList.toggle("side-open", open);
  els.actBtn.setAttribute("aria-pressed", String(open));
  if (open) {
    drawActivity();
    els.side.querySelector("button")?.focus();
  } else if (els.side.contains(document.activeElement)) els.actBtn.focus();
}

const VIEWS = { resumen, lectura, documentos, personas, agentes, sistema };

async function renderAdmin() {
  await loadAssets();
  if (state.view !== "admin") return;
  const fresh = !root;
  mount();
  root.hidden = false;
  if (!fresh) return show(VIEWS[S.section], { keep: true });
  const params = new URLSearchParams(location.search);
  if (["7", "30", "all"].includes(params.get("days"))) {
    S.days = params.get("days");
    for (const b of els.period.children) b.setAttribute("aria-pressed", String(b.dataset.days === S.days));
  }
  if (params.get("section") !== null && params.get("section") !== "resumen")
    api("/api/admin/summary?days=" + S.days).then(setBadges).catch(() => {});
  return go(params.get("section") || "resumen");
}
Object.assign(portal, { renderAdmin });
