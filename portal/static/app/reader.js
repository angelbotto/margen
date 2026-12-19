/* Lector del artefacto: montaje por versión, superficie del marco, sincronía de la revisión y canal con el documento. */
import { $, api, copy, labels, loginURL, make, portal, state, toast } from "./core.js?v=869e9463bb0d";
let activityPreview = null;
// Documents with their own design keep their whole viewport: their tools live in this strip above the frame,
// like the header of Claude's artifacts, so nothing of Margen ever covers their navigation or content.
const chromeKey = (aid) => "margen-reader-chrome:" + aid;
let strip = null,
  lastSurface = null;
function stripReview() {
  const review = state.review;
  const events = Array.isArray(review?.snapshot?.events) ? [...review.snapshot.events] : [];
  events.sort((a, b) => a.time - b.time || String(a.id).localeCompare(String(b.id)));
  const threads = new Map(events.filter((e) => e.kind === "create").map((e) => [e.thread, { resolved: false, deleted: false }]));
  for (const e of events) {
    const t = threads.get(e.thread);
    if (!t) continue;
    if (e.kind === "resolve") t.resolved = e.resolved;
    if (e.kind === "delete") t.deleted = true;
  }
  const live = [...threads.values()].filter((t) => !t.deleted);
  return { open: live.filter((t) => !t.resolved).length, resolved: live.filter((t) => t.resolved).length };
}
// The ⋯ menu gathers what «Gestionar artefacto» and the comment menu held; Compartir and Comentarios are buttons of their own.
function stripItems() {
  const review = state.review, reader = review?.reader || {}, counts = stripReview();
  const frame = () => $("#artifact-frame").contentWindow;
  const inDocument = (action) => () => frame()?.postMessage({ bottifact: 1, op: "review-action", name: action }, "*");
  const host = (action) => () => portal.readerWorkspace.handle("action", { name: action });
  const pins = !!state.pins;
  const stats = reader.activity;
  return [
    { label: "Añadir comentario", icon: "comment", title: "Tecla C · selecciona texto o señala un punto",
      disabled: !!review && !review.permissions?.comment && !!review.author, run: pins ? inDocument("comment") : host("comment") },
    { label: "Añadir nota personal", icon: "note", title: "Privada, sólo para ti", disabled: !!review && !review.verified,
      run: pins ? inDocument("note") : host("note") },
    pins && { label: "Siguiente comentario", icon: "arrow", title: "Tecla J · K vuelve al anterior", run: inDocument("next") },
    pins && counts.resolved && { label: "Mostrar u ocultar resueltos", icon: "review", run: inDocument("resolved") },
    pins && counts.open && { label: "Enviar pendientes a tu agente", icon: "copy", title: "Copia los pendientes para Claude, Codex o Hermes", run: inDocument("agent") },
    "separator",
    reader.manage && { label: "Versiones y datos del documento", icon: "clock", title: "Versiones, comparar, publicar, nombre, organizar y subir una revisión", run: host("manage") },
    reader.editing && { label: "Historial de cambios", icon: "clock", run: host("history") },
    !reader.manage && stats?.visible && { label: Number.isSafeInteger(stats?.views) ? `Actividad · ${stats.views.toLocaleString("es")} visitas` : "Actividad del documento", icon: "chart", run: host("activity") },
    { label: "Copiar contexto para tu agente", icon: "copy", title: "Selecciona hilos y copia un prompt con sus fuentes",
      disabled: !!review && !review.verified, run: host("bundle") },
    { label: "Copiar enlace", icon: "link", run: () => copy(location.origin + "/a/" + state.current.id) },
    { label: "Referencias y conexiones", icon: "graph", run: host("related") },
  ].filter(Boolean);
}
function closeStripMenu(restore = false) {
  const menu = $("#reader-strip .reader-strip-menu");
  if (!menu || menu.hidden) return;
  const opener = $("#reader-strip [aria-expanded=true]");
  menu.hidden = true;
  opener?.setAttribute("aria-expanded", "false");
  if (restore) opener?.focus();
}
function openStripMenu(button) {
  const menu = $("#reader-strip .reader-strip-menu");
  const name = button.dataset.stripMenu;
  if (!menu.hidden && button.getAttribute("aria-expanded") === "true") return closeStripMenu();
  closeStripMenu();
  menu.replaceChildren();
  menu.dataset.menu = name;
  menu.setAttribute("aria-label", "Más opciones");
  for (const item of stripItems()) {
    if (item === "separator") {
      const line = make("div", undefined, "reader-strip-sep");
      line.setAttribute("role", "separator");
      menu.append(line);
      continue;
    }
    const entry = make("button", undefined, "reader-strip-item");
    entry.type = "button";
    entry.setAttribute("role", "menuitem");
    entry.append(window.BottifactUI?.icon(item.icon) || "", make("span", item.label));
    if (item.title) entry.title = item.title;
    entry.disabled = !!item.disabled;
    entry.addEventListener("click", async () => {
      closeStripMenu();
      try { await item.run(); } catch (error) { toast(error.message || "No se completó la acción."); }
    });
    menu.append(entry);
  }
  const box = button.getBoundingClientRect();
  menu.hidden = false;
  const width = menu.offsetWidth;
  menu.style.left = Math.max(8, Math.min(innerWidth - width - 8, box.right - width)) + "px";
  button.setAttribute("aria-expanded", "true");
  menu.querySelector(".reader-strip-item:not(:disabled)")?.focus();
}
function setupStrip() {
  if (strip) return strip;
  const root = $("#reader-strip");
  root.addEventListener("click", (event) => {
    const button = event.target.closest("[data-strip-menu]");
    if (button) openStripMenu(button);
    const direct = event.target.closest(".reader-strip-edit,.reader-strip-share,.reader-strip-comments");
    if (!direct) return;
    closeStripMenu();
    const name = direct.matches(".reader-strip-edit") ? "edit" : direct.matches(".reader-strip-share") ? "share" : "comments";
    const run = name === "comments" && state.pins
      ? Promise.resolve($("#artifact-frame").contentWindow?.postMessage({ bottifact: 1, op: "review-action", name: "list" }, "*"))
      : portal.readerWorkspace.handle("action", { name: name === "comments" ? "review" : name });
    run.catch((error) => toast(error.message || "No se completó la acción."));
  });
  root.addEventListener("keydown", (event) => {
    const menu = root.querySelector(".reader-strip-menu");
    if (event.key === "Escape" && !menu.hidden) {
      event.preventDefault();
      closeStripMenu(true);
      return;
    }
    if (menu.hidden || !["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) return;
    const items = [...menu.querySelectorAll(".reader-strip-item:not(:disabled)")];
    if (!items.length) return;
    event.preventDefault();
    const at = items.indexOf(document.activeElement);
    const next = event.key === "Home" ? 0 : event.key === "End" ? items.length - 1
      : (at + (event.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
    items[next].focus();
  });
  document.addEventListener("pointerdown", (event) => {
    if (!root.contains(event.target)) closeStripMenu();
  });
  addEventListener("blur", () => closeStripMenu());
  addEventListener("resize", () => closeStripMenu());
  strip = root;
  return root;
}
function paintStrip() {
  if (!strip || strip.hidden) return;
  const { open } = stripReview();
  const count = strip.querySelector(".reader-strip-count"),
    comments = strip.querySelector(".reader-strip-comments");
  count.hidden = !open;
  count.textContent = open || "";
  strip.querySelector(".reader-strip-edit").hidden = !state.review?.reader?.editing;
  const label = open ? "Comentarios · " + open + (open === 1 ? " abierto" : " abiertos") : "Comentarios";
  comments.setAttribute("aria-label", label);
  comments.title = label;
  // Sin cuenta: se lee y se comenta; «Entrar» reemplaza a Compartir y el menú, que es de quien tiene cuenta.
  const account = !!state.user?.verified;
  strip.querySelector("[data-open-menu]").hidden = !account;
  strip.querySelector(".reader-strip-mark").hidden = account;
  strip.querySelector(".reader-strip-guest").hidden = !!state.user || state.current?.permissions?.manage;
  strip.querySelector(".reader-strip-share").hidden = !account;
  const login = strip.querySelector(".reader-strip-login");
  login.hidden = account;
  login.href = loginURL();
}
function hostChrome(on) {
  setupStrip();
  const reader = $("#reader"), dock = portal.readerActions.nodes.dock;
  reader.classList.toggle("reader-host-chrome", on);
  strip.hidden = !on;
  if (!on) closeStripMenu();
  $("#reader-strip-title").textContent = state.current?.title || "";
  const slot = on ? strip.querySelector(".reader-strip-actions") : $("#reader-personal-actions");
  if (dock.parentElement !== slot) slot.append(dock);
  try {
    if (on) localStorage.setItem(chromeKey(state.current.id), "host");
    else localStorage.removeItem(chromeKey(state.current.id));
  } catch {}
  stripSurface(lastSurface);
  paintStrip();
}
function stripSurface(color) {
  if (!strip) return;
  const dark = Array.isArray(color)
    ? color.map((c) => c / 255).map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
        .reduce((sum, c, i) => sum + c * [0.2126, 0.7152, 0.0722][i], 0) < 0.18
    : ($("#artifact-frame").dataset.surface || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")) === "dark";
  strip.dataset.mgUi = dark ? "dark" : "light";
}
let reviewLoading = null;
function refreshReview() {
  const loading = (reviewLoading = loadReview().finally(() => {
    if (reviewLoading === loading) reviewLoading = null;
  }));
  return loading;
}
// The account's preferences arrived after the snapshot: repost it with them, without asking the API again.
async function resendReview() {
  if (reviewLoading) await reviewLoading.catch(() => {});
  const data = state.review;
  if (!data || !state.current) return refreshReview();
  data.reader = { ...portal.readerWorkspace.settings(), activity: activityPreview };
  $("#artifact-frame").contentWindow?.postMessage({ bottifact: 1, op: "snapshot", data }, "*");
  return data;
}
async function loadReview() {
  if (!state.current) return;
  try {
    const data = await api("/api/artifacts/" + state.current.id + "/review");
    data.reader = portal.readerWorkspace.settings();
    if (Date.now() - state.activityChecked > 60000) {
      state.activityChecked = Date.now();
      try { activityPreview = await api("/api/artifacts/" + state.current.id + "/activity"); }
      catch { activityPreview = null; }
    }
    data.reader.activity = activityPreview;
    state.review = data;
    paintStrip();
    $("#artifact-frame").contentWindow.postMessage(
      { bottifact: 1, op: "snapshot", data },
      "*",
    );
    $("#review-status").textContent = data.permissions.review
      ? data.permissions.comment
        ? "Revisión compartida"
        : "Puedes leer la revisión."
      : "La conversación de revisión es privada.";
    return data;
  } catch (error) {
    if (error.status === 404 || error.status === 401) {
      $("#artifact-frame").src = "about:blank";
      clearInterval(state.poll);
    }
    $("#review-status").textContent =
      "No se pudo sincronizar: " + error.message;
    throw error;
  }
}
// Backs the frame with the document's surface; only an RGB triple is accepted, never CSS text.
// Surfaces are remembered per artifact version, and only the first report of each mount:
// it is the surface of that version's first paint.
// Keyed by the device's light or dark too: documents follow the system unless their author fixes the mode.
const surfaceKey = (aid, vid) =>
  "margen-reader-surface:" + aid + ":" + vid + (matchMedia("(prefers-color-scheme: dark)").matches ? ":dark" : ":light");
const publishedKey = (aid) => "margen-reader-published:" + aid;
const validSurface = (color) =>
  Array.isArray(color) &&
  color.length === 3 &&
  color.every((c) => Number.isInteger(c) && c >= 0 && c <= 255);
function readerSurface(color) {
  const frame = $("#artifact-frame");
  const valid = validSurface(color);
  portal.readerActions.surface(valid ? color : null);
  lastSurface = valid ? color : null;
  stripSurface(lastSurface);
  if (valid)
    frame.style.setProperty("--reader-surface", "rgb(" + color.join(",") + ")");
  else frame.style.removeProperty("--reader-surface");
  return valid;
}
function rememberSurface({ artifact, version }, color) {
  try {
    if (color) localStorage.setItem(surfaceKey(artifact, version), JSON.stringify(color));
    else localStorage.removeItem(surfaceKey(artifact, version));
  } catch {}
}
// Before a version reports, back it with its own declared mode and its own remembered surface,
// never with the previous version's. `appearance` undefined means not known yet (before the API).
function backVersion(aid, vid, appearance) {
  const frame = $("#artifact-frame");
  const declared = appearance?.mode;
  const mode = declared === "system"
    ? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")
    : declared;
  if (mode === "light" || mode === "dark") frame.dataset.surface = mode;
  else delete frame.dataset.surface;
  let remembered = null;
  try { if (vid) remembered = JSON.parse(localStorage.getItem(surfaceKey(aid, vid))); } catch {}
  readerSurface(remembered);
}
async function reader(aid) {
  document.body.classList.add("reading");
  let guess = new URLSearchParams(location.search).get("version");
  try { guess ||= localStorage.getItem(publishedKey(aid)); } catch {}
  backVersion(aid, guess);
  $("#library").hidden = true;
  $("#reader").hidden = false;
  try {
    state.current = await api("/api/artifacts/" + aid);
  } catch (error) {
    document.title = "Acceso al documento · Margen";
    $("#reader").replaceChildren(window.MargenAccess.gate({
      user: state.user,
      options: state.authOptions,
      status: error.status,
      next: location.pathname + location.search,
      changeAccount: async () => {
        await api("/api/logout", { method: "POST", body: "{}" });
        location.assign(loginURL());
      },
      retry: () => location.reload(),
    }));
    return;
  }
  try { localStorage.setItem(publishedKey(aid), state.current.current_version); } catch {}
  const owner = state.user?.id === state.current.owner;
  $("#owner-tools").hidden = !owner;
  $("#edit-document").hidden = !owner;
  $("#owner-panel").hidden = !owner;
  $("#doc-title").textContent = state.current.title;
  document.title = state.current.title + " · Margen";
  $("#doc-meta").textContent =
    state.current.space + " · " + labels[state.current.visibility];
  const select = $("#version");
  select.replaceChildren();
  state.current.versions.forEach((v, i) => {
    const option = make(
      "option",
      (v.state === "draft"
        ? "Borrador · "
        : v.id === state.current.current_version
          ? "Publicada · "
          : "Anterior · ") + new Date(v.created * 1000).toLocaleString("es"),
    );
    option.value = v.id;
    select.append(option);
  });
  const requested = new URLSearchParams(location.search).get("version");
  select.value = state.current.versions.some((v) => v.id === requested)
    ? requested
    : state.current.current_version;
  const mount = () => {
    $("#reader-dock").hidden = false;
    state.review = null;
    let chrome = null;
    try { chrome = localStorage.getItem(chromeKey(state.current.id)); } catch {}
    hostChrome(chrome === "host");
    portal.versionControls();
    state.contextRequested = false;
    const version = state.current.versions.find((v) => v.id === select.value);
    backVersion(state.current.id, select.value, version?.appearance ?? null);
    portal.readerActions.reset();
    portal.readerActions.load(state.current);
    portal.media.reset();
    state.mounted = { artifact: state.current.id, version: select.value, first: true };
    $("#artifact-frame").src =
      "/api/artifacts/" +
      state.current.id +
      "/render?version=" +
      select.value +
      location.hash;
  };
  select.addEventListener("change", mount);
  state.mountVersion = mount;
  $("#artifact-frame").addEventListener(
    "load",
    () => {
      window.MargenAnalytics?.visit(api, state.current, state.user, select.value).catch(
        () => {},
      );
    },
    { once: true },
  );
  mount();
  state.poll = setInterval(() => {
    if (!document.hidden) refreshReview().catch(() => {});
  }, 12000);
}
export function init() {
  addEventListener("message", async (event) => {
    if (
      !state.current ||
      event.source !== $("#artifact-frame").contentWindow ||
      event.origin !== "null" ||
      event.data?.bottifact !== 1
    )
      return;
    const { id, op, data } = event.data;
    if (
      typeof id !== "string" ||
      id.length > 80 ||
      ![
        "ready",
        "commit",
        "identify",
        "context",
        "navigate",
        "export",
        "action",
        "preferences",
        "controls-ready",
        "reader-actions-anchor",
        "surface",
        "embed",
        "open-source",
        "external",
      ].includes(op)
    )
      return;
    const source = event.source;
    try {
      let result;
      if (op === "reader-actions-anchor") {
        result = portal.readerActions.anchor(data);
      } else if (["action", "preferences", "controls-ready"].includes(op)) {
        if (op === "controls-ready") hostChrome(data?.chrome === "host");
        result = await portal.readerWorkspace.handle(op, data);
      } else if (op === "embed" || op === "open-source" || op === "external") {
        result = portal.media.handle(op, data);
      } else if (op === "export") {
        const exported = await api(
          "/api/review/export?artifact=" +
            state.current.id +
            "&scope=" +
            (data?.scope === "open" ? "open" : "all"),
        );
        await copy(exported.text);
        result = { ok: true };
      } else if (op === "navigate") {
        if (
          typeof data?.path !== "string" ||
          !(
            /^\/a\/[a-f0-9]{32}(?:#[^\s]*)?$/.test(data.path) ||
            (new RegExp(
              "^/api/artifacts/" +
                state.current.id +
                "/attachments/[a-f0-9]{32}/[^?#\\\\]+$",
            ).test(data.path) &&
              !decodeURIComponent(data.path).split("/").includes(".."))
          )
        )
          throw Error("Destino no permitido.");
        location.assign(data.path);
        result = { ok: true };
      } else if (op === "surface") {
        // A report from the document being replaced (or any other version) never paints this mount.
        if (!state.mounted || data?.version !== state.mounted.version) throw Error("Superficie de otra versión.");
        result = { ok: readerSurface(data?.color) };
        if (state.mounted.first) rememberSurface(state.mounted, result.ok ? data.color : null);
        state.mounted.first = false;
      } else if (op === "context") {
        if (!state.contextRequested) throw Error("Solicitud de contexto vencida.");
        state.contextRequested = false;
        state.commentAnchor = data;
        $("#document-comment-context").textContent =
          data.quote || state.current.title;
        $("#document-comment-text").value = "";
        $("#document-comment-form .form-error").textContent = "";
        $("#document-comment-kind").value =
          state.requestedEntryType ||
          (state.current.permissions.comment ? "comment" : "note");
        state.requestedEntryType = null;
        $("#document-comment-kind").querySelector("[value=comment]").disabled =
          !state.current.permissions.comment;
        $("#document-comment-dialog").showModal();
        $("#document-comment-text").focus();
        result = { ok: true };
      } else if (op === "identify") {
        portal.identify();
        result = { ok: true };
      } else if (op === "ready") {
        state.pins = !!data?.pins;
        $("#comment-document").hidden =
          !!data?.pins || !state.current.permissions.review || false;
        $("#reader-dock").classList.toggle("with-pins", !!data?.pins);
        result = await refreshReview();
        const thread = new URLSearchParams(location.search).get("thread");
        if (thread) {
          source.postMessage({ bottifact: 1, op: "focus-thread", thread }, "*");
          if (state.user?.verified)
            api("/api/artifacts/" + state.current.id + "/seen", {
              method: "POST",
              body: JSON.stringify({ thread }),
            }).catch(() => {});
        }
      } else {
        if (!state.user) {
          portal.identify();
          throw Error(
            "Indica tu nombre para guardar. El comentario sigue en el editor.",
          );
        }
        const allowed = {};
        for (const k of [
          "id",
          "kind",
          "thread",
          "text",
          "resolved",
          "assignee",
          "anchor",
          "entry_type",
          "session",
        ])
          if (Object.hasOwn(data || {}, k)) allowed[k] = data[k];
        result = await api("/api/artifacts/" + state.current.id + "/review", {
          method: "POST",
          body: JSON.stringify({ ...allowed, version: $("#version").value }),
        });
        $("#review-status").textContent = "Comentario guardado.";
      }
      source.postMessage({ bottifact: 1, id, data: result }, "*");
    } catch (error) {
      source.postMessage({ bottifact: 1, id, error: error.message }, "*");
      toast(error.message);
    }
  });
}
Object.assign(portal, { refreshReview, resendReview, reader });
