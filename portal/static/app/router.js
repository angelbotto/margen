/* Pestañas del menú, búsqueda, marco del portal (sesión, tema, diálogos) y arranque. */
import { $, $$, K, api, copy, empty, identity, portal, safe, state, toast } from "./core.js?v=6ef2b07000cf";

let searchTimer = null;
export function init() {
  $$("[data-view]").forEach((button) =>
    button.addEventListener(
      "click",
      safe(async () => {
        state.advancedFilters = "";
        state.selectedArtifacts.clear();
        portal.renderBatch();
        state.view = button.dataset.view;
        document.body.dataset.view = state.view;
        history.replaceState(
          null,
          "",
          state.view === "mine"
            ? "/"
            : "/?view=" +
                state.view +
                (state.view === "work" &&
                new URLSearchParams(location.search).has("section")
                  ? "&section=" +
                    encodeURIComponent(
                      new URLSearchParams(location.search).get("section"),
                    )
                  : "") + (["themes", "components", "developers"].includes(state.view) && new URLSearchParams(location.search).has("item") ? "&item=" + encodeURIComponent(new URLSearchParams(location.search).get("item")) : "")
                + (state.view === "admin" ? ["section", "days"].filter((k) => new URLSearchParams(location.search).has(k)).map((k) => "&" + k + "=" + encodeURIComponent(new URLSearchParams(location.search).get(k))).join("") : ""),
        );
        $("#library .heading .eyebrow").textContent = state.view === "admin" ? "Operación del portal" : "Tu archivo de trabajo";
        $("#library-title").textContent = {
          themes: "Temas",
          components: "Componentes",
          developers: "Developers",
          brain: "Grafo de conocimiento",
          insights: "Visitas",
          work: "Mi trabajo",
          mine: "Mis artefactos",
          saved: "Guardados",
          all: "Todos los artefactos",
          shared: "Compartidos",
          inbox: "Conversaciones en contexto.",
          notifications: "Lo que necesita tu atención.",
          admin: "Administración",
          archived: "Archivo de artefactos.",
          public: "Biblioteca pública.",
          connections: "La misma cuenta, cualquier agente.",
        }[state.view];
        $("#library-description").textContent =
          {
            saved: "Tu lista privada para volver a leer. Cada documento conserva sus permisos.",
            mine: "Solo documentos de tu cuenta. Los de otras personas están en Compartidos.",
            all: "Vista de administración. Cada documento conserva su propietario y sus permisos.",
            shared: "Documentos que otras personas comparten contigo o con los dominios de tu cuenta.",
            themes: "Una voz visual para cada documento.",
            components: "Piezas listas para construir tu próximo artefacto.",
            developers: "Herramientas, documentación y una comunidad que construye contigo.",
            admin: "Publicaciones, identidades y continuidad del servicio.",
            brain: "Una memoria de ideas, fuentes y decisiones.",
            insights: "Entiende qué se lee cuando compartes tu trabajo.",
            work: "Revisa evidencia, retoma sesiones y decide el siguiente paso.",
          }[state.view] ||
          "Documentos, decisiones y conversaciones en un mismo lugar.";
        clearTimeout(searchTimer);
        $$("[data-view]").forEach(
          (b) => (
            b.classList.toggle("active", b === button),
            b.setAttribute("aria-current", b === button ? "page" : "false")
          ),
        );
        $("#copy-tools").hidden = state.view !== "inbox" || !state.user?.verified;
        $("#search").value = "";
        $("#search").placeholder =
          state.view === "inbox"
            ? "Buscar en comentarios y contexto…"
            : "Buscar en títulos y contenido…";
        $("#search").closest("label").hidden = [
          "connections",
          "notifications",
          "admin",
        ].includes(state.view);
        $("#review-filters").hidden = state.view !== "inbox";
        $("#library-filters").hidden = true;
        $("#toggle-filters").hidden = [
          "inbox",
          "connections",
          "notifications",
          "admin",
        ].includes(state.view);
        $("#browse-bar").hidden = $("#toggle-filters").hidden;
        $("#toggle-filters").setAttribute("aria-expanded", "false");
        $("#overview").hidden = state.view !== "mine";
        $("#legacy-note").hidden = true;
        $("#space-filter").value = "";
        $("#access-filter").value = "";
        $("#collection-filter").value = "";
        $("#tag-filter").value = "";
        $("#category-filter").value = "";
        $("#agent-filter").value = "";
        $("#pending-filter").value = "";
        portal.closePeek();
        await portal.load();
      }),
    ),
  );
  $("#search").addEventListener("input", () => {
    clearTimeout(searchTimer);
    if (state.view === "inbox") {
      portal.renderList();
      return;
    }
    if ($("#search").value.trim() && $("#sort-order").value === "recent") {
      $("#sort-order").value = "relevance";
      $("#sort-direction").value = "";
    } else if (
      !$("#search").value.trim() &&
      $("#sort-order").value === "relevance"
    )
      $("#sort-order").value = "recent";
    searchTimer = setTimeout(
      () => portal.load().catch((error) => toast(error.message)),
      250,
    );
  });
  for (const id of ["review-kind", "review-state"])
    $("#" + id).addEventListener("change", portal.renderList);
  $$("[data-copy]").forEach((b) =>
    b.addEventListener(
      "click",
      safe(async () =>
        copy((await api("/api/review/export?scope=" + b.dataset.copy)).text),
      ),
    ),
  );
  $("#view-controls").append($(".view-switch"));
  $("#search-icon").append(K.icon("search"));
  const decorate = window.BottifactUI?.decorate;
  document
    .querySelectorAll("button[data-close],#close-peek")
    .forEach((b) => decorate?.(b, "close", true));
  for (const [selector, icon, only] of [
    ["#theme", "appearance", false],
    ["#publish", "plus", false],
    ["#toggle-filters", "filter", false],
    ["#logout", "logout", false],
  ])
    decorate?.($(selector), icon, only);
  for (const [name, icon] of Object.entries({
    brain: "graph",
    insights: "chart",
    work: "note",
    mine: "folder",
    saved: "bookmark",
    shared: "share",
    inbox: "comment",
    public: "globe",
    notifications: "bell",
    archived: "archive",
    admin: "key",
    all: "columns",
    connections: "link",
    themes: "appearance",
    components: "cards",
    developers: "agent",
  }))
    decorate?.($('[data-view="' + name + '"]'), icon);
  $("#toggle-filters").addEventListener("click", () => {
    const hidden = !$("#library-filters").hidden;
    $("#library-filters").hidden = hidden;
    $("#toggle-filters").setAttribute("aria-expanded", String(!hidden));
  });
  window.MargenSidebar.init($(".tabs"));
}
export function initShell() {
  $("#logout").addEventListener(
    "click",
    safe(async () => {
      await api("/api/logout", { method: "POST", body: "{}" });
      location.assign("/login");
    }),
  );
  $$("[data-close]").forEach((b) =>
    b.addEventListener("click", () => b.closest("dialog").close()),
  );
  // «Ocultar mis lecturas» se consulta al abrir el menú de la cuenta, no en cada carga.
  const hideReads = $("#hide-reads");
  let privacy = null;
  $("#profile-trigger").addEventListener("click", () => {
    if (hideReads.hidden || privacy) return;
    privacy = api("/api/me/privacy")
      .then((r) => hideReads.setAttribute("aria-checked", String(r.hide_reads)))
      .catch(() => (privacy = null));
  });
  hideReads.addEventListener(
    "click",
    safe(async () => {
      const next = hideReads.getAttribute("aria-checked") !== "true";
      hideReads.disabled = true;
      try {
        await api("/api/me/privacy", { method: "PUT", body: JSON.stringify({ hide_reads: next }) });
        hideReads.setAttribute("aria-checked", String(next));
        toast(next ? "Tus lecturas se verán como anónimas." : "Tus lecturas vuelven a mostrar tu nombre.");
      } finally {
        hideReads.disabled = false;
      }
    }),
  );
  $("#select-copy").addEventListener("click", () => {
    $("#copy-text").focus();
    $("#copy-text").select();
  });
  $("#theme").addEventListener("click", () => {
    const dark = !document.documentElement.hasAttribute("data-dark");
    document.documentElement.toggleAttribute("data-dark", dark);
    try {
      localStorage.setItem("bottifact-portal-dark", String(dark));
    } catch {}
  });
  try {
    document.documentElement.toggleAttribute(
      "data-dark",
      localStorage.getItem("bottifact-portal-dark") === "true" ||
        (!localStorage.getItem("bottifact-portal-dark") &&
          matchMedia("(prefers-color-scheme:dark)").matches),
    );
  } catch {}
}
export function boot() {
  Promise.all([
    identity(),
    api("/api/auth/options").then((options) => (state.authOptions = options)),
  ])
    .then(() => {
      const match = location.pathname.match(/^\/a\/([a-f0-9]{32})$/);
      if (!match && !state.user?.verified && !["themes", "components", "developers"].includes(new URLSearchParams(location.search).get("view"))) {
        location.replace("/login");
        return;
      }
      if (match) return portal.reader(match[1]);
      portal.noticeBadge().catch(() => {});
      state.noticePoll = setInterval(() => {
        if (!document.hidden) portal.noticeBadge().catch(() => {});
      }, 60000);
      const requested = new URLSearchParams(location.search).get("view"),
        tab = $$("[data-view]").find(
          (b) => b.dataset.view === requested && !b.hidden,
        );
      if (tab) {
        tab.click();
        return;
      }
      portal.restoreBrowse();
      return portal.load();
    })
    .catch((error) => {
      toast(error.message);
      empty(
        "No pudimos abrir la biblioteca.",
        "Recarga la página para volver a intentar.",
      );
    });
}
