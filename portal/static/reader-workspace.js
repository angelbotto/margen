/* Portal-only actions. All content is rendered as text; authorization stays on the API. */
window.BottifactReaderWorkspace = {
  create({
    api,
    current,
    user,
    copy,
    share,
    manage,
    edit,
    history,
    comment,
    refresh,
    resend,
    related,
    search,
  }) {
    const el = (tag, text, cls) => {
      const n = document.createElement(tag);
      if (text) n.textContent = text;
      if (cls) n.className = cls;
      return n;
    };
    const button = (text, fn) => {
      const b = el("button", text);
      b.type = "button";
      b.onclick = async () => {
        b.disabled = true;
        try {
          await fn();
        } catch (e) {
          b.closest("dialog")
            ?.querySelector("[role=status]")
            ?.replaceChildren(document.createTextNode(e.message));
        } finally {
          b.disabled = false;
        }
      };
      return b;
    };
    function dialog(title) {
      const d = el("dialog", null, "workbench-dialog"),
        head = el("header"),
        body = el("div", null, "workbench-body"),
        status = el("p");
      status.setAttribute("role", "status");
      const trigger = document.activeElement;
      head.append(
        el("h2", title),
        button("Cerrar", () => d.close()),
      );
      d.append(head, body, status);
      document.body.append(d);
      d.addEventListener("close", () => {
        d.remove();
        trigger?.focus();
      });
      d.showModal();
      return { d, body, status };
    }
    // Reader preferences belong to the account, not to a document: the same in every artifact and device.
    // Signed-in readers keep them on the portal; guests keep them in this browser.
    const localKey = () => "margen-reader:" + (user()?.id || "anonymous");
    const choices = {
      mode: ["light", "dark", "system"],
      size: ["s", "m", "l", "xl"],
      measure: ["narrow", "normal", "wide"],
      leading: ["tight", "normal", "loose"],
      contrast: ["normal", "high"],
    };
    function valid(value) {
      const next = {};
      if (!value || typeof value !== "object") return next;
      for (const k of ["theme", "typography"])
        if (typeof value[k] === "string" && /^[a-z0-9-]{1,40}$/.test(value[k]))
          next[k] = value[k];
      for (const [k, allowed] of Object.entries(choices))
        if (allowed.includes(value[k])) next[k] = value[k];
      if (typeof value.sound === "boolean") next.sound = value.sound;
      if (Number.isFinite(value.volume) && value.volume >= 0 && value.volume <= 1)
        next.volume = value.volume;
      if (Array.isArray(value.favorites))
        next.favorites = value.favorites
          .filter((s) => typeof s === "string" && /^[a-z0-9-]{1,40}$/.test(s))
          .slice(0, 40);
      return next;
    }
    const remote = () => !!(user()?.verified && !user()?.agent);
    let saved = { owner: undefined, value: null, loading: null };
    function load() {
      const owner = user()?.id || "anonymous";
      if (saved.owner === owner) return;
      saved = { owner, value: null, loading: null };
      if (!remote()) {
        try {
          saved.value = valid(JSON.parse(localStorage.getItem(localKey()) || "{}"));
        } catch {
          saved.value = {};
        }
        return;
      }
      const mine = saved;
      mine.loading = api("/api/me/preferences")
        .then((r) => valid(r.preferences))
        .catch(() => {
          // Without the account's copy a write would erase it; changes last for this reading only.
          mine.failed = true;
          return {};
        })
        .then((value) => {
          if (saved !== mine) return;
          mine.value = { ...value, ...(mine.value || {}) };
          // Only the preferences changed: hand the document what the host already has instead of fetching the review again.
          (resend || refresh)?.();
        });
    }
    function settings() {
      load();
      return { manage: user()?.id === current().owner, editing: user()?.id === current().owner && typeof edit === "function", account: !!user()?.verified, preferences: saved.value };
    }
    let timer = null,
      waiting = [];
    async function preferences(value) {
      if (!value || typeof value !== "object")
        throw Error("Preferencias inválidas.");
      load();
      // The document sends only what the reader changed; it is merged into what the account already has.
      saved.value = { ...(saved.value || {}), ...valid(value) };
      if (!remote()) {
        try {
          localStorage.setItem(localKey(), JSON.stringify(saved.value));
        } catch {
          throw Error("La preferencia se aplica en esta lectura, pero el navegador no permite guardarla.");
        }
        return { ok: true };
      }
      // Consecutive changes (a slider, several clicks) collapse into one write of the latest state.
      return new Promise((resolve, reject) => {
        waiting.push({ resolve, reject });
        clearTimeout(timer);
        timer = setTimeout(async () => {
          const settled = waiting;
          waiting = [];
          try {
            await saved.loading;
            if (saved.failed)
              throw Error("No pudimos cargar tus preferencias; este cambio vale sólo para esta lectura.");
            await api("/api/me/preferences", {
              method: "PUT",
              headers: { "X-Margen-Reader-Action": "1" },
              body: JSON.stringify({ preferences: saved.value }),
            });
            settled.forEach((w) => w.resolve({ ok: true }));
          } catch (error) {
            settled.forEach((w) => w.reject(error));
          }
        }, 300);
      });
    }
    async function bundle(aid = current()?.id) {
      if (!user()?.verified)
        throw Error("Entra con tu cuenta para preparar el contexto.");
      const { d, body, status } = dialog("Preparar contexto para IA"),
        hint = el(
          "p",
          "Selecciona qué vas a compartir. Las notas personales se incluyen sólo si las eliges.",
        ),
        notes = el("input"),
        label = el("label", "Incluir mis notas personales"),
        list = el("div", null, "bundle-threads"),
        preview = el("textarea"),
        actions = el("footer"),
        selectionCount = el("p", "0 hilos seleccionados", "bundle-count");
      d.classList.add("context-composer");
      notes.type = "checkbox";
      label.prepend(notes);
      preview.readOnly = true;
      preview.rows = 12;
      preview.setAttribute("aria-label", "Vista previa del contexto");
      let selected = new Set(),
        selectedEvidence = new Set(),
        items = [],
        bundleData = null,
        request = 0,
        selectionRevision = 0;
      const invalidate = () => {
        selectionRevision++;
        bundleData = null;
        preview.value = "";
        download.disabled = true;
        selectionCount.textContent = selected.size + (selected.size === 1 ? " hilo seleccionado" : " hilos seleccionados");
      };
      async function load() {
        const n = ++request;
        selected.clear();
        copyButton.disabled = true;
        invalidate();
        list.replaceChildren(el("p", "Cargando revisión…"));
        const q = new URLSearchParams({
          kind: notes.checked ? "all" : "comment",
        });
        if (aid) q.set("artifact", aid);
        const result = await api("/api/review/export?" + q);
        if (n !== request || !d.isConnected) return;
        items = result.items;
        selected = new Set(
          items
            .filter((i) => !i.thread.resolved && i.thread.entry_type !== "note")
            .map((i) => i.thread.thread),
        );
        invalidate();
        copyButton.disabled = false;
        render();
      }
      function render() {
        list.replaceChildren();
        for (const item of items) {
          const row = el("label", null, "bundle-thread"),
            check = el("input"),
            text = el("span");
          check.type = "checkbox";
          check.checked = selected.has(item.thread.thread);
          check.onchange = () => {
            check.checked
              ? selected.add(item.thread.thread)
              : selected.delete(item.thread.thread);
            invalidate();
          };
          text.append(
            el("strong", item.title),
            window.MargenReviewIdentity.element("small", item.thread, (item.thread.entry_type === "note" ? "Nota personal" : "Comentario") + " · "),
            el("p", item.thread.text),
            el("blockquote", item.thread.anchor.quote),
          );
          row.append(check, text);
          list.append(row);
        }
        if (!items.length)
          list.append(
            el(
              "p",
              "No hay hilos en esta selección. Puedes preparar el contexto del documento sin comentarios.",
            ),
          );
      }
      async function buildContext() {
        const revision = selectionRevision;
        const result = await api("/api/review/bundle", {
          method: "POST",
          body: JSON.stringify({
            artifact: aid || null,
            threads: [...selected],
            include_notes: notes.checked,
            evidence: [...selectedEvidence],
            version:
              aid === current()?.id
                ? document.querySelector("#version")?.value
                : undefined,
          }),
        });
        if (revision !== selectionRevision || !d.isConnected || !d.open)
          throw Error("La selección cambió. Revisa los hilos y vuelve a copiar.");
        bundleData = result;
        preview.value = bundleData.text;
        copyButton.disabled = download.disabled = false;
        status.textContent =
          bundleData.count +
          " hilos incluidos. Revisa el texto antes de copiar.";
      }
      const build = button("Revisar prompt", async () => {
        await buildContext();
        disclosure.open = true;
      });
      const copyButton = button("Copiar para IA", async () => {
          if (!bundleData) await buildContext();
          if (bundleData) {
            await copy(bundleData.text);
            status.textContent =
              "Contexto copiado. No se envió a ningún agente.";
          }
        }),
        download = button("Descargar contexto", () => {
          if (!bundleData) return;
          const url = URL.createObjectURL(
              new Blob([JSON.stringify(bundleData, null, 2)], {
                type: "application/json",
              }),
            ),
            a = el("a");
          a.href = url;
          a.download = "bottifact-context.json";
          a.click();
          setTimeout(() => URL.revokeObjectURL(url), 1000);
        });
      download.disabled = true;
      copyButton.classList.add("primary");
      window.BottifactUI?.decorate(copyButton, "copy");
      window.BottifactUI?.decorate(download, "download");
      const disclosure = el("details", null, "bundle-preview");
      disclosure.append(
        el("summary", "Contenido del prompt"),
        preview,
        download,
      );
      const selection = el("div", null, "bundle-selection");
      selection.append(
        selectionCount,
        button("Pendientes", () => {
          selected = new Set(
            items
              .filter(
                (i) => !i.thread.resolved && i.thread.entry_type !== "note",
              )
              .map((i) => i.thread.thread),
          );
          invalidate();
          render();
        }),
        button("Limpiar", () => {
          selected.clear();
          invalidate();
          render();
        }),
      );
      actions.append(build, copyButton);
      body.append(hint, label, selection, list, disclosure, actions);
      notes.onchange = () =>
        load().catch((e) => (status.textContent = e.message));
      await load();
      if (aid) {
        const links = await api("/api/context/links?artifact=" + aid);
        if (links.items.length) {
          const section = el("section");
          section.append(el("h3", "Referencias para incluir"));
          for (const link of links.items.filter(
            (l) => l.state === "confirmed",
          )) {
            const label = el(
                "label",
                link.kind +
                  " · " +
                  link.source_title +
                  " → " +
                  link.target_title,
              ),
              check = el("input");
            check.type = "checkbox";
            check.onchange = () => {
              check.checked
                ? selectedEvidence.add(link.id)
                : selectedEvidence.delete(link.id);
              invalidate();
            };
            label.prepend(check);
            section.append(label);
          }
          body.insertBefore(section, actions);
        }
      }
    }
    async function fallbackReview() {
      const { body, status } = dialog("Comentarios y notas");
      const data = await refresh();
      const threads = new Map();
      for (const e of data.snapshot.events) {
        if (e.kind === "create" && !threads.has(e.thread))
          threads.set(e.thread, { ...e, replies: [] });
        const t = threads.get(e.thread);
        if (!t) continue;
        if (e.kind === "edit" && (!e.actor || !t.actor || e.actor === t.actor)) { t.text = e.text; t.last_edit = e; }
        if (e.kind === "reply") t.replies.push(e);
        if (e.kind === "resolve") t.resolved = e.resolved;
        if (e.kind === "delete") t.deleted = true;
      }
      for (const t of threads.values()) {
        if (t.deleted) continue;
        const row = el("article");
        row.append(
          window.MargenReviewIdentity.element("small", t, (t.entry_type === "note" ? "Nota personal" : "Comentario") + " · "),
          el("p", t.text),
          el("blockquote", t.anchor.quote),
        );
        if (t.last_edit) row.append(window.MargenReviewIdentity.element("small", t.last_edit, "Última edición: "));
        for (const r of t.replies)
          row.append(window.MargenReviewIdentity.element("p", r, "", ": " + r.text));
        body.append(row);
      }
      if (!body.children.length)
        body.append(el("p", "Todavía no hay comentarios visibles."));
      if (data.permissions.comment)
        body.append(
          button("Añadir comentario", () => {
            body.closest("dialog").close();
            comment("comment");
          }),
        );
      if (data.verified)
        body.append(
          button("Añadir nota personal", () => {
            body.closest("dialog").close();
            comment("note");
          }),
        );
      status.textContent = "";
    }
    async function activity() {
      const { d, body, status } = dialog("Actividad del artefacto");
      d.classList.add("activity-dialog");
      const period = el("select"), label = el("label", "Período de visitas");
      for (const days of [7, 30, 90, 365]) {
        const option = el("option", `Últimos ${days} días`);
        option.value = String(days); period.append(option);
      }
      period.value = "30"; label.append(period);
      const content = el("div"); body.append(label, content);
      let request = 0;
      async function load() {
        const ticket = ++request;
        status.textContent = "Consultando actividad…";
        try {
          const data = await api(`/api/artifacts/${current().id}/activity?days=${period.value}`);
          if (ticket !== request || !d.isConnected) return;
          content.replaceChildren();
          if (!data.visible) { status.textContent = "El creador no ha compartido la actividad de este artefacto."; return; }
          const counts = el("dl", null, "activity-metrics");
          const count = value => Number.isSafeInteger(value) && value >= 0 ? value.toLocaleString("es") : "—";
          for (const [name, value, hint] of [
            ["Visitas", data.views, "Aperturas registradas"],
            ["Visitantes únicos", data.visitors, data.source === "umami" ? "Estimación de Umami" : "Cuentas y navegadores"],
            ["Participantes", data.participant_count, "Conversación visible · total"],
          ]) {
            const item = el("div"); item.append(el("dt", name), el("dd", count(value)), el("small", hint)); counts.append(item);
          }
          content.append(counts, el("p", `${data.since} → ${data.until} · UTC`, "activity-period"));
          content.append(el("p", data.source === "umami"
            ? "Visitas y únicos provienen de Umami, filtrados por este artefacto. Los únicos son una estimación técnica, no identidades verificadas. Actualización hasta cada cinco minutos."
            : data.enabled ? "Visitas y visitantes únicos registrados por Margen: cada cuenta cuenta una vez y, sin sesión, cada navegador."
            : "El creador tiene desactivado el registro de visitas.", "activity-explanation"));
          content.append(el("p", "Se excluyen las lecturas identificadas del creador, agentes, borradores y navegadores que solicitan no ser medidos.", "activity-explanation"));
          if (data.owner && Array.isArray(data.readers)) {
            const when = seconds => new Date(seconds * 1000).toLocaleDateString("es", {day: "numeric", month: "short"});
            content.append(el("h3", "Quiénes lo leyeron"));
            const readers = el("ul", null, "activity-people activity-readers");
            for (const reader of data.readers) {
              const row = el("li"), initials = reader.name.trim().split(/\s+/).slice(0, 2).map(s => [...s][0] || "").join("");
              const avatar = el("span", initials || "?", "activity-avatar"); avatar.setAttribute("aria-hidden", "true");
              const name = el("span", null, "activity-reader"); name.append(el("span", reader.name), el("small", reader.email || "Invitado"));
              row.append(avatar, name, el("small", `${count(reader.views)} ${reader.views === 1 ? "vista" : "vistas"} · ${when(reader.last_seen)}`)); readers.append(row);
            }
            if (data.anonymous?.visitors) {
              const row = el("li"), avatar = el("span", "·", "activity-avatar"); avatar.setAttribute("aria-hidden", "true");
              const name = el("span", null, "activity-reader"); name.append(el("span", "Visitantes sin cuenta"), el("small", `${count(data.anonymous.visitors)} ${data.anonymous.visitors === 1 ? "navegador" : "navegadores"}`));
              row.append(avatar, name, el("small", `${count(data.anonymous.views)} ${data.anonymous.views === 1 ? "vista" : "vistas"}`)); readers.append(row);
            }
            content.append(readers);
            if (!readers.children.length) content.append(el("p", "Todavía no hay lecturas registradas en este período."));
            if (data.reader_count > data.readers.length) content.append(el("p", `Mostrando ${data.readers.length} de ${data.reader_count} lectores.`));
            content.append(el("p", "Sólo tú ves esta lista. Quien activa «Ocultar mis lecturas» aparece como visitante sin cuenta.", "activity-explanation"));
          }
          content.append(el("h3", "Quiénes han comentado"));
          const people = el("ul", null, "activity-people");
          for (const person of data.participants || []) {
            const row = el("li"), initials = person.name.trim().split(/\s+/).slice(0, 2).map(s => [...s][0] || "").join("");
            const avatar = el("span", initials || "?", "activity-avatar"); avatar.setAttribute("aria-hidden", "true");
            row.append(avatar, el("span", person.name), el("small", person.verified ? "Cuenta verificada" : "Invitado")); people.append(row);
          }
          content.append(people);
          if (!data.participant_count) content.append(el("p", "Todavía no hay participantes en los comentarios que puedes ver."));
          if (data.participant_count > (data.participants || []).length) content.append(el("p", `Mostrando ${data.participants.length} de ${data.participant_count} participantes.`));
          content.append(el("p", `${count(data.comments)} hilos · ${count(data.messages)} comentarios y respuestas. Se excluyen notas privadas y conversaciones eliminadas.`, "activity-explanation"));
          if (data.owner) {
            const sharing = el("label", null, "activity-sharing"), input = el("input"); input.type = "checkbox"; input.checked = data.shared;
            sharing.append(input, el("span", "Mostrar esta actividad a quienes pueden leer el artefacto"));
            input.onchange = async () => {
              input.disabled = true;
              try {
                await api(`/api/artifacts/${current().id}/activity`, {method:"PUT", body:JSON.stringify({shared:input.checked})});
                status.textContent = input.checked ? "Actividad visible para los lectores autorizados." : "Actividad visible sólo para ti.";
                await refresh();
              } catch (error) { input.checked = !input.checked; status.textContent = error.message; }
              finally { input.disabled = false; }
            };
            content.append(sharing);
          }
          status.textContent = "";
        } catch (error) { if (ticket === request) status.textContent = error.message; }
      }
      period.onchange = load;
      await load();
    }
    async function handle(op, data) {
      if (op === "controls-ready") {
        document.querySelector("#reader-dock").hidden = true;
        return { ok: true };
      }
      if (op === "preferences") return preferences(data);
      if (op !== "action") throw Error("Acción desconocida.");
      switch (data?.name) {
        case "share":
          if (current().permissions.manage) {
            await share(current().id);
          } else {
            const { body, status } = dialog("Compartir enlace");
            body.append(
              el(
                "p",
                "Copiar este enlace conserva los permisos actuales. La otra persona necesitará el acceso correspondiente.",
              ),
              button("Copiar enlace", async () => {
                await copy(location.origin + "/a/" + current().id);
                status.textContent = "Enlace copiado.";
              }),
            );
          }
          break;
        case "activity":
          await activity();
          break;
        case "menu":
          window.MargenPortalShell?.openMenu();
          break;
        case "login":
          location.assign("/login?next=" + encodeURIComponent(location.pathname + location.search));
          break;
        case "manage":
          if (user()?.id !== current().owner)
            throw Error("Sólo el creador puede gestionar este artefacto.");
          manage();
          break;
        case "edit":
        case "history":
          if (user()?.id !== current().owner)
            throw Error("Sólo el creador puede editar y revisar el historial.");
          await (data.name === "edit" ? edit?.() : history?.());
          break;
        case "bundle":
          await bundle();
          break;
        case "related":
          await related();
          break;
        case "search":
          await search();
          break;
        case "review":
          await fallbackReview();
          break;
        case "comment":
        case "note":
          comment(data.name);
          break;
        default:
          throw Error("Acción no disponible.");
      }
      return { ok: true };
    }
    return { handle, settings, bundle };
  },
};
