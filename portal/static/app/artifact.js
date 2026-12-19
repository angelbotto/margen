/* Gestión del artefacto: subir versiones, renombrar, organizar, editar, comparar y publicar borradores. */
import { $, anchorLabels, api, labels, make, portal, safe, state, toast } from "./core.js?v=869e9463bb0d";

let uploader,
  editing = null,
  organizing = null;
function upload(revision = false, files = null) { uploader.open(revision ? state.current : null, files); }
function rename(a) {
  editing = a;
  const form = $("#rename-form");
  form.elements.title.value = a.title;
  form.elements.space.value = a.space;
  form.querySelector(".form-error").textContent = "";
  $("#rename-dialog").showModal();
  form.elements.title.focus();
  form.elements.title.select();
}
function organization(a) {
  organizing = a;
  const f = $("#organization-form");
  f.elements.category.value = a.category_manual ? a.category : "";
  f.elements.automatic.checked = a.automatic !== false;
  const evidence = $("#classification-evidence");
  evidence.replaceChildren();
  for (const rule of a.classification || [])
    evidence.append(
      make("p", rule.tag + " ← " + rule.evidence.join(", "), "meta"),
    );
  f.elements.tags.value = (a.tags || []).join(", ");
  f.elements.collections.value = (a.collections || []).join(", ");
  f.elements.archived.checked = !!a.archived;
  f.querySelector(".form-error").textContent = "";
  $("#organization-title").textContent = a.title;
  $("#organization-dialog").showModal();
}
function versionControls() {
  const v = state.current.versions.find((v) => v.id === $("#version").value);
  let source = {};
  try {
    source = JSON.parse(v?.source || "{}");
  } catch {}
  $("#version-provenance").textContent =
    [
      source.agent,
      source.device,
      source.session ? "Sesión: " + source.session : "",
    ]
      .filter(Boolean)
      .join(" · ") || "Origen de esta versión sin registrar";
  $("#version-state").textContent =
    v?.state === "draft"
      ? "Borrador privado. Los lectores siguen viendo la versión publicada."
      : v?.id === state.current.current_version
        ? "Versión que abre el enlace compartido."
        : "Versión anterior. El enlace compartido no cambia al consultarla.";
  $("#release-version").hidden = v?.state !== "draft";
  $("#compare-version").disabled = state.current.versions.length < 2;
}
async function runCompare() {
  const button = $("#run-compare");
  button.disabled = true;
  $("#compare-status").textContent = "Comparando texto y referencias…";
  try {
    const result = await api(
        "/api/artifacts/" +
          state.current.id +
          "/compare?from=" +
          $("#compare-from").value +
          "&to=" +
          $("#compare-to").value,
      ),
      root = $("#comparison");
    root.replaceChildren();
    $("#compare-status").textContent =
      result.scope +
      (result.truncated
        ? " Se muestra una comparación parcial por tamaño."
        : "");
    if (!result.changes.length)
      root.append(
        make(
          "p",
          result.html_changed
            ? "El HTML cambió, pero no el texto comparado. Revisa la apariencia en cada versión."
            : "Estas versiones tienen el mismo contenido.",
        ),
      );
    for (const change of result.changes) {
      const pair = make("section", undefined, "diff-pair");
      for (const key of ["before", "after"]) {
        const block = make("div", undefined, "diff-" + key);
        block.append(make("h3", key === "before" ? "Antes" : "Después"));
        for (const line of change[key]) block.append(make("p", line));
        pair.append(block);
      }
      if (change.omitted)
        pair.append(
          make("p", change.omitted + " bloques adicionales omitidos."),
        );
      root.append(pair);
    }
    const anchors = make("section", undefined, "anchor-report");
    anchors.append(make("h3", "Contexto de comentarios y notas"));
    for (const a of result.anchors)
      anchors.append(
        make(
          "p",
          anchorLabels[a.status] + " · " + a.text,
          a.status === "exact" ? "muted" : "anchor-warning",
        ),
      );
    if (!result.anchors.length)
      anchors.append(make("p", "Todavía no hay referencias que comprobar."));
    root.append(anchors);
  } catch (error) {
    $("#compare-status").textContent = error.message;
  } finally {
    button.disabled = false;
  }
}
export function init() {
  uploader = window.MargenUpload.create({api});

  $("#rename-document").addEventListener("click", () => rename(state.current));
  $("#rename-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget,
      button =
        form.querySelector("[type=submit]") || form.querySelector(".primary");
    button.disabled = true;
    try {
      const result = await api("/api/artifacts/" + editing.id, {
        method: "PATCH",
        body: JSON.stringify({
          title: form.elements.title.value,
          space: form.elements.space.value,
        }),
      });
      if (state.current?.id === editing.id) {
        Object.assign(state.current, result);
        $("#doc-title").textContent = state.current.title;
        $("#doc-meta").textContent =
          state.current.space + " · " + labels[state.current.visibility];
        document.title = state.current.title + " · Margen";
      } else await portal.load();
      form.closest("dialog").close();
      toast("Nombre actualizado. El enlace sigue siendo el mismo.");
    } catch (error) {
      form.querySelector(".form-error").textContent = error.message;
    } finally {
      button.disabled = false;
    }
  });
  // «Nuevo» abre el selector de tres caminos (app/user.js); subir un archivo llega aquí.
  portal.openUpload = (files) => upload(false, files);
  $("#new-version").addEventListener("click", () => upload(true));
}
export function initVersions() {
  $("#organize-document").addEventListener("click", () =>
    organization(state.current),
  );
  $("#organization-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const f = event.currentTarget,
      b = f.querySelector(".primary");
    b.disabled = true;
    try {
      const split = (value) =>
        value
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean);
      const result = await api(
        "/api/artifacts/" + organizing.id + "/organization",
        {
          method: "PATCH",
          body: JSON.stringify({
            category: f.elements.category.value,
            automatic: f.elements.automatic.checked,
            tags: split(f.elements.tags.value),
            collections: split(f.elements.collections.value),
            archived: f.elements.archived.checked,
          }),
        },
      );
      if (state.current?.id === organizing.id)
        Object.assign(state.current, await api("/api/artifacts/" + organizing.id));
      else {
        await portal.load();
        if (!$("#artifact-peek").hidden) await portal.peek(organizing);
      }
      f.closest("dialog").close();
      toast("Organización guardada. El enlace se conserva.");
    } catch (error) {
      f.querySelector(".form-error").textContent = error.message;
    } finally {
      b.disabled = false;
    }
  });
  $("#edit-document").addEventListener("click", safe(async () => {
    await window.MargenBlockEditor.open({api, artifact: state.current, onPublished: async () => {
      state.current = await api("/api/artifacts/" + state.current.id);
      $("#doc-title").textContent = state.current.title;
      document.title = state.current.title + " · Margen";
      const select = $("#version"); select.replaceChildren();
      state.current.versions.forEach(v => { const option = new Option((v.id === state.current.current_version ? "Publicada · " : v.state === "draft" ? "Borrador · " : "Anterior · ") + new Date(v.created * 1000).toLocaleString("es"), v.id); select.append(option); });
      select.value = state.current.current_version; state.mountVersion();
    }});
  }));
  $("#history-document").addEventListener("click", safe(async () => {
    await window.MargenBlockEditor.history({api, artifact: state.current, onRestore: async () => {
      toast("Versión restaurada como borrador. Abre Editar para revisarla.");
    }});
  }));
  $("#compare-version").addEventListener(
    "click",
    safe(async () => {
      for (const name of ["from", "to"]) {
        const select = $("#compare-" + name);
        select.replaceChildren();
        state.current.versions.forEach((v) =>
          select.append(
            new Option(
              (v.state === "draft"
                ? "Borrador · "
                : v.id === state.current.current_version
                  ? "Publicada · "
                  : "Anterior · ") +
                new Date(v.created * 1000).toLocaleString("es"),
              v.id,
            ),
          ),
        );
      }
      const selected = $("#version").value,
        other = state.current.versions.find((v) => v.id !== state.current.current_version),
        draft = state.current.versions.find((v) => v.state === "draft");
      $("#compare-from").value =
        selected !== state.current.current_version || draft
          ? state.current.current_version
          : other.id;
      $("#compare-to").value =
        selected !== state.current.current_version
          ? selected
          : draft
            ? draft.id
            : state.current.current_version;
      $("#compare-dialog").showModal();
      await runCompare();
    }),
  );
  $("#run-compare").addEventListener("click", runCompare);
  $("#release-version").addEventListener("click", () => {
    $("#release-form .form-error").textContent = "";
    $("#release-dialog").showModal();
  });
  $("#release-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const b = event.currentTarget.querySelector(".primary");
    b.disabled = true;
    try {
      await api("/api/artifacts/" + state.current.id + "/release", {
        method: "POST",
        body: JSON.stringify({
          version: $("#version").value,
          expected_current: state.current.current_version,
        }),
      });
      location.assign("/a/" + state.current.id);
    } catch (error) {
      $("#release-form .form-error").textContent = error.message;
    } finally {
      b.disabled = false;
    }
  });
}
Object.assign(portal, { rename, organization, versionControls });
