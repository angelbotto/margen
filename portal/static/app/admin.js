/* Ajustes y administración: conexiones de agentes, avisos y el panel de operación del portal. */
import { $, K, api, empty, make, portal, safe, state, toast } from "./core.js?v=6ef2b07000cf";
async function renderConnections() {
  const root = $("#results");
  root.replaceChildren();
  $("#count").textContent = "";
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
  section.append(form); root.append(section);
  const tokens = (await api("/api/tokens")).tokens;
  for (const token of tokens) {
    const row = make("div", undefined, "token-row"),
      remove = make("button", "Revocar");
    remove.addEventListener(
      "click",
      safe(async () => {
        await api("/api/tokens/" + token.hash, {
          method: "DELETE",
          body: "{}",
        });
        await renderConnections();
      }),
    );
    row.append(
      make(
        "span",
        token.label +
          " · " +
          new Date(token.created * 1000).toLocaleDateString("es"),
      ),
      remove,
    );
    section.append(row);
  }
}
async function noticeBadge() {
  if (!state.user?.verified) return;
  const data = await api("/api/notifications");
  $("#notification-count").textContent =
    data.items.filter((n) => !n.seen).length || "";
}
async function renderNotifications() {
  const root = $("#results");
  $("#count").textContent = "";
  root.className = "workspace-view";
  const data = await api("/api/notifications");
  if (state.view !== "notifications") return;
  root.replaceChildren();
  const header = make("section", undefined, "workspace-intro");
  header.append(
    make("p", "Bandeja de avisos", "eyebrow"),
    make("h2", "Lo que necesita tu atención."),
    make(
      "p",
      "Comentarios nuevos, respuestas y menciones. Tus notas privadas no avisan a otras personas.",
      "muted",
    ),
  );
  const settings = make("div", undefined, "notification-settings"),
    label = make("label", "Resumen por correo"),
    frequency = make("select");
  frequency.append(
    new Option("Apagado", "off"),
    new Option("Diario · sólo pendientes", "daily"),
  );
  frequency.value = data.frequency;
  label.append(frequency);
  frequency.addEventListener(
    "change",
    safe(async () => {
      await api("/api/notifications/settings", {
        method: "PUT",
        body: JSON.stringify({ frequency: frequency.value }),
      });
      toast(
        frequency.value === "daily"
          ? "Resumen diario activado para tu correo verificado."
          : "Resumen por correo desactivado.",
      );
    }),
  );
  const read = make("button", "Marcar todos leídos");
  read.addEventListener(
    "click",
    safe(async () => {
      await api("/api/notifications/read", {
        method: "POST",
        body: JSON.stringify({ all: true }),
      });
      await renderNotifications();
    }),
  );
  settings.append(label, read);
  header.append(settings);
  root.append(header);
  $("#notification-count").textContent =
    data.items.filter((n) => !n.seen).length || "";
  for (const n of data.items) {
    const row = make(
        "article",
        undefined,
        "notification" + (n.seen ? "" : " unread"),
      ),
      link = make("a", n.title);
    link.href =
      "/a/" + n.artifact + "?thread=" + encodeURIComponent(n.thread);
    link.addEventListener("click", () => {
      fetch("/api/notifications/read", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: n.id }),
        keepalive: true,
      }).catch(() => {});
    });
    row.append(
      make(
        "span",
        {
          mention: "Te mencionaron",
          create: "Nuevo comentario",
          reply: "Nueva respuesta",
          assign: "Seguimiento asignado",
        }[n.kind] || "Actualización",
        "eyebrow",
      ),
      link,
      make("time", new Date(n.created).toLocaleString("es"), "muted"),
    );
    root.append(row);
  }
  if (!data.items.length)
    root.append(make("p", "No tienes avisos pendientes.", "empty"));
}
async function renderAdmin() {
  const root = $("#results");
  root.className = "workspace-view admin-dashboard";
  $("#count").textContent = "";
  root.replaceChildren(make("p", "Cargando administración…", "muted"));
  let data;
  try { data = await api("/api/admin"); }
  catch (error) {
    if (state.view !== "admin") return;
    const retry = make("button", "Volver a intentar");
    retry.addEventListener("click", () => renderAdmin());
    root.replaceChildren(make("p", error.message, "muted"), retry);
    return;
  }
  if (state.view !== "admin") return;
  root.replaceChildren();
  const summary = make("div", undefined, "admin-section-heading");
  summary.append(make("h2", "Visión general"));
  const community = make("a", "Revisar aportes de la comunidad");
  community.href = "/?view=developers";
  const shortcuts = make("div", undefined, "admin-shortcuts");
  const allArtifacts = make("a", "Ver todos los artefactos");
  allArtifacts.href = "/?view=all";
  shortcuts.append(allArtifacts, community);
  summary.append(shortcuts);
  root.append(summary);
  const metrics = make("div", undefined, "admin-metrics");
  for (const [key, label] of [
    ["users", "Identidades"],
    ["artifacts", "Artefactos"],
    ["versions", "Versiones"],
    ["drafts", "Borradores"],
    ["archived", "Archivados"],
  ]) {
    const card = make("div");
    card.append(
      make("span", label),
      make("strong", String(data.counts[key])),
      make("small", {users:"Incluye invitados", artifacts:"En toda la biblioteca", versions:"Historial conservado", drafts:"Pendientes de publicación", archived:"Con enlace conservado"}[key]),
    );
    metrics.append(card);
  }
  root.append(metrics);
  const distribution = make("section", undefined, "admin-distribution");
  distribution.setAttribute("aria-label", "Cuentas, acceso y aperturas");
  for (const [title, pairs, note] of [
    ["Cuentas", [["Verificadas", data.counts.verified_users], ["Invitados", data.counts.guest_users]], "Las identidades invitadas no tienen correo verificado."],
    ["Acceso de los artefactos", [["Privados", data.visibility.private], ["Personas y dominios", data.visibility.invited], ["Con enlace", data.visibility.unlisted], ["Públicos", data.visibility.public]], "Incluye documentos archivados; archivar conserva su acceso."],
    ["Aperturas · 30 días", [["Aperturas registradas", data.traffic.views]], "Del " + data.traffic.since + " al " + data.traffic.until + " (UTC). No son visitantes únicos; sólo incluye la medición activada."],
  ]) {
    const panel = make("div"), list = make("dl");
    panel.append(make("h3", title));
    for (const [label, value] of pairs) {
      const row = make("div"); row.append(make("dt", label), make("dd", String(value))); list.append(row);
    }
    panel.append(list, make("p", note, "muted")); distribution.append(panel);
  }
  root.append(distribution, readership());
  const performance = make("details", undefined, "operation-card admin-performance");
  performance.append(make("summary", "Rendimiento del servicio"));
  performance.addEventListener("toggle", async () => {
    if (!performance.open || performance.dataset.loaded || performance.dataset.loading) return;
    performance.dataset.loading = "1";
    performance.querySelector(".performance-error")?.remove();
    try {
      const sample = await api("/api/operations/performance");
      const table = make("table"),
        head = make("tr");
      for (const label of [
        "Ruta",
        "Muestras",
        "p50 (ms)",
        "p95 (ms)",
        "Errores 5xx",
      ])
        head.append(make("th", label));
      const thead = make("thead");
      thead.append(head);
      table.append(thead);
      const tbody = make("tbody");
      for (const r of sample.routes) {
        const row = make("tr");
        for (const value of [
          r.route,
          r.samples,
          r.p50_ms,
          r.p95_ms,
          r.server_errors,
        ])
          row.append(make("td", String(value)));
        tbody.append(row);
      }
      table.append(tbody);
      const scroll = make("div", undefined, "tabla-caja");
      scroll.tabIndex = 0;
      scroll.setAttribute("aria-label", "Tiempos del servicio");
      scroll.append(table);
      performance.append(
        make(
          "p",
          "Últimas 2000 solicitudes de este proceso. La ventana se reinicia al desplegar. No incluye tiempos de red ni de dibujo del navegador.",
          "muted",
        ),
        scroll,
      );
      performance.dataset.loaded = "1";
    } catch (e) {
      const error = make("p", "No pudimos consultar el rendimiento. Cierra y abre esta sección para reintentar.", "performance-error");
      error.setAttribute("role", "status");
      performance.append(error);
    } finally {
      delete performance.dataset.loading;
    }
  });
  const health = make("div", undefined, "admin-section-heading");
  health.append(make("h2", "Estado del servicio"));
  root.append(health);
  root.append(make("p", "Respaldo, restauración y copia externa: comprobación vigente durante 48 horas. Procesos programados: últimos 5 minutos.", "admin-health-note muted"));
  const operations = make("div", undefined, "operations-grid");
  for (const [key, title] of [
    ["backup", "Respaldo automático"],
    ["restore", "Restauración ensayada"],
    ["external", "Copia fuera del NAS"],
    ["worker", "Procesos programados"],
  ]) {
    const state = data.operations[key],
      fresh =
        state?.ok &&
        Date.now() / 1000 - state.at < (key === "worker" ? 300 : 172800),
      card = make("section", undefined, "operation-card");
    card.append(
      make("h3", title),
      make(
        "span",
        fresh ? "Verificado" : state ? "Requiere atención" : "Sin registro",
        fresh ? "status-good" : "status-pending",
      ),
      make(
        "p",
        state?.at
          ? new Date(state.at * 1000).toLocaleString("es")
          : "Aún no se ha registrado una ejecución.",
        "muted",
      ),
    );
    if (state?.detail) card.append(make("p", state.detail));
    operations.append(card);
  }
  root.append(operations, performance);
  const stats = make(
    "p",
    data.counts.users +
      " identidades · " +
      data.counts.tokens +
      " conexiones de agentes · " +
      Math.round(data.file_bytes / 1024 / 1024) +
      " MB de archivos",
    "meta",
  );
  root.append(stats);
  const activity = make("section", undefined, "admin-activity");
  activity.append(make("h3", "Actividad reciente"));
  activity.append(make("p", "Últimos 40 cambios de documentos y cuentas. Las notas personales conservan su privacidad.", "muted"));
  const actions = {
    organize: "Organización actualizada",
    rename: "Nombre actualizado",
    publish: "Versión guardada",
  };
  if (!data.activity.length) activity.append(make("p", "Aún no hay actividad registrada.", "muted"));
  for (const event of data.activity) {
    const row = make("div", undefined, "activity-row");
    const occurred = make("time", new Date(event.at * 1000).toLocaleString("es"));
    occurred.dateTime = new Date(event.at * 1000).toISOString();
    row.append(
      occurred,
      make(
        "span",
        actions[event.action] ||
          (event.action.startsWith("release:")
            ? "Versión publicada"
            : event.action.startsWith("access:")
              ? "Acceso actualizado"
              : event.action),
      ),
      make("span", event.title || "Cuenta"),
      make("span", event.name || "Sistema", "muted"),
    );
    activity.append(row);
  }
  root.append(activity);
}
// Lectura por persona: top de documentos y de lectores, con detalle al hacer clic.
const READ_PERIODS = [["7", "7 días"], ["30", "30 días"], ["all", "Todo"]];
const number = (value) => Number(value || 0).toLocaleString("es");
const when = (seconds) => new Date(seconds * 1000).toLocaleString("es", { dateStyle: "medium", timeStyle: "short" });
function readership() {
  const section = make("section", undefined, "admin-readership");
  section.setAttribute("aria-labelledby", "readership-title");
  const head = make("div", undefined, "admin-section-heading"), title = make("h2", "Lectura");
  title.id = "readership-title";
  const periods = make("div", undefined, "readership-periods");
  periods.setAttribute("role", "group");
  periods.setAttribute("aria-label", "Período");
  const body = make("div", undefined, "readership-body"), status = make("p", "", "muted readership-status");
  status.setAttribute("role", "status");
  let days = "30", ticket = 0, current = () => overview();
  for (const [value, label] of READ_PERIODS) {
    const b = make("button", label);
    b.type = "button";
    b.dataset.days = value;
    b.setAttribute("aria-pressed", String(value === days));
    b.addEventListener("click", () => {
      days = value;
      for (const other of periods.children) other.setAttribute("aria-pressed", String(other === b));
      current();
    });
    periods.append(b);
  }
  head.append(title, periods);
  section.append(head, status, body);
  const load = async (path) => {
    const mine = ++ticket;
    status.textContent = "Consultando lecturas…";
    section.setAttribute("aria-busy", "true");
    try {
      const data = await api(path + (path.includes("?") ? "&" : "?") + "days=" + days);
      if (mine !== ticket) return null;
      status.textContent = "";
      return data;
    } catch (error) {
      if (mine === ticket) status.textContent = error.message;
      return null;
    } finally {
      if (mine === ticket) section.removeAttribute("aria-busy");
    }
  };
  const back = () => {
    const b = make("button", "Volver al resumen", "readership-back");
    b.type = "button";
    b.prepend(K.icon("back"));
    b.addEventListener("click", () => overview());
    return b;
  };
  const metric = (value, label) => {
    const item = make("span");
    item.append(make("strong", number(value)), document.createTextNode(" " + label));
    return item;
  };
  function ranking(titleText, rows, max, row) {
    const panel = make("div", undefined, "readership-panel"), list = make("ol");
    panel.append(make("h3", titleText));
    for (const item of rows) list.append(row(item, Math.max(4, Math.round((item.__value / (max || 1)) * 100))));
    if (!rows.length) panel.append(make("p", "Sin lecturas en este período.", "muted"));
    panel.append(list);
    return panel;
  }
  function entry(name, detail, numbers, share, open) {
    const li = make("li"), b = make("button", undefined, "readership-row");
    b.type = "button";
    const label = make("span", undefined, "readership-name");
    label.append(make("strong", name), make("small", detail));
    const bar = make("span", undefined, "readership-bar");
    bar.setAttribute("aria-hidden", "true");
    bar.style.setProperty("--share", share + "%");
    b.append(label, make("span", numbers, "readership-numbers"), bar);
    b.addEventListener("click", open);
    li.append(b);
    return li;
  }
  async function overview() {
    current = overview;
    const data = await load("/api/admin/readership");
    if (!data) return;
    const t = data.totals;
    const summary = make("p", undefined, "readership-summary");
    summary.append(metric(t.visitors, "visitantes únicos"), metric(t.views, "vistas"), metric(t.documents, "documentos"), metric(t.anonymous_visitors, "sin cuenta"));
    const grid = make("div", undefined, "readership-grid");
    const topDocs = data.documents.map((d) => ({ ...d, __value: d.visitors }));
    const topUsers = data.users.map((u) => ({ ...u, __value: u.documents }));
    grid.append(
      ranking("Documentos más leídos", topDocs, topDocs[0]?.__value, (d, share) =>
        entry(d.title, d.owner + " · " + when(d.last_seen),
          number(d.visitors) + " únicos · " + number(d.visits) + " visitas · " + number(d.views) + " vistas", share,
          () => documentDetail(d.id))),
      ranking("Lectores más activos", topUsers, topUsers[0]?.__value, (u, share) =>
        entry(u.name, (u.email || "Invitado") + " · " + when(u.last_seen),
          number(u.documents) + " documentos · " + number(u.views) + " vistas", share,
          () => personDetail(u.id))),
    );
    const anonymous = make("p", undefined, "readership-anonymous muted");
    anonymous.append(make("strong", "Visitantes sin cuenta"), document.createTextNode(" · " + number(t.anonymous_visitors) + " navegadores · " + number(t.anonymous_views) + " vistas. Cuentan en los únicos de cada documento; no aparecen en el top de lectores."));
    grid.lastChild.append(anonymous);
    const note = make("p", (data.since ? "Del " + data.since + " al " + data.until : "Hasta " + data.until) + " (UTC). Una visita es un lector en un día; las vistas cuentan cada apertura. Las cuentas que ocultan sus lecturas figuran sin cuenta. No incluye al creador ni a los agentes.", "muted readership-note");
    body.replaceChildren(summary, grid, note);
  }
  function table(headings, rows) {
    const scroll = make("div", undefined, "tabla-caja"), t = make("table", undefined, "readership-table");
    scroll.tabIndex = 0;
    const head = make("tr");
    for (const h of headings) head.append(make("th", h));
    const thead = make("thead"), tbody = make("tbody");
    thead.append(head);
    for (const cells of rows) {
      const tr = make("tr");
      for (const cell of cells) {
        const td = make("td");
        td.append(cell instanceof Node ? cell : document.createTextNode(String(cell)));
        tr.append(td);
      }
      tbody.append(tr);
    }
    t.append(thead, tbody);
    scroll.append(t);
    return scroll;
  }
  const person = (name, email) => {
    const cell = make("span", undefined, "readership-person");
    cell.append(make("span", name), make("small", email || "Invitado"));
    return cell;
  };
  async function personDetail(id) {
    current = () => personDetail(id);
    const data = await load("/api/admin/readership/users/" + encodeURIComponent(id));
    if (!data) return;
    const heading = make("div", undefined, "readership-detail-head");
    heading.append(make("h3", data.user.name), make("p", (data.user.email || "Invitado") + " · " + number(data.documents.length) + " documentos", "muted"));
    const rows = data.documents.map((d) => {
      const link = make("a", d.title);
      link.href = "/a/" + d.id;
      return [link, number(d.views), number(d.days), when(d.first_seen), when(d.last_seen)];
    });
    body.replaceChildren(back(), heading, rows.length ? table(["Documento", "Vistas", "Visitas", "Primera vez", "Última vez"], rows) : make("p", "Sin lecturas en este período.", "muted"));
    if (data.documents.length >= data.limit) body.append(make("p", "Mostrando los " + data.limit + " más recientes.", "muted"));
    body.querySelector(".readership-back").focus();
  }
  async function documentDetail(id) {
    current = () => documentDetail(id);
    const data = await load("/api/admin/readership/artifacts/" + encodeURIComponent(id));
    if (!data) return;
    const heading = make("div", undefined, "readership-detail-head"), open = make("a", "Abrir documento");
    open.href = "/a/" + data.artifact.id;
    heading.append(make("h3", data.artifact.title), make("p", data.artifact.owner + " · " + number(data.visitors) + " visitantes únicos · " + number(data.views) + " vistas", "muted"), open);
    const rows = data.readers.map((r) => [person(r.name, r.email), number(r.views), number(r.days), when(r.last_seen)]);
    if (data.anonymous.visitors) rows.push([person("Visitantes sin cuenta", number(data.anonymous.visitors) + " navegadores"), number(data.anonymous.views), "—", "—"]);
    body.replaceChildren(back(), heading, rows.length ? table(["Lector", "Vistas", "Visitas", "Última vez"], rows) : make("p", "Sin lecturas en este período.", "muted"));
    if (data.reader_count > data.readers.length) body.append(make("p", "Mostrando " + data.readers.length + " de " + data.reader_count + " lectores.", "muted"));
    body.querySelector(".readership-back").focus();
  }
  overview();
  return section;
}
Object.assign(portal, { renderConnections, renderNotifications, renderAdmin, noticeBadge });
