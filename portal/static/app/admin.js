/* Ajustes y administración: conexiones de agentes, avisos y el panel de operación del portal. */
import { $, api, empty, make, portal, safe, state, toast } from "./core.js?v=590ea2f2114c";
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
  root.append(distribution);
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
Object.assign(portal, { renderConnections, renderNotifications, renderAdmin, noticeBadge });
