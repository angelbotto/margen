(() => {
  "use strict";
  const $ = (selector) => document.querySelector(selector);
  const { icon, target } = window.MargenAccess;
  const LOGIN = "/login?next=" + encodeURIComponent("/auth/colmena/link");
  try {
    const saved = localStorage.getItem("bottifact-portal-dark");
    document.documentElement.toggleAttribute("data-dark", saved === "true" || (saved === null && matchMedia("(prefers-color-scheme:dark)").matches));
  } catch {}
  $("#appearance").onclick = () => {
    const dark = document.documentElement.toggleAttribute("data-dark");
    try {
      localStorage.setItem("bottifact-portal-dark", String(dark));
    } catch {}
  };
  $("#access-symbol").append(icon("link"));

  async function api(path, body) {
    const response = await fetch(path, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
    let data = {};
    try {
      data = await response.json();
    } catch {}
    if (!response.ok) throw Error(typeof data.detail === "string" ? data.detail : "No pudimos conectar. Intenta de nuevo.");
    return data;
  }
  // Names come from another service: always text, never HTML.
  function person(box, where, name, email) {
    const text = document.createElement("span");
    const [label, title, detail] = ["small", "b", "small"].map((tag) => document.createElement(tag));
    label.textContent = where;
    title.textContent = name || email || "Sin nombre";
    detail.textContent = name ? email : "";
    text.append(label, title, detail);
    box.replaceChildren(icon("user"), text);
  }
  function stop(message) {
    $("#link-description").textContent = message;
    $("#link-pair").hidden = $("#link-actions").hidden = true;
    $("#link-skip").textContent = "Ir a Margen";
  }
  async function busy(button, work) {
    button.disabled = true;
    $("#message").textContent = "";
    try {
      await work();
    } catch (error) {
      $("#message").textContent = error.message;
      button.disabled = false;
    }
  }
  api("/api/auth/colmena/pending")
    .then((pending) => {
      const { account } = pending;
      const next = target(pending.next);
      $("#link-description").textContent = "Así podrás entrar a Margen desde Colmena sin escribir un código.";
      person($("#link-from"), "Tu cuenta de Colmena · espacio " + pending.espacio, pending.name, pending.email);
      if (account) person($("#link-to"), "Se conecta a tu cuenta de Margen", account.name, account.email);
      else person($("#link-to"), "Tu cuenta de Margen", "Aún no has entrado", "Entra y vuelves a esta página.");
      $("#link-skip").href = next;
      $("#link-confirm").hidden = $("#link-switch").hidden = !account;
      $("#link-login").hidden = !!account;
      $("#link-login").href = LOGIN;
      $("#link-pair").hidden = $("#link-actions").hidden = false;
      $("#link-confirm").onclick = () =>
        busy($("#link-confirm"), async () => {
          const result = await api("/api/auth/colmena/link", { id: pending.id, account: account.id });
          location.replace(target(result.next));
        });
      // A new account has no email here, so nothing shared with that address applies to it.
      $("#link-create").hidden = !pending.create;
      $("#link-create").onclick = () =>
        busy($("#link-create"), async () => {
          const result = await api("/api/auth/colmena/create", { id: pending.id });
          location.replace(target(result.next));
        });
      $("#link-switch").onclick = () =>
        busy($("#link-switch"), async () => {
          await api("/api/logout", {});
          location.replace(LOGIN);
        });
    })
    .catch((error) => stop(error.message))
    .finally(() => $("#link-card").removeAttribute("aria-busy"));
})();
