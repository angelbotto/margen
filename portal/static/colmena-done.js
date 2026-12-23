(() => {
  "use strict";
  try {
    const saved = localStorage.getItem("bottifact-portal-dark");
    document.documentElement.toggleAttribute("data-dark", saved === "true" || (saved === null && matchMedia("(prefers-color-scheme:dark)").matches));
  } catch {}
  // Browsers only allow this in a window another page opened; otherwise the text stays.
  window.close();
})();
