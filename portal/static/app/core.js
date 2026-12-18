/* Utilidades de red y DOM, estado compartido y el registro entre áreas del portal. */
// Las áreas sólo importan este módulo; lo que una ofrece a otra va en `portal`. Así el grafo
// no tiene ciclos y cada import puede llevar el hash de su contenido (scripts/version_portal_modules.mjs).
export const portal = {};
export const state = {
  user: null,
  view: "mine",
  current: null,
  layout: "grid",
  authOptions: { google: false, email: true },
  advancedFilters: "",
  selectedArtifacts: new Set(),
  hiddenColumns: new Set(),
  tableDensity: "comfortable",
  poll: null,
  noticePoll: null,
  commentAnchor: null,
  contextRequested: false,
  requestedEntryType: null,
  mounted: null,
  mountVersion: () => {},
  activityChecked: 0,
};
let toastTimer = null;
export const $ = (s) => document.querySelector(s),
  $$ = (s) => [...document.querySelectorAll(s)],
  make = (tag, text, cls) => {
    const el = document.createElement(tag);
    if (text !== undefined) el.textContent = text;
    if (cls) el.className = cls;
    return el;
  };
export const K = window.BottifactKnowledge;
export const anchorLabels = {
  exact: "fragmento conservado",
  moved: "posible cambio de ubicación",
  changed: "fragmento modificado",
  missing: "fragmento no localizado",
  ambiguous: "varias coincidencias",
};
export const labels = {
  private: "Privado",
  invited: "Acceso restringido",
  unlisted: "Con enlace",
  public: "Público",
  external: "Sitio anterior",
};
export function toast(text, action) {
  $("#toast").textContent = text;
  if (action?.href === '/?view=saved') {
    const link = document.createElement('a');
    link.href = action.href; link.textContent = 'Ver guardados';
    $("#toast").append(document.createTextNode(' '), link);
  }
  $("#toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("#toast").hidden = true), 6000);
}
export async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", ...options.headers },
  });
  let data;
  try {
    data = await response.json();
  } catch {
    throw Error("No pudimos contactar al portal. Intenta de nuevo.");
  }
  if (!response.ok) {
    const error = Error(
      typeof data.detail === "string"
        ? data.detail
        : "No se pudo completar la acción.",
    );
    error.status = response.status;
    throw error;
  }
  return data;
}
export const safe = (fn) => async (event) => {
  try {
    await fn(event);
  } catch (error) {
    toast(error.message);
  }
};
export async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
    toast("Copiado con el contexto de la revisión.");
  } catch {
    $("#copy-text").value = text;
    $("#text-dialog").showModal();
  }
}
export async function identity() {
  ({ user: state.user } = await api("/api/session"));
  const user = state.user;
  $("#admin-tab").hidden = !user?.admin;
  $("#all-tab").hidden = !user?.admin;
  $("#identity").textContent = user
    ? (user.email || user.name) +
      (user.admin ? " · administrador" : user.verified ? "" : " · invitado")
    : "Sin sesión";
  window.MargenPortalShell.updateIdentity(user);
  $("#logout").hidden = !user;
  $("#hide-reads").hidden = !user?.verified;
  $("#login").hidden = !!user?.verified;
  $("#publish").hidden = !user?.verified;
  if ($("#context-tools")) $("#context-tools").hidden = !user?.verified;
  $("#library-description").textContent = user?.verified
    ? "Solo documentos de tu cuenta. Los de otras personas están en Compartidos."
    : "Entra con tu correo para ver tus documentos privados y los que compartieron contigo.";
}
export const loginURL = () =>
  "/login?next=" + encodeURIComponent(location.pathname + location.search);
export function empty(title, text, login = false) {
  const box = make("div", undefined, "empty");
  box.append(make("h2", title), make("p", text));
  if (login) {
    const a = make("a", "Entrar con mi correo", "button");
    a.href = loginURL();
    box.append(a);
  }
  $("#results").append(box);
}
