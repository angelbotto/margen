/* Compartir y acceso: visibilidad, personas, dominios y enlace del artefacto. */
import { $, api, copy, labels, make, portal, safe, state, toast } from "./core.js?v=590ea2f2114c";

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
    for (const [value, title] of [
      ["viewer", "Ver"],
      ["commenter", "Comentar"],
      ["editor", "Editar"],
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
async function openShare(id) {
  sharing = await api("/api/artifacts/" + id);
  const form = $("#share-form");
  form.elements.visibility.value = sharing.visibility;
  form.elements.comments.value = sharing.comments;
  form.elements.guests.checked = !!sharing.guests;
  form.querySelector(".form-error").textContent = "";
  grants = sharing.grants.map((g) => ({ ...g }));
  domainSharing.set(sharing.domain_grants);
  showGrants();
  shareSummary();
  $("#share-dialog").showModal();
}
export function init() {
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
    const email = input.value.trim().toLowerCase();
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
