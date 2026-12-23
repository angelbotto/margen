/* Compartir y acceso: visibilidad, personas, dominios y enlace del artefacto. */
import { $, api, avatar, copy, h, icon, labels, make, num, portal, safe, state, toast, when } from "./core.js?v=869e9463bb0d";

let sharing = null,
  grants = [],
  domainSharing;
function shareSummary() {
  const form = $("#share-form"),
    mode = form.elements.visibility.value;
  $("#access-summary").textContent = {
    private:
      "Tu cuenta y la administración del portal pueden abrirlo. Guardar este modo retira los accesos de personas y dominios.",
    invited:
      "Tu cuenta, las personas y dominios autorizados y la administración pueden abrirlo. Reenviar el enlace no concede acceso.",
    unlisted:
      "Cualquiera con el enlace puede abrirlo. No aparece en la biblioteca pública.",
    public:
      "Cualquiera puede abrirlo y encontrarlo en la biblioteca pública.",
  }[mode];
  const allowed =
    ["public", "unlisted"].includes(mode) &&
    form.elements.comments.value === "readers";
  form.elements.guests.disabled = !allowed;
  if (!allowed) form.elements.guests.checked = false;
}
function showGrants() {
  const root = $("#grants");
  root.replaceChildren();
  grants.forEach((g, index) => {
    const row = make("div", undefined, "grant"),
      remove = make("button", "Quitar"),
      select = make("select");
    remove.type = "button";
    remove.setAttribute("aria-label", "Quitar acceso de " + g.email);
    remove.addEventListener("click", () => {
      grants.splice(index, 1);
      showGrants();
    });
    // La edición está apagada: «Editar» solo aparece para conservar un acceso que ya lo tenía.
    for (const [value, title] of [
      ["viewer", "Ver"],
      ["commenter", "Comentar"],
      ...(g.role === "editor" ? [["editor", "Editar"]] : []),
    ]) {
      const option = make("option", title);
      option.value = value;
      select.append(option);
    }
    select.value = g.role;
    select.setAttribute("aria-label", "Permiso de " + g.email);
    select.addEventListener("change", () => (g.role = select.value));
    row.append(make("span", g.email), select, remove);
    root.append(row);
  });
}
// Compartir tiene dos pestañas: Acceso (quién puede entrar) y Actividad (quién lo leyó).
let tabs = null, activityBox = null, activityTicket = 0;
function setTab(tab) {
  $("#share-dialog").dataset.tab = tab;
  for (const b of tabs.querySelectorAll("button")) b.setAttribute("aria-pressed", String(b.dataset.tab === tab));
  if (tab === "activity") drawActivity();
}
async function drawActivity() {
  const turn = ++activityTicket;
  activityBox.replaceChildren(h("p", null, "Consultando quién lo leyó…"));
  try {
    const data = await api("/api/artifacts/" + sharing.id + "/activity?days=30");
    if (turn !== activityTicket) return;
    const readers = data.readers || [], anon = data.anonymous || { visitors: 0, views: 0 };
    const opened = readers.reduce((sum, r) => sum + (r.views || 0), 0) + (anon.views || 0);
    const rows = readers.map((r) => h("tr", null,
      h("td", null, h("span", { class: "who" }, avatar(r.name, r.email || r.name), h("span", null, h("b", null, r.name), h("small", null, r.email || "Invitado")))),
      h("td", { class: "n" }, num(r.views)), h("td", { class: "n" }, when(r.last_seen, false))));
    if (anon.visitors)
      rows.push(h("tr", null, h("td", null, h("span", { class: "who" }, h("span", { class: "ui-av anon", "aria-hidden": "true" }, "?"),
        h("span", null, h("b", null, "Visitantes sin cuenta"), h("small", null, anon.visitors === 1 ? "1 navegador" : num(anon.visitors) + " navegadores")))),
        h("td", { class: "n" }, num(anon.views)), h("td", { class: "n" }, "—")));
    activityBox.replaceChildren(
      h("div", { class: "share-kpis" },
        h("div", null, h("b", null, num(data.reader_count ?? readers.length)), h("span", null, "lectores con cuenta")),
        h("div", null, h("b", null, num(opened)), h("span", null, "aperturas")),
        h("div", null, h("b", null, num(anon.visitors)), h("span", null, "sin cuenta"))),
      rows.length
        ? h("div", { class: "ui-tbx", tabindex: "0", "aria-label": "Quién lo leyó" }, h("table", { class: "ui-t" },
            h("thead", null, h("tr", null, h("th", null, "Lector"), h("th", { class: "n" }, "Aperturas"), h("th", { class: "n" }, "Última vez"))),
            h("tbody", null, rows)))
        : h("p", null, "Todavía no hay lecturas en los últimos 30 días."),
      h("p", null, data.owner
        ? "Últimos 30 días. Sólo tú ves esta lista. Quien activa «Ocultar mis lecturas» aparece como visitante sin cuenta; tus propias lecturas no cuentan."
        : "Sólo quien creó el documento ve quién lo leyó."),
      data.owner ? shareToggle(data.shared) : null);
  } catch (error) {
    if (turn === activityTicket) activityBox.replaceChildren(h("p", null, error.message));
  }
}
function shareToggle(on) {
  const input = h("input", { type: "checkbox" });
  input.checked = on;
  input.addEventListener("change", safe(async () => {
    input.disabled = true;
    try {
      await api("/api/artifacts/" + sharing.id + "/activity", { method: "PUT", body: JSON.stringify({ shared: input.checked }) });
      toast(input.checked ? "Los lectores autorizados ven los totales de actividad." : "La actividad queda visible sólo para ti.");
    } catch (error) { input.checked = !input.checked; throw error; }
    finally { input.disabled = false; }
  }));
  return h("label", { class: "check" }, input, "Mostrar los totales de actividad a quienes pueden leer el documento");
}
async function openShare(id, tab = "access") {
  sharing = await api("/api/artifacts/" + id);
  $("#share-form h2").textContent = "Compartir «" + sharing.title + "»";
  const form = $("#share-form");
  form.elements.visibility.value = sharing.visibility;
  form.elements.comments.value = sharing.comments;
  form.elements.guests.checked = !!sharing.guests;
  form.querySelector(".form-error").textContent = "";
  grants = sharing.grants.map((g) => ({ ...g }));
  domainSharing.set(sharing.domain_grants);
  showGrants();
  shareSummary();
  setTab(tab);
  $("#share-dialog").showModal();
}
export function init() {
  tabs = h("div", { class: "ui-seg share-tabs", role: "group", "aria-label": "Compartir" },
    h("button", { type: "button", "data-tab": "access", onclick: () => setTab("access") }, icon("team"), "Acceso"),
    h("button", { type: "button", "data-tab": "activity", onclick: () => setTab("activity") }, icon("eye"), "Actividad"));
  activityBox = h("div", { class: "share-activity", "aria-live": "polite" });
  $("#share-form .dialog-head").after(tabs, activityBox);
  domainSharing = window.MargenDomainSharing.create($("#domain-sharing"), () => {
    const visibility = $("#share-form").elements.visibility;
    if (domainSharing.get().length && visibility.value === "private") visibility.value = "invited";
    shareSummary();
  });
  $("#share-form").elements.visibility.addEventListener("change", shareSummary);
  $("#share-form").elements.comments.addEventListener("change", shareSummary);
  $("#add-invite").addEventListener("click", () => {
    const input = $("#invite-email");
    if (!input.value || !input.reportValidity()) return;
    const typed = input.value.trim();
    const email = typed.startsWith("persona:") ? typed : typed.toLowerCase();
    grants = grants.filter((g) => g.email !== email);
    grants.push({ email, role: $("#invite-role").value });
    input.value = "";
    if ($("#share-form").elements.visibility.value === "private")
      $("#share-form").elements.visibility.value = "invited";
    shareSummary();
    showGrants();
  });
  $("#share").addEventListener(
    "click",
    safe(() => openShare(state.current.id)),
  );
  $("#share-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.currentTarget,
      b = f.querySelector("button.primary");
    b.disabled = true;
    try {
      await api("/api/artifacts/" + sharing.id + "/access", {
        method: "PUT",
        body: JSON.stringify({
          visibility: f.elements.visibility.value,
          comments: f.elements.comments.value,
          guests: f.elements.guests.checked,
          grants,
          domain_grants: domainSharing.get(),
          expected_access: sharing.access_revision,
        }),
      });
      if (state.current?.id === sharing.id) {
        state.current = await api("/api/artifacts/" + state.current.id);
        $("#doc-meta").textContent =
          state.current.space + " · " + labels[state.current.visibility];
        await portal.refreshReview();
      } else await portal.load();
      f.closest("dialog").close();
      toast("Permisos actualizados.");
    } catch (error) {
      f.querySelector(".form-error").textContent = error.message;
    } finally {
      b.disabled = false;
    }
  });
  $("#copy-link").textContent = "Copiar enlace actual";
  $("#copy-link").addEventListener("click", () => {
    copy(location.origin + "/a/" + sharing.id);
    $("#access-summary").textContent =
      "Enlace copiado con los permisos guardados. Los cambios de este formulario requieren Guardar permisos.";
  });
}
Object.assign(portal, { openShare });
