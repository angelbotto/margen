/* Ajustes personales: conexiones de agentes y avisos. Administración vive en admin-panel.js. */
import { $, api, empty, make, portal, safe, state, toast, h, icon, when } from "./core.js?v=869e9463bb0d";
const day = (seconds) => new Date(seconds * 1000).toLocaleDateString("es", { day: "numeric", month: "short", year: "numeric" });
const KEY_ACCESS = { read: "Solo leer", review: "Leer y comentar", manage: "Cambiar quién ve" };
const KEY_ABOUT = {
  read: "Puede leer tus artefactos, sus comentarios y tus avisos. No escribe nada. Es la que conviene en un equipo donde trabajan agentes.",
  review: "Puede leer, comentar, responder, resolver comentarios y ver tus avisos. Lo que escriba sale con tu nombre: guárdala solo en un equipo que uses tú. No puede publicar, cambiar quién ve, borrar ni crear llaves.",
  manage: "Puede lo mismo que la de comentar. Además ve quién leyó cada artefacto y con quién lo compartes, con sus correos, y puede dejarlo privado o invitar personas a ver o comentar. No puede abrirlo a cualquiera, agregar dominios ni editores, publicar, borrar ni crear llaves. Cada cambio queda registrado. Guárdala solo en un equipo que uses tú.",
};
// ?llave=manage&nombre=…: otra aplicación abre esta página con el permiso que necesita ya elegido. Se lee al cargar, antes de que
// el menú reescriba la dirección. Solo llena el formulario: la llave la crea la persona.
const ASKED = new URLSearchParams(location.search), askedAccess = Object.hasOwn(KEY_ACCESS, ASKED.get("llave") ?? "") ? ASKED.get("llave") : null;
// Una llave para otra aplicación tuya: hace solo lo que dice su permiso, y vence.
function limitedKeyForm(ui, done) {
  const form = make("div", undefined, "connection-form limited-key"), row = make("div", undefined, "connection-form-row");
  const nameLabel = make("label", "Llave para otra aplicación tuya"), name = make("input"), days = make("select"), create = make("button", "Crear llave", "primary");
  const can = make("select"), about = make("p", undefined, "install-help");
  can.setAttribute("aria-label", "Qué puede hacer");
  for (const [value, title] of Object.entries(KEY_ACCESS)) { const option = make("option", title); option.value = value; can.append(option); }
  if (askedAccess) can.value = askedAccess;
  const explain = () => { about.textContent = KEY_ABOUT[can.value]; };
  can.addEventListener("change", explain); explain();
  name.id = "limited-key-name"; nameLabel.htmlFor = name.id; name.placeholder = "Ej. Herdr · Mac mini"; name.maxLength = 80; name.autocomplete = "off";
  if (askedAccess) name.value = (ASKED.get("nombre") ?? "").slice(0, 80);
  days.setAttribute("aria-label", "Cuánto dura");
  for (const [value, title] of [[30, "30 días"], [90, "90 días"], [365, "1 año"]]) { const option = make("option", title); option.value = value; days.append(option); }
  days.value = "90"; create.prepend(ui.icon("key")); row.append(name, can, days, create);
  const output = make("div"); output.hidden = true;
  create.addEventListener("click", safe(async () => {
    if (!name.value.trim()) { name.focus(); return toast("Ponle un nombre para reconocerla después."); }
    create.disabled = true;
    try {
      const result = await api("/api/tokens", { method: "POST", body: JSON.stringify({ label: name.value, access: can.value, days: Number(days.value) }) });
      const secret = make("pre", result.token, "connection-secret"), copy = make("button", "Copiar llave"), status = make("p", undefined, "install-status");
      copy.prepend(ui.icon("copy")); status.setAttribute("role", "status"); copy.onclick = () => ui.copyText(result.token, status, secret);
      output.replaceChildren(make("p", "Se muestra una sola vez. Vence el " + day(result.expires) + ".", "install-help"), secret, copy, status);
      output.hidden = false; name.value = "";
      await done();
    } finally { create.disabled = false; }
  }));
  form.append(nameLabel, row, about, output);
  return form;
}
// Ajustes → Agentes la dibuja en su propia sección; sin destino, ocupa los resultados.
async function renderConnections(target) {
  const root = target || $("#results");
  root.replaceChildren();
  if (!target) $("#count").textContent = "";
  if (!state.user?.verified) {
    empty(
      "Conecta tu cuenta.",
      "Entra con tu correo para autorizar a Claude, Codex o Hermes.",
      true,
    );
    return;
  }
  const ui = window.MargenInstall;
  const section = make("section", undefined, "connection install-connection");
  const identity = make("div", undefined, "connection-account");
  identity.append(ui.icon("user"), make("span", "Publicarás como " + state.user.email));
  section.append(
    make("h2", "Tu biblioteca, en tus agentes"), identity,
    make("p", "Instala el skill donde trabajas y conecta este equipo a tu cuenta. Los agentes de tu usuario comparten la conexión; cada compañero debe crear la suya.", "install-help"),
  );
  const install = make("pre"), terminal = make("div", undefined, "install-terminal");
  const terminalHead = make("div", "Terminal", "install-terminal-head");
  const actions = make("div", undefined, "install-command-actions"), installSummary = make("span"), copy = make("button", "Copiar comando", "primary");
  copy.prepend(ui.icon("copy"));
  const copyStatus = make("p", undefined, "install-status"); copyStatus.setAttribute("role", "status");
  const connectCommand = make("pre"), connectRow = make("div", undefined, "install-connect-command");
  const copyConnect = make("button"); copyConnect.append(ui.icon("copy")); copyConnect.setAttribute("aria-label", "Copiar comando de conexión");
  const connectStatus = make("p", undefined, "install-status"); connectStatus.setAttribute("role", "status");
  const picker = ui.selector(section, install, (platform, choice) => {
    copy.disabled = !choice.valid; terminal.classList.toggle("is-empty", !choice.valid);
    terminalHead.textContent = choice.shell + " · Instalación personal";
    installSummary.textContent = choice.valid ? choice.names.join(" + ") : "Elige tus agentes";
    copyStatus.textContent = ""; connectStatus.textContent = "";
    connectCommand.textContent = ui.connectionCommand(platform, location.origin, state.user.email);
  });
  copy.onclick = () => { if (picker.state.valid) ui.copyText(install.textContent, copyStatus, install); };
  copyConnect.onclick = () => ui.copyText(connectCommand.textContent, connectStatus, connectCommand);
  actions.append(installSummary, copy); terminal.append(terminalHead, install, actions);
  section.append(terminal, copyStatus);
  const form = make("div", undefined, "connection-form"), nameLabel = make("label", "03 · Nombre de esta conexión");
  const label = make("input"); label.id = "agent-connection-name"; nameLabel.htmlFor = label.id;
  label.placeholder = "Ej. Mi portátil · Claude"; label.maxLength = 80; label.autocomplete = "off";
  const row = make("div", undefined, "connection-form-row"), create = make("button", "Crear token personal", "primary");
  create.prepend(ui.icon("key")); row.append(label, create);
  const output = make("div"); output.hidden = true;
  create.addEventListener("click", safe(async () => {
    create.disabled = true;
    try {
      const result = await api("/api/tokens", { method: "POST", body: JSON.stringify({label: label.value || "Mi equipo"}) });
      const secret = make("pre", result.token, "connection-secret"), copyToken = make("button", "Copiar token");
      copyToken.prepend(ui.icon("copy"));
      const tokenStatus = make("p", undefined, "install-status"); tokenStatus.setAttribute("role", "status");
      copyToken.onclick = () => ui.copyText(result.token, tokenStatus, secret);
      output.replaceChildren(make("p", "Token de " + state.user.email + ". Se muestra una sola vez. Pégalo únicamente cuando lo pida la terminal.", "install-help"), secret, copyToken, tokenStatus);
      output.hidden = false; create.textContent = "Token creado";
    } catch (error) { create.disabled = false; throw error; }
  }));
  connectRow.append(connectCommand, copyConnect);
  form.append(nameLabel, row, make("p", "Esta etiqueta identifica al agente en tus comentarios. La verán quienes puedan leerlos y quedará en el historial aunque revoques el token.", "install-help"), output,
    make("p", "Ejecuta este comando y pega el token cuando te lo pida. La entrada es oculta; Margen verificará que corresponde a " + state.user.email + ".", "install-help"),
    connectRow, connectStatus,
    make("p", "Abre una conversación nueva y pide «Usa el skill margen». Puedes comprobar la cuenta con margen status y revocar su acceso aquí cuando quieras.", "install-help"),
  );
  const list = make("div");
  const paint = async () => {
    const { tokens } = await api("/api/tokens");
    list.replaceChildren(...tokens.map((token) => {
      const row = make("div", undefined, "token-row"), remove = make("button", "Revocar");
      if (token.access) remove.setAttribute("aria-label", "Revocar la llave " + token.label);
      remove.addEventListener("click", safe(async () => {
        await api("/api/tokens/" + token.hash, { method: "DELETE", body: "{}" });
        await paint();
      }));
      const limited = token.access && " · " + (KEY_ACCESS[token.access] || "Permiso desconocido") + (token.expires * 1000 > Date.now() ? " · vence el " : " · venció el ") + day(token.expires);
      row.append(make("span", token.label + (limited || " · " + new Date(token.created * 1000).toLocaleDateString("es"))), remove);
      return row;
    }));
  };
  section.append(form, limitedKeyForm(ui, paint), list); root.append(section);
  await paint();
}
async function noticeBadge() {
  if (!state.user?.verified) return;
  const data = await api("/api/notifications");
  $("#notification-count").textContent =
    [...data.items, ...data.requests].filter((n) => !n.seen).length || "";
}
// Comentarios → Para ti: menciones, respuestas, asignados y comentarios nuevos. El resumen por correo vive en Ajustes → Avisos.
const NOTICE = {
  mention: ["at", "Te mencionaron en"],
  create: ["msg", "Comentario nuevo en"],
  reply: ["reply", "Respondieron en"],
  assign: ["task", "Te asignaron un comentario en"],
};
async function renderNotifications() {
  const root = $("#results");
  $("#count").textContent = "";
  const data = await api("/api/notifications");
  if (state.view !== "notifications") return;
  root.className = "notices";
  root.replaceChildren();
  const unread = [...data.items, ...data.requests].filter((n) => !n.seen).length;
  $("#notification-count").textContent = unread || "";
  const read = h("button", { type: "button", class: "ui-btn", disabled: !unread }, icon("check"), "Marcar todo como leído");
  read.addEventListener("click", safe(async () => {
    await api("/api/notifications/read", { method: "POST", body: JSON.stringify({ all: true }) });
    await renderNotifications();
  }));
  root.append(h("div", { class: "notices-bar" }, h("span", { class: "ui-muted" }, unread ? (unread === 1 ? "1 aviso sin leer" : unread + " avisos sin leer") : "Estás al día."), read));
  const list = h("div", { class: "ui-card notices-list" });
  // Pedidos de acceso desde Colmena: se van solos cuando la persona ya puede leerlo.
  for (const r of data.requests) {
    const link = h("a", { class: "notice" + (r.seen ? "" : " unread"), href: "/a/" + r.artifact },
      r.seen ? null : h("span", { class: "dot", "aria-hidden": "true" }),
      h("span", { class: "ic" }, icon("team")),
      h("span", { class: "bd" }, h("span", null, r.name + " pide acceso a ", h("b", null, r.title)), h("small", null, "Para dárselo, escribe " + r.person + " en Compartir.")),
      h("time", { datetime: new Date(r.created).toISOString() }, when(r.created / 1000)));
    link.addEventListener("click", () => {
      fetch("/api/notifications/read", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ request: r.id }), keepalive: true }).catch(() => {});
    });
    list.append(link);
  }
  for (const n of data.items) {
    const [ic, verb] = NOTICE[n.kind] || ["bell", "Novedad en"];
    const link = h("a", { class: "notice" + (n.seen ? "" : " unread"), href: "/a/" + n.artifact + "?thread=" + encodeURIComponent(n.thread) },
      n.seen ? null : h("span", { class: "dot", "aria-hidden": "true" }),
      h("span", { class: "ic" }, icon(ic)),
      h("span", { class: "bd" }, h("span", null, verb + " ", h("b", null, n.title))),
      h("time", { datetime: new Date(n.created).toISOString() }, when(n.created / 1000)),
      n.kind === "assign" ? h("span", { class: "ui-tag warn" }, "Asignado") : null);
    link.addEventListener("click", () => {
      fetch("/api/notifications/read", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: n.id }),
        keepalive: true,
      }).catch(() => {});
    });
    list.append(link);
  }
  if (!data.items.length && !data.requests.length) list.append(h("p", { class: "notices-empty" }, "No tienes avisos pendientes."));
  root.append(list, h("p", { class: "notices-digest ui-fine" }, icon("mail"), "Resumen por correo: ", h("b", null, data.frequency === "daily" ? "una vez al día" : "apagado"), ". ",
    h("a", { href: "/?view=settings&section=avisos", "data-settings": "avisos" }, "Cambiar en Ajustes")));
}
Object.assign(portal, { renderConnections, renderNotifications, noticeBadge });
