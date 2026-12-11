/* Lector del artefacto: montaje por versión, superficie del marco, sincronía de la revisión y canal con el documento. */
import { $, api, copy, labels, loginURL, make, portal, state, toast } from "./core.js?v=590ea2f2114c";
let activityPreview = null;
async function refreshReview() {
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
const surfaceKey = (aid, vid) => "margen-reader-surface:" + aid + ":" + vid;
const publishedKey = (aid) => "margen-reader-published:" + aid;
const validSurface = (color) =>
  Array.isArray(color) &&
  color.length === 3 &&
  color.every((c) => Number.isInteger(c) && c >= 0 && c <= 255);
function readerSurface(color) {
  const frame = $("#artifact-frame");
  const valid = validSurface(color);
  portal.readerActions.surface(valid ? color : null);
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
  const dark = (c) => c[0] * 0.2126 + c[1] * 0.7152 + c[2] * 0.0722 < 128;
  if (validSurface(remembered) && frame.dataset.surface && dark(remembered) !== (mode === "dark"))
    remembered = null;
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
Object.assign(portal, { refreshReview, reader });
