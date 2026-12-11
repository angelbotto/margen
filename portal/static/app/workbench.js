/* Mesa de trabajo: conecta los componentes de contexto, creador, espacio de trabajo, lector, medios y acciones. */
import { $, $$, api, copy, make, portal, safe, state, toast } from "./core.js?v=590ea2f2114c";
export function init() {
  const prepareContext = make("button", "Preparar contexto");
  prepareContext.addEventListener(
    "click",
    safe(() => readerWorkspace.bundle(null)),
  );
  $("#copy-tools").append(prepareContext);
  const contextWorkbench = window.BottifactContextWorkbench.create({
    api,
    user: () => state.user,
    current: () => state.current,
    peek: portal.peek,
    load: portal.load,
    params: () => {
      const p = portal.queryParams();
      p.set("_columns", JSON.stringify([...state.hiddenColumns]));
      p.set("_density", state.tableDensity);
      p.set("_layout", state.layout);
      return p;
    },
    bundle: (aid) => readerWorkspace.bundle(aid),
    applyParams: (p) => {
      if (p._columns) {
        try {
          const values = JSON.parse(p._columns);
          if (Array.isArray(values)) {
            state.hiddenColumns.clear();
            values
              .filter((v) => typeof v === "string")
              .forEach((v) => state.hiddenColumns.add(v));
          }
        } catch {}
      }
      if (["compact", "comfortable"].includes(p._density))
        state.tableDensity = p._density;
      if (["grid", "list", "table", "graph"].includes(p._layout))
        state.layout = p._layout;
      if (p.view && ["mine", "shared", "public", "archived"].includes(p.view)) {
        state.view = p.view;
        document.body.dataset.view = state.view;
        $$("[data-view]").forEach((b) => {
          b.classList.toggle("active", b.dataset.view === state.view);
          b.setAttribute(
            "aria-current",
            b.dataset.view === state.view ? "page" : "false",
          );
        });
      }
      state.advancedFilters = p.filters || "";
      for (const [key, id] of Object.entries({
        q: "search",
        space: "space-filter",
        access: "access-filter",
        sort: "sort-order",
        collection: "collection-filter",
        tag: "tag-filter",
        category: "category-filter",
        direction: "sort-direction",
        agent: "agent-filter",
        review: "pending-filter",
      }))
        if (p[key] !== undefined) $("#" + id).value = p[key];
      return portal.load();
    },
  });
  const creatorWorkspace = window.MargenCreator.create({
    api,
    copy,
    peek: portal.peek,
    bundle: (aid) => readerWorkspace.bundle(aid),
  });
  const workspace = window.MargenWorkspace.create({
    api,
    peek: portal.peek,
    copy,
    creator: creatorWorkspace,
    related: contextWorkbench.related,
    user: () => state.user,
  });
  const workbenchTools = make("div", undefined, "context-actions");
  workbenchTools.id = "context-tools";
  for (const [label, fn, icon] of [
    ["Condiciones", contextWorkbench.filters, "filter"],
    ["Mesas y vistas", contextWorkbench.views, "table"],
    ["Organizar conocimiento", contextWorkbench.entities, "graph"],
  ]) {
    const b = make("button", label);
    b.type = "button";
    b.addEventListener("click", safe(fn));
    window.BottifactUI?.decorate(b, icon);
    workbenchTools.append(b);
  }
  $("#results").before(workbenchTools);
  const readerWorkspace = window.BottifactReaderWorkspace.create({
    api,
    current: () => state.current,
    user: () => state.user,
    copy,
    related: contextWorkbench.related,
    search: contextWorkbench.search,
    share: portal.openShare,
    manage: () => $("#owner-panel").showPopover(),
    edit: () => $("#edit-document").click(),
    history: () => $("#history-document").click(),
    comment: (kind) => {
      state.requestedEntryType = kind;
      $("#comment-document").click();
    },
    refresh: () => { state.activityChecked = 0; return portal.refreshReview(); },
    resend: () => portal.resendReview(),
  });
  // Reproductores de YouTube/Instagram: el portal los monta en su propio diálogo, ligados al documento montado.
  const media = window.MargenMediaEmbeds.create({
    frame: () => $("#artifact-frame"),
    mounted: () => (state.current && state.mounted?.artifact === state.current.id ? state.mounted : null),
    origin: location.origin,
  });
  const readerActions = window.MargenReaderActions.create({
    frame: () => $("#artifact-frame"), dock: () => $("#reader-personal-actions"), toast,
  });
  addEventListener("pagehide", () => readerActions.reset());
  Object.assign(portal, { contextWorkbench, workspace, readerWorkspace, media, readerActions });
}
