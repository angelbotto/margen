/* Biblioteca: tarjetas, tabla, grafo, vista previa, facetas y carga paginada. */
import { $, K, api, empty, labels, make, portal, safe, state, toast } from "./core.js?v=869e9463bb0d";

try {
  const saved = localStorage.getItem("bottifact-library-layout");
  if (["grid", "list", "table"].includes(saved)) state.layout = saved;
} catch {}
let items = [],
  nextCursor = null,
  total = 0,
  loading = false,
  requestNumber = 0,
  listController = null;
let graphInstance = null;
let graphData = null,
  graphController = null,
  peekNumber = 0,
  lastPeekTrigger = null;
const previews = new ResizeObserver((entries) => {
  for (const e of entries)
    e.target.style.setProperty("--preview-scale", e.contentRect.width / 1000);
});
const covers = window.MargenPreviews.create({limit: 8});
const more = new IntersectionObserver(
  (entries) => {
    if (
      entries.some((e) => e.isIntersecting) &&
      nextCursor &&
      !loading &&
      state.layout !== "graph" &&
      state.layout !== "table"
    )
      load(true).catch((error) => toast(error.message));
  },
  { rootMargin: "400px" },
);
export function init() {
  more.observe($("#feed-end"));
  $("#load-more").addEventListener("click", () =>
    load(true).catch((error) => toast(error.message)),
  );
  $("#close-peek").addEventListener("click", closePeek);
}
// ---- 
// The version in the URL makes a new publication skip the browser's cached thumbnail.
function previewSrc(a) {
  return "/api/artifacts/" + a.id + "/preview" + (a.current_version ? "?v=" + encodeURIComponent(a.current_version) : "");
}
function cover(a) {
  const cover = make("button", undefined, "artifact-preview");
  cover.type = "button";
  cover.setAttribute("aria-label", "Vista previa de " + a.title);
  cover.dataset.src = previewSrc(a);
  cover.dataset.title = a.title;
  cover.append(
    make("span", a.title, "preview-fallback"),
    make("span", "Vista previa", "preview-open"),
  );
  cover.addEventListener("click", () => peek(a));
  previews.observe(cover);
  covers.observe(cover);
  return cover;
}
function renderCard(a) {
  const card = make("article", undefined, "card");
  card.dataset.artifact = a.id;
  if (!a.external) card.append(cover(a));
  const body = make("div", undefined, "card-body"),
    meta = make("div", undefined, "card-meta");
  meta.append(
    make("span", a.space),
    make("span", a.archived ? "Archivado" : labels[a.visibility]),
  );
  const heading = make("h2"),
    link = make("a", a.title);
  link.href = a.external ? a.url : "/a/" + a.id;
  heading.append(link);
  body.append(meta, heading);
  if (a.owner !== state.user?.id) body.append(make("p", "Propietario: " + (a.owner_email || a.owner_name || "Otra cuenta"), "meta"));
  const description = a.excerpt || a.description;
  if (description) {
    const p = make("p", undefined, "search-excerpt");
    highlight(p, description);
    body.append(p);
  }
  const chips = make("div", undefined, "chips");
  chips.append(make("span", a.category || "Sin clasificar", "chip category"));
  for (const tag of [
    ...new Set([...(a.tags || []), ...(a.auto_tags || [])]),
  ].slice(0, 3)) {
    const b = make("button", tag, "chip");
    b.title =
      ((a.auto_tags || []).includes(tag) && !(a.tags || []).includes(tag)
        ? "Etiqueta automática. "
        : "") +
      "Filtrar por " +
      tag;
    b.addEventListener("click", () => {
      $("#tag-filter").value = tag;
      load().catch((e) => toast(e.message));
    });
    chips.append(b);
  }
  body.append(chips);
  const bottom = make("div", undefined, "bottom");
  bottom.append(
    make(
      "span",
      new Date(a.updated * 1000).toLocaleDateString("es", {
        day: "numeric",
        month: "short",
      }),
    ),
    make(
      "span",
      a.open_comments
        ? a.open_comments + " pendientes"
        : (a.reading_minutes || 1) + " min de lectura",
    ),
  );
  if (a.drafts)
    bottom.append(
      make(
        "span",
        a.drafts + " borrador" + (a.drafts === 1 ? "" : "es"),
        "draft-dot",
      ),
    );
  const detail = make("button", undefined, "card-edit");
  detail.append(K.icon("peek"));
  detail.title = "Vista previa y contexto";
  detail.setAttribute("aria-label", "Vista previa y contexto de " + a.title);
  detail.addEventListener("click", () => peek(a));
  bottom.append(detail);
  body.append(bottom);
  card.append(body);
  $("#results").append(card);
}
function highlight(root, text) {
  const query = $("#search").value.trim();
  if (!query) {
    root.textContent = text;
    return;
  }
  const terms = query
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 16)
    .map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const re = new RegExp("(" + terms.join("|") + ")", "gi");
  let last = 0;
  for (const m of text.matchAll(re)) {
    root.append(
      document.createTextNode(text.slice(last, m.index)),
      make("mark", m[0]),
    );
    last = m.index + m[0].length;
  }
  root.append(document.createTextNode(text.slice(last)));
}
try {
  const saved = JSON.parse(
    localStorage.getItem("bottifact-table-settings") || "{}",
  );
  for (const name of saved.hidden || []) state.hiddenColumns.add(name);
  state.tableDensity = saved.density === "compact" ? "compact" : "comfortable";
} catch {}
const columns = [
  ["Documento", "title"],
  ["Categoría", "category"],
  ["Empresa / espacio", "space"],
  ["Origen", "agent"],
  ["Actualizado", "recent"],
  ["Pendientes", "comments"],
  ["Acciones", null],
];
function applyTablePreferences() {
  const table = $(".artifact-table");
  if (!table) return;
  table.dataset.density = state.tableDensity;
  for (const row of table.rows)
    [...row.cells].forEach(
      (cell, i) =>
        (cell.hidden = i > 0 && i < 6 && state.hiddenColumns.has(columns[i][0])),
    );
}
function renderBatch() {
  let bar = $("#batch-actions");
  if (!bar) {
    bar = make("div", undefined, "context-actions");
    bar.id = "batch-actions";
    $("#results").before(bar);
  }
  bar.replaceChildren();
  bar.hidden = !state.selectedArtifacts.size;
  if (!state.selectedArtifacts.size) return;
  bar.append(
    make("span", state.selectedArtifacts.size + " registros seleccionados por ID"),
  );
  const value = make("input");
  value.placeholder = "Etiqueta o colección";
  value.setAttribute("aria-label", "Etiqueta o colección del lote");
  bar.append(value);
  for (const [action, label] of [
    ["tag", "Añadir etiqueta"],
    ["collection", "Añadir a colección"],
    ["archive", "Archivar"],
    ["restore", "Restaurar"],
  ]) {
    const b = make("button", label);
    b.onclick = safe(async () => {
      const r = await api("/api/context/batch", {
        method: "POST",
        body: JSON.stringify({
          artifacts: [...state.selectedArtifacts],
          action,
          value: value.value,
        }),
      });
      state.selectedArtifacts.clear();
      renderBatch();
      toast(r.updated + " artefactos actualizados");
      await load();
    });
    bar.append(b);
  }
  const clear = make("button", "Limpiar selección");
  clear.onclick = () => {
    state.selectedArtifacts.clear();
    renderBatch();
    renderList();
  };
  bar.append(clear);
}
function renderTable(added = null) {
  renderBatch();
  const existing = added && $(".artifact-table tbody");
  const wrap = make("div", undefined, "table-scroll");
  wrap.tabIndex = 0;
  wrap.setAttribute("role", "region");
  wrap.setAttribute(
    "aria-label",
    "Tabla de artefactos, desplazamiento horizontal",
  );
  const table = make("table", undefined, "artifact-table"),
    head = make("thead"),
    tr = make("tr");
  for (const [label, sort] of columns) {
    const th = make("th");
    th.scope = "col";
    if (sort) {
      const b = make("button", label),
        active = $("#sort-order").value === sort,
        dir =
          $("#sort-direction").value ||
          (["recent", "comments"].includes(sort) ? "desc" : "asc");
      if (active) {
        const indicator = make("span", undefined, "sort-indicator");
        indicator.append(window.BottifactUI.icon(dir === "asc" ? "chevron-up" : "chevron-down"));
        b.append(indicator);
      }
      b.setAttribute("aria-label", "Ordenar por " + label);
      b.addEventListener("click", () => {
        $("#sort-direction").value = active
          ? dir === "asc"
            ? "desc"
            : "asc"
          : ["recent", "comments"].includes(sort)
            ? "desc"
            : "asc";
        $("#sort-order").value = sort;
        $("#sort-order").dispatchEvent(new Event("change"));
      });
      th.append(b);
      th.setAttribute(
        "aria-sort",
        active ? (dir === "asc" ? "ascending" : "descending") : "none",
      );
    } else th.textContent = label;
    tr.append(th);
  }
  head.append(tr);
  table.append(head);
  const tbody = make("tbody");
  for (const a of added || items) {
    const row = make("tr"),
      doc = make("td"),
      title = make("div"),
      link = make("a", a.title);
    if (a.owner === state.user?.id && !a.external) {
      const check = make("input");
      check.type = "checkbox";
      check.checked = state.selectedArtifacts.has(a.id);
      check.setAttribute("aria-label", "Seleccionar " + a.title);
      check.onchange = () => {
        check.checked
          ? state.selectedArtifacts.add(a.id)
          : state.selectedArtifacts.delete(a.id);
        renderBatch();
      };
      doc.append(check);
    }
    link.href = a.external ? a.url : "/a/" + a.id;
    title.append(
      link,
      make(
        "small",
        labels[a.visibility] +
          (a.drafts ? " · " + a.drafts + " borradores" : ""),
      ),
    );
    if (!a.external) doc.append(cover(a));
    if (a.owner !== state.user?.id) title.append(make("small", "Propietario: " + (a.owner_email || a.owner_name || "Otra cuenta")));
    doc.append(title);
    row.append(
      doc,
      make("td", a.category || "Sin clasificar"),
      make("td", a.space),
      make(
        "td",
        [a.source?.agent, a.source?.device].filter(Boolean).join(" · ") ||
          "Sin registrar",
      ),
      make("td", new Date(a.updated * 1000).toLocaleDateString("es")),
      make("td", String(a.open_comments)),
    );
    const action = make("td"),
      b = make("button", undefined, "card-edit");
    b.append(K.icon("peek"));
    b.setAttribute("aria-label", "Vista previa de " + a.title);
    b.addEventListener("click", () => peek(a));
    action.append(b);
    row.append(action);
    tbody.append(row);
  }
  if (existing) { existing.append(...tbody.children); applyTablePreferences(); return; }
  table.append(tbody);
  wrap.append(table);
  wrap.addEventListener("scroll", () => {
    if (
      wrap.scrollTop + wrap.clientHeight >= wrap.scrollHeight - 250 &&
      nextCursor &&
      !loading
    )
      load(true).catch((e) => toast(e.message));
  });
  $("#results").append(wrap);
  applyTablePreferences();
}
function queryParams() {
  return new URLSearchParams({
    filters: state.advancedFilters,
    view: state.view,
    q: $("#search").value,
    space: $("#space-filter").value,
    access: $("#access-filter").value,
    sort: $("#sort-order").value,
    collection: $("#collection-filter").value,
    tag: $("#tag-filter").value,
    category: $("#category-filter").value,
    direction: $("#sort-direction").value,
    agent: $("#agent-filter").value,
    review: $("#pending-filter").value,
  });
}
async function renderGraph() {
  graphController?.abort();
  graphController = new AbortController();
  const root = $("#results");
  root.className = "graph";
  root.append(make("p", "Conectando tus ideas…", "loading-line"));
  const params = queryParams();
  params.set("graph", "1");
  try {
    const data = await api("/api/artifacts?" + params, {
      signal: graphController.signal,
    });
    if (state.layout !== "graph") return;
    graphData = data;
    root.replaceChildren();
    let saved = {};
    if (state.user?.verified) {
      const views = await api("/api/context/views");
      saved =
        views.items.find(
          (v) => v.kind === "graph" && v.name === "Mapa personal",
        )?.body.positions || {};
    }
    if (state.layout !== "graph") return;
    graphInstance = K.graph(root, data, peek, {
      positions: saved,
      related: (aid) => portal.contextWorkbench.related(aid),
      save: (positions) =>
        api("/api/context/views/graph-" + state.user.id, {
          method: "PUT",
          body: JSON.stringify({
            kind: "graph",
            name: "Mapa personal",
            body: { positions, items: [] },
          }),
        }),
    });
  } catch (e) {
    if (e.name !== "AbortError") {
      root.replaceChildren(make("p", e.message));
    }
  }
}
async function peek(a) {
  if (a.external) {
    location.assign(a.url);
    return;
  }
  lastPeekTrigger = document.activeElement;
  const n = ++peekNumber,
    panel = $("#artifact-peek"),
    body = $("#peek-content");
  panel.hidden = false;
  document.body.classList.add("peeking");
  body.replaceChildren(make("p", "Cargando documento…"));
  $("#close-peek").focus();
  try {
    const detail = await api("/api/artifacts/" + a.id);
    if (n !== peekNumber) return;
    body.replaceChildren();
    const frame = make("iframe");
    frame.title = "Vista previa de " + detail.title;
    frame.setAttribute("sandbox", "");
    frame.src = previewSrc(a);
    const visual = make("div", undefined, "peek-visual");
    visual.append(frame);
    body.append(
      visual,
      make("p", detail.space + " / " + detail.category, "eyebrow"),
      make("h2", detail.title),
    );
    const actions = make("div", undefined, "peek-actions"),
      open = make("a", "Abrir artefacto", "primary button");
    open.href = "/a/" + detail.id;
    actions.append(open);
    if (state.user?.id === detail.owner) {
      for (const [label, fn] of [
        ["Organizar", () => portal.organization(detail)],
        ["Renombrar", () => portal.rename(detail)],
        ["Compartir", () => portal.openShare(detail.id)],
      ]) {
        const b = make("button", label);
        b.addEventListener("click", safe(fn));
        actions.append(b);
      }
    }
    const contextButton = make("button", "Referencias y conexiones");
    contextButton.addEventListener(
      "click",
      safe(() => portal.contextWorkbench.related(detail.id)),
    );
    actions.append(contextButton);
    body.append(actions);
    const chips = make("div", undefined, "chips");
    for (const t of [
      ...(detail.collections || []),
      ...(detail.tags || []),
      ...(detail.auto_tags || []),
    ])
      chips.append(make("span", t, "chip"));
    body.append(chips);
    if (state.user?.id === detail.owner) {
      const source = make("section", undefined, "provenance");
      source.append(make("h3", "Retomar el trabajo"));
      const dl = make("dl");
      for (const [label, key] of [
        ["Agente", "agent"],
        ["Sesión", "session"],
        ["Dispositivo", "device"],
      ])
        dl.append(
          make("dt", label),
          make("dd", detail.source?.[key] || "No registrado"),
        );
      source.append(dl);
      const copyButton = make("button", "Copiar contexto para IA");
      copyButton.addEventListener(
        "click",
        safe(() => portal.readerWorkspace.bundle(detail.id)),
      );
      source.append(copyButton);
      body.append(source);
    }
    const related = make("section", undefined, "peek-related");
    related.append(
      make("h3", "Ideas relacionadas"),
      make("p", "Buscando temas compartidos…", "muted"),
    );
    body.append(related);
    const params = new URLSearchParams({ view: "all", graph: "1" }),
      data = await api("/api/artifacts?" + params);
    if (n !== peekNumber) return;
    related.replaceChildren(make("h3", "Ideas relacionadas"));
    const edges = data.edges.filter(
      (e) => e.source === detail.id || e.target === detail.id,
    );
    for (const e of edges) {
      const other = data.nodes.find(
        (x) => x.id === (e.source === detail.id ? e.target : e.source),
      );
      const b = make("button", undefined, "atlas-related");
      b.append(
        make("strong", other.title),
        make("span", e.reasons.join(" · ")),
      );
      b.addEventListener("click", () => peek(other));
      related.append(b);
    }
    if (!edges.length)
      related.append(
        make(
          "p",
          data.truncated
            ? "No hay relaciones en los 120 documentos más recientes. Usa el mapa y sus filtros para ampliar la exploración."
            : "Todavía no hay etiquetas o colecciones compartidas.",
          "muted",
        ),
      );
  } catch (e) {
    if (n === peekNumber) body.replaceChildren(make("p", e.message));
  }
}
function closePeek() {
  peekNumber++;
  $("#artifact-peek").hidden = true;
  $("#peek-content").replaceChildren();
  document.body.classList.remove("peeking");
  lastPeekTrigger?.focus();
}
function feedStatus() {
  const shown = items.length;
  const inbox = state.view === "inbox",
    noun = inbox ? " hilos" : " artefactos";
  $("#feed-end").hidden = inbox
    ? !nextCursor
    : ["connections", "notifications", "admin"].includes(state.view) ||
      state.layout === "graph" ||
      !total;
  $("#feed-status").textContent = loading
    ? "Cargando" + noun + "…"
    : nextCursor
      ? shown + " de " + total + noun
      : "Has visto los " + total + noun;
  $("#load-more").hidden = !nextCursor;
  $("#load-more").disabled = loading;
}
function renderList() {
  const root = $("#results");
  graphController?.abort();
  graphInstance?.destroy();
  graphInstance = null;
  $("#table-preferences").hidden =
    state.layout !== "table" ||
    ["inbox", "connections", "notifications", "admin"].includes(state.view);
  previews.disconnect();
  covers.disconnect();
  root.replaceChildren();
  root.className = "";
  $("#feed-end").hidden = true;
  if (state.view === "connections") return portal.renderConnections();
  if (state.view === "admin") return portal.renderAdmin();
  if (state.view === "notifications") return portal.renderNotifications();
  const filtered =
    state.view === "inbox"
      ? items.filter(
          (item) =>
            JSON.stringify(item)
              .toLocaleLowerCase()
              .includes($("#search").value.toLocaleLowerCase()) &&
            (!$("#review-kind").value ||
              (item.thread.entry_type || "comment") ===
                $("#review-kind").value) &&
            (!$("#review-state").value ||
              ($("#review-state").value === "unread"
                ? item.unread
                : $("#review-state").value === "open"
                  ? !item.thread.resolved
                  : item.thread.resolved)),
        )
      : items;
  $("#count").textContent =
    (state.view === "inbox" ? filtered.length : total) +
    " " +
    (state.view === "inbox" ? "hilos" : "artefactos");
  if (!filtered.length) {
    if (!state.user?.verified && state.view !== "public")
      empty(
        "Tu biblioteca empieza aquí.",
        "Entra con tu correo para encontrar tus artefactos, los que compartieron contigo y sus comentarios.",
        true,
      );
    else
      empty(
        state.view === "inbox"
          ? "La conversación está al día."
          : state.view === "shared" ? "Todavía no hay documentos compartidos contigo." : "No encontramos artefactos.",
        $("#search").value
          ? "Prueba otras palabras o ajusta los filtros."
          : state.view === "inbox"
            ? "Las revisiones aparecerán aquí, con su contexto."
            : state.view === "shared"
              ? "Aparecerán aquí cuando alguien autorice uno de los correos o dominios de tu cuenta. Recibir un enlace por sí solo no concede acceso."
              : "Publica tu primer documento para empezar.",
      );
    if (state.view === "inbox") feedStatus();
    return;
  }
  if (state.view === "inbox") {
    filtered.forEach(portal.renderThread);
    feedStatus();
    return;
  }
  root.className = state.layout;
  for (const name of ["grid", "list", "table", "graph"])
    $("#" + name + "-view").setAttribute(
      "aria-pressed",
      String(name === state.layout),
    );
  if (state.layout === "graph") {
    renderGraph();
    return;
  }
  if (state.layout === "table") renderTable();
  else filtered.forEach(renderCard);
  feedStatus();
}
// Developers, themes and components load their own assets the first time one of those views opens.
let developersAssets = null;
function developers() {
  if (window.MargenDevelopers) return Promise.resolve();
  developersAssets ||= Promise.all([...$("#developers-assets").content.children].map((node) => new Promise((resolve, reject) => {
    const asset = document.createElement(node.localName);
    for (const { name, value } of node.attributes) asset.setAttribute(name, value);
    if (asset.localName === "script") asset.async = false;
    asset.onload = resolve;
    asset.onerror = () => { developersAssets = null; reject(Error("No se pudo cargar esta sección.")); };
    document.head.append(asset);
  })));
  return developersAssets;
}
async function load(append = false) {
  window.MargenDevelopers?.destroy();
  if (state.view === "saved") {
    listController?.abort(); graphController?.abort(); graphInstance?.destroy();
    requestNumber++; nextCursor = null;
    previews.disconnect(); covers.disconnect(); portal.workspace.destroy();
    for (const id of ["feed-end", "table-preferences", "context-tools", "browse-bar", "library-filters", "overview"])
      $("#" + id).hidden = true;
    $(".tools").hidden = true;
    const panel = make("div", undefined, "reader-saved-panel");
    $("#results").className = "workspace-view";
    $("#results").replaceChildren(panel);
    $("#results").removeAttribute("aria-busy");
    return window.MargenReaderActions.renderSaved(panel);
  }
  if (["settings", "connections"].includes(state.view)) {
    listController?.abort(); graphController?.abort(); graphInstance?.destroy();
    requestNumber++; nextCursor = null;
    previews.disconnect(); covers.disconnect(); portal.workspace.destroy();
    for (const id of ["feed-end", "table-preferences", "context-tools", "browse-bar", "library-filters", "overview"])
      $("#" + id).hidden = true;
    $(".tools").hidden = true;
    $("#results").removeAttribute("aria-busy");
    return portal.renderSettings(state.view === "connections" ? "agentes" : null);
  }
  if (["themes", "components", "developers"].includes(state.view)) {
    listController?.abort(); graphController?.abort(); graphInstance?.destroy();
    previews.disconnect(); covers.disconnect(); portal.workspace.destroy();
    for (const id of ["feed-end", "table-preferences", "context-tools", "browse-bar", "library-filters", "overview"])
      $("#" + id).hidden = true;
    $(".tools").hidden = true;
    $("#results").removeAttribute("aria-busy");
    await developers();
    return window.MargenDevelopers.render({root: $("#results"), api, user: state.user, section: state.view});
  }
  if (["brain", "insights", "work"].includes(state.view)) {
    listController?.abort();
    graphController?.abort();
    graphInstance?.destroy();
    previews.disconnect();
    covers.disconnect();
    for (const id of [
      "feed-end",
      "table-preferences",
      "context-tools",
      "browse-bar",
      "library-filters",
      "overview",
    ])
      $("#" + id).hidden = true;
    $(".tools").hidden = true;
    return portal.workspace.render($("#results"), state.view);
  }
  portal.workspace.destroy();
  $(".tools").hidden = false;
  $("#context-tools").hidden =
    !state.user?.verified ||
    ["admin", "connections", "notifications"].includes(state.view);
  const tableScroll = append ? $(".table-scroll")?.scrollTop || 0 : 0;
  if (["connections", "notifications", "admin"].includes(state.view)) {
    listController?.abort();
    return renderList();
  }
  if (append && (!nextCursor || loading)) return;
  if (!append) {
    listController?.abort();
    listController = new AbortController();
    requestNumber++;
    nextCursor = null;
  }
  const number = requestNumber;
  loading = true;
  feedStatus();
  $("#results").setAttribute("aria-busy", "true");
  try {
    if (state.view === "inbox") {
      const params = new URLSearchParams({ limit: "50" });
      if (append) params.set("cursor", nextCursor);
      const data = state.user?.verified
        ? await api("/api/inbox?" + params, { signal: listController.signal })
        : { items: [], total: 0, open: 0, next_cursor: null };
      if (number !== requestNumber) return;
      const key = (i) => i.artifact + ":" + i.thread.thread,
        seen = new Set(append ? items.map(key) : []);
      items = append ? [...items, ...data.items.filter((i) => !seen.has(key(i)))] : data.items;
      nextCursor = data.next_cursor;
      total = data.total;
      $("#inbox-count").textContent = data.open || "";
      renderList();
      return;
    }
    const params = queryParams();
    params.set("limit", "12");
    if (append) params.set("cursor", nextCursor);
    const data = await api("/api/artifacts?" + params, {
      signal: listController.signal,
    });
    if (number !== requestNumber) return;
    const ids = new Set(items.map((a) => a.id)),
      added = append
        ? data.artifacts.filter((a) => !ids.has(a.id))
        : data.artifacts;
    items = append ? [...items, ...added] : added;
    nextCursor = data.next_cursor;
    total = data.total;
    $("#overview").hidden = true;
    $("#legacy-note").hidden = true;
    if (state.view === "mine") {
      const summary = data.summary;
      $("#total-artifacts").textContent = summary.total;
      $("#total-pending").textContent = summary.open_comments;
      $("#inbox-count").textContent = summary.open_comments || "";
      $("#total-shared").textContent = summary.shared;
      if (!append) portal.attention?.(summary);
      if (!append)
        api("/api/creator/analytics/summary?days=30")
          .then((d) => {
            $("#total-visits").textContent = Number(d.total).toLocaleString(
              "es",
            );
          })
          .catch(() => {
            $("#total-visits").textContent = "—";
          });
    }
    if (!append) {
    const filter = $("#space-filter"),
      selected = filter.value;
    filter.replaceChildren();
    const all = make("option", "Todos los espacios");
    all.value = "";
    filter.append(all);
    data.spaces.forEach((space) => {
      const option = make("option", space);
      option.value = space;
      filter.append(option);
    });
    filter.value = [...filter.options].some((o) => o.value === selected)
      ? selected
      : "";
    for (const [id, values] of [
      ["collection-filter", data.collections],
      ["tag-filter", data.tags],
      ["category-filter", data.categories],
      ["agent-filter", data.agents],
    ]) {
      const select = $("#" + id),
        value = select.value;
      select.replaceChildren(new Option("Todas", ""));
      for (const name of values || []) select.append(new Option(name, name));
      select.value = value;
    }
    updateBrowse();
    updateCompanies(data.spaces || []);
    updateCategories(data.categories || []);
    }
    if ((append && state.layout === "grid") || (append && state.layout === "list")) {
      added.forEach(renderCard);
      $("#count").textContent = total + " artefactos";
    } else if (append && state.layout === "table" && $(".artifact-table")) {
      renderTable(added);
      $("#count").textContent = total + " artefactos";
    } else {
      renderList();
      if (append && $(".table-scroll"))
        $(".table-scroll").scrollTop = tableScroll;
    }
  } catch (error) {
    if (error.name !== "AbortError") throw error;
  } finally {
    if (number === requestNumber) {
      loading = false;
      $("#results").setAttribute("aria-busy", "false");
      feedStatus();
    }
  }
}
function sidebarFacet(id, label, values, filter, open = false) {
  window.MargenSidebar.facets($(".tabs"), {
    id, label, values, selected: $(filter).value, open,
    onSelect(value) {
      // Los espacios son de Mis documentos: desde otra vista, abren Mis documentos ya filtrado.
      if (id === "company-nav" && !["mine", "archived"].includes(state.view)) {
        if (!value) return;
        state.pendingSpace = value;
        $('[data-view="mine"]').click();
        return;
      }
      $(filter).value = value;
      $(filter).dispatchEvent(new Event("change", { bubbles: true }));
    },
  });
}
function updateCompanies(spaces) {
  // Los espacios del menú son los de Mis documentos; las demás vistas no los cambian.
  if (!["mine", "archived"].includes(state.view) && $("#company-nav")) return;
  sidebarFacet("company-nav", "Espacios", spaces, "#space-filter", true);
}
function updateCategories(categories) {
  sidebarFacet("category-nav", "Categorías", categories, "#category-filter");
}
function restoreBrowse() {
  try {
    const saved = JSON.parse(
      sessionStorage.getItem("bottifact-browse:" + state.user.id) || "null",
    );
    if (!saved || saved.view !== "mine") return;
    $("#search").value = saved.q || "";
    for (const [key, id] of [
      ["space", "space-filter"],
      ["collection", "collection-filter"],
      ["tag", "tag-filter"],
      ["access", "access-filter"],
      ["sort", "sort-order"],
      ["category", "category-filter"],
      ["direction", "sort-direction"],
      ["agent", "agent-filter"],
      ["review", "pending-filter"],
    ]) {
      const select = $("#" + id);
      if (
        saved[key] &&
        ![...select.options].some((o) => o.value === saved[key])
      )
        select.append(new Option(saved[key], saved[key]));
      select.value = saved[key] || "";
    }
  } catch {}
}
function updateBrowse() {
  for (const select of $("#library-filters").querySelectorAll("select"))
    select.dispatchEvent(new Event("bottifact-sync"));
  const root = $("#active-filters");
  root.replaceChildren();
  try {
    sessionStorage.setItem(
      "bottifact-browse:" + state.user.id,
      JSON.stringify(Object.fromEntries(queryParams())),
    );
  } catch {}
  for (const id of [
    "category-filter",
    "space-filter",
    "collection-filter",
    "tag-filter",
    "access-filter",
    "agent-filter",
    "pending-filter",
  ]) {
    const select = $("#" + id);
    if (!select.value) continue;
    const b = make(
      "button",
      select.options[select.selectedIndex]?.text,
      "filter-chip",
    );
    b.append(window.BottifactUI.icon("close"));
    b.setAttribute("aria-label", "Quitar filtro " + select.value);
    b.addEventListener("click", () => {
      select.value = "";
      select.dispatchEvent(new Event("change"));
    });
    root.append(b);
  }
  if (!root.children.length)
    root.append(make("span", "Explorar artefactos", "muted"));
}
function saveTablePreferences() {
  try {
    localStorage.setItem(
      "bottifact-table-settings",
      JSON.stringify({ hidden: [...state.hiddenColumns], density: state.tableDensity }),
    );
  } catch {}
}
export function initFilters() {
  for (const id of [
    "space-filter",
    "access-filter",
    "sort-order",
    "collection-filter",
    "tag-filter",
    "category-filter",
    "sort-direction",
    "agent-filter",
    "pending-filter",
  ])
    $("#" + id).addEventListener(
      "change",
      safe(() => load()),
    );
  for (const name of ["grid", "list", "table", "graph"])
    $("#" + name + "-view").addEventListener("click", () => {
      if (name === "graph") {
        $('[data-view="brain"]').click();
        return;
      }
      state.layout = name;
      try {
        localStorage.setItem("bottifact-library-layout", name);
      } catch {}
      renderList();
    });
  document.addEventListener("keydown", (e) => {
    if (
      e.key === "Escape" &&
      !$("#artifact-peek").hidden &&
      !document.querySelector("dialog[open]")
    )
      closePeek();
  });

  window.BottifactLibraryControls.init($("#library-filters"));
  $("#clear-library-filters").addEventListener(
    "click",
    safe(async () => {
      for (const id of [
        "space-filter",
        "category-filter",
        "collection-filter",
        "tag-filter",
        "access-filter",
        "agent-filter",
        "pending-filter",
      ])
        $("#" + id).value = "";
      $("#search").value = "";
      $("#sort-order").value = "recent";
      $("#sort-direction").value = "";
      await load();
    }),
  );
  for (let i = 1; i < 6; i++) {
    const name = columns[i][0],
      label = make("label"),
      check = make("input");
    check.type = "checkbox";
    check.checked = !state.hiddenColumns.has(name);
    label.append(check, document.createTextNode(name));
    check.addEventListener("change", () => {
      check.checked ? state.hiddenColumns.delete(name) : state.hiddenColumns.add(name);
      saveTablePreferences();
      applyTablePreferences();
    });
    $("#table-columns").append(label);
  }
  $("#table-density").value = state.tableDensity;
  $("#table-density").addEventListener("change", () => {
    state.tableDensity = $("#table-density").value;
    saveTablePreferences();
    applyTablePreferences();
  });
}
export function teardown() {
  listController?.abort();
  graphController?.abort();
  covers.disconnect();
  previews.disconnect();
  more.disconnect();
}
Object.assign(portal, { load, renderList, renderBatch, peek, closePeek, queryParams, restoreBrowse });
