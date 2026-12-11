/* Comentarios: bandeja de hilos, invitados, atajos C/J/K y el diálogo de comentario del documento. */
import { $, anchorLabels, api, copy, identity, loginURL, make, portal, safe, state, toast } from "./core.js?v=590ea2f2114c";
function identify() {
  if (state.user?.verified) return;
  if (state.current.guests && state.current.comments === "readers") {
    $("#guest-login").href = loginURL();
    $("#guest-google").hidden = !state.authOptions.google;
    $("#guest-google").href =
      "/auth/google?next=" +
      encodeURIComponent(location.pathname + location.search);
    if (!$("#guest-dialog").open) $("#guest-dialog").showModal();
  } else location.assign(loginURL());
}
function renderThread(item) {
  const n = item.thread,
    article = make("article", undefined, "thread"),
    origin = make("div"),
    link = make("a", item.title);
  link.href = item.context.url;
  origin.append(
    make("p", item.space, "eyebrow"),
    link,
    make(
      "p",
      (n.entry_type === "note" ? "Nota privada" : "Comentario") +
        " · " +
        (item.unread ? "Sin leer" : "Leído"),
      "meta",
    ),
  );
  const body = make("div");
  body.append(
    window.MargenReviewIdentity.element("p", n, "", " · " + (n.resolved ? "Resuelto" : "Pendiente"), "meta"),
    make("p", n.text),
    make("blockquote", n.anchor.quote),
    make(
      "p",
      (n.anchor.section || n.anchor.page) + " / #" + n.anchor.reference,
      "meta",
    ),
  );
  if (item.context.anchor_status !== "exact")
    body.append(
      make(
        "p",
        "Revisar referencia: " + anchorLabels[item.context.anchor_status],
        "anchor-warning",
      ),
    );
  if (n.session) body.append(make("p", "Sesión: " + n.session, "meta"));
  for (const r of n.replies)
    body.append(window.MargenReviewIdentity.element("p", r, "", ": " + r.text, "muted"));
  const ownNote = n.entry_type === "note",
    canReply = item.permissions.comment || ownNote;
  if (canReply) {
    const response = make("form", undefined, "reply"),
      input = make("input"),
      send = make("button", "Responder");
    input.required = true;
    input.maxLength = 4000;
    input.placeholder = ownNote
      ? "Añadir seguimiento…"
      : "Responder · @correo@empresa.com";
    input.setAttribute("aria-label", "Respuesta a " + window.MargenReviewIdentity.label(n));
    response.append(input, send);
    response.addEventListener(
      "submit",
      safe(async (e) => {
        e.preventDefault();
        send.disabled = true;
        try {
          await writeReview(item, { kind: "reply", text: input.value });
          await portal.load();
        } finally {
          send.disabled = false;
        }
      }),
    );
    body.append(response);
  }
  const actions = make("div", undefined, "thread-actions"),
    copyOne = make("button", "Copiar para IA"),
    read = make("button", "Marcar leído");
  if (item.permissions.edit || ownNote) {
    const resolve = make("button", n.resolved ? "Reabrir" : "Resolver");
    resolve.addEventListener(
      "click",
      safe(async () => {
        await writeReview(item, { kind: "resolve", resolved: !n.resolved });
        await portal.load();
      }),
    );
    actions.append(resolve);
  }
  copyOne.addEventListener(
    "click",
    safe(async () =>
      copy(
        (
          await api(
            "/api/review/export?artifact=" +
              item.artifact +
              "&thread=" +
              encodeURIComponent(n.thread),
          )
        ).text,
      ),
    ),
  );
  read.addEventListener(
    "click",
    safe(async () => {
      await api("/api/artifacts/" + item.artifact + "/seen", {
        method: "POST",
        body: JSON.stringify({ thread: n.thread }),
      });
      await portal.load();
    }),
  );
  actions.append(copyOne, read);
  article.append(origin, body, actions);
  $("#results").append(article);
}
function writeReview(item, data) {
  return api("/api/artifacts/" + item.artifact + "/review", {
    method: "POST",
    body: JSON.stringify({
      id: crypto.randomUUID(),
      thread: item.thread.thread,
      version: item.thread.version,
      ...data,
    }),
  });
}
export function init() {
  $("#copy-document").addEventListener(
    "click",
    safe(async () =>
      copy((await api("/api/review/export?artifact=" + state.current.id)).text),
    ),
  );

  $("#guest-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.currentTarget;
    try {
      await api("/api/guest", {
        method: "POST",
        body: JSON.stringify({
          artifact: state.current.id,
          name: f.elements.name.value,
        }),
      });
      await identity();
      state.current = await api("/api/artifacts/" + state.current.id);
      f.closest("dialog").close();
      await portal.refreshReview();
      toast("Listo. Elige un punto del artefacto para comentar.");
    } catch (error) {
      f.querySelector(".form-error").textContent = error.message;
    }
  });
}
export function initReader() {
  // C/J/K reach the document even when focus sits in the host chrome.
  document.addEventListener("keydown", (e) => {
    const frame = $("#artifact-frame");
    if (
      !state.current ||
      !frame?.offsetParent ||
      e.defaultPrevented ||
      e.metaKey ||
      e.ctrlKey ||
      e.altKey ||
      e.isComposing ||
      document.querySelector("dialog[open]") ||
      e.target.closest?.("input,textarea,select,[contenteditable]")
    )
      return;
    const key = e.key.toLowerCase();
    const name =
      key === "c"
        ? e.shiftKey
          ? "note"
          : "comment"
        : !e.shiftKey && key === "j"
          ? "next"
          : !e.shiftKey && key === "k"
            ? "previous"
            : null;
    if (!name) return;
    e.preventDefault();
    if (!$("#reader-dock").classList.contains("with-pins")) {
      if (name === "comment") $("#comment-document").click();
      return;
    }
    frame.focus();
    frame.contentWindow.postMessage(
      { bottifact: 1, op: "review-action", name },
      "*",
    );
  });
  $("#comment-document").addEventListener("click", () => {
    if (!state.user) {
      identify();
      return;
    }
    if (!state.current.permissions.comment && !state.user?.verified) {
      toast("Tu acceso es de lectura.");
      return;
    }
    state.contextRequested = true;
    $("#artifact-frame").contentWindow.postMessage(
      { bottifact: 1, op: "capture-context" },
      "*",
    );
  });
  $("#document-comment-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget,
      button = form.querySelector("[type=submit]");
    button.disabled = true;
    try {
      await api("/api/artifacts/" + state.current.id + "/review", {
        method: "POST",
        body: JSON.stringify({
          id: crypto.randomUUID(),
          kind: "create",
          version: $("#version").value,
          text: $("#document-comment-text").value,
          anchor: state.commentAnchor,
          entry_type: $("#document-comment-kind").value,
          session: $("#document-comment-session").value,
        }),
      });
      form.closest("dialog").close();
      await portal.refreshReview();
      toast("Comentario guardado.");
    } catch (error) {
      form.querySelector(".form-error").textContent = error.message;
    } finally {
      button.disabled = false;
    }
  });
}
Object.assign(portal, { renderThread, identify });
