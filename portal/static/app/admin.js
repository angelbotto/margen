/* Ajustes personales: conexiones de agentes y avisos. Administración vive en admin-panel.js. */
import { $, api, empty, make, portal, safe, state, toast } from "./core.js?v=6ef2b07000cf";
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
Object.assign(portal, { renderConnections, renderNotifications, noticeBadge });
