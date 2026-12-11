/* Shared, dependency-free interface primitives. Decorative SVG never carries the accessible name. */
(() => {
  "use strict";
  if (window.BottifactUI) return;
  // ICONS START
  const paths = {"appearance":"<circle cx=\"12\" cy=\"12\" r=\"8.5\"/><path d=\"M12 3.5v17M12 7.5h5M12 12h7.5M12 16.5h5\"/>","agent":"<path d=\"m8 9-3 3 3 3M16 9l3 3-3 3M13.5 6l-3 12\"/>","archive":"<rect x=\"3\" y=\"4\" width=\"18\" height=\"4\" rx=\"1\"/><path d=\"M5 8v11a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8M10 12h4\"/>","arrow":"<path d=\"M5 12h14m-5-5 5 5-5 5\"/>","back":"<path d=\"M19 12H5m5-5-5 5 5 5\"/>","bell":"<path d=\"M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15ZM10 21h4\"/>","bookmark":"<path d=\"M6 4h12v16l-6-4-6 4Z\"/>","cards":"<rect x=\"4\" y=\"4\" width=\"16\" height=\"6\" rx=\"1.5\"/><rect x=\"4\" y=\"14\" width=\"16\" height=\"6\" rx=\"1.5\"/>","chart":"<path d=\"M4 4v16h16M8 16v-4M12 16V8M16 16v-6\"/>","check":"<path d=\"m5 12 4.5 4.5L19 7\"/>","chevron-down":"<path d=\"m7 10 5 5 5-5\"/>","chevron-up":"<path d=\"m7 14 5-5 5 5\"/>","clock":"<circle cx=\"12\" cy=\"12\" r=\"8.5\"/><path d=\"M12 7.5V12l3 2\"/>","close":"<path d=\"M6.5 6.5l11 11M6.5 17.5l11-11\"/>","columns":"<rect x=\"3.5\" y=\"4\" width=\"17\" height=\"16\" rx=\"1.5\"/><path d=\"M9.5 4v16M14.5 4v16\"/>","comment":"<path d=\"M20 11.5a7.5 7.5 0 0 1-11 6.6L4 19.5l1.4-4.6A7.5 7.5 0 1 1 20 11.5Z\"/>","copy":"<rect x=\"8.5\" y=\"8.5\" width=\"11\" height=\"11\" rx=\"1.5\"/><path d=\"M15.5 8.5V6a1.5 1.5 0 0 0-1.5-1.5H6A1.5 1.5 0 0 0 4.5 6v8A1.5 1.5 0 0 0 6 15.5h2.5\"/>","download":"<path d=\"M12 4v11m-4.5-4.5L12 15l4.5-4.5M5 19.5h14\"/>","edit":"<path d=\"M14.5 5.5l4 4M5 19l1-4.5L15.5 5a1.4 1.4 0 0 1 2 0l1.5 1.5a1.4 1.4 0 0 1 0 2L9.5 18Z\"/>","expand":"<path d=\"M9 4H4v5M15 4h5v5M4 15v5h5M20 15v5h-5\"/>","filter":"<path d=\"M4 7h16M7 12h10M10 17h4\"/>","folder":"<path d=\"M4 6.5A1.5 1.5 0 0 1 5.5 5H10l2 2.5h6.5A1.5 1.5 0 0 1 20 9v9.5a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 18.5Z\"/>","globe":"<circle cx=\"12\" cy=\"12\" r=\"8.5\"/><path d=\"M3.5 12h17M12 3.5c-4 4.5-4 12.5 0 17M12 3.5c4 4.5 4 12.5 0 17\"/>","graph":"<circle cx=\"6.5\" cy=\"7\" r=\"2.5\"/><circle cx=\"17.5\" cy=\"10\" r=\"2.5\"/><circle cx=\"9.5\" cy=\"18\" r=\"2.5\"/><path d=\"m9 7.7 6 1.6M7.3 9.4l1.4 6.2M15.6 11.7l-4.2 4.6\"/>","grid":"<rect x=\"4\" y=\"4\" width=\"6.5\" height=\"6.5\" rx=\"1.5\"/><rect x=\"13.5\" y=\"4\" width=\"6.5\" height=\"6.5\" rx=\"1.5\"/><rect x=\"4\" y=\"13.5\" width=\"6.5\" height=\"6.5\" rx=\"1.5\"/><rect x=\"13.5\" y=\"13.5\" width=\"6.5\" height=\"6.5\" rx=\"1.5\"/>","heart":"<path d=\"M12 19.5s-7-4.3-7-9.5a3.8 3.8 0 0 1 7-2.2 3.8 3.8 0 0 1 7 2.2c0 5.2-7 9.5-7 9.5Z\"/>","key":"<circle cx=\"8.5\" cy=\"8.5\" r=\"4\"/><path d=\"m11.5 11.5 8 8M16.5 16.5l2-2M14 14l2-2\"/>","link":"<path d=\"M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1\"/>","list":"<path d=\"M9 7h11M9 12h11M9 17h11\"/><path d=\"M4.5 7h.5M4.5 12h.5M4.5 17h.5\"/>","lock":"<rect x=\"5\" y=\"10.5\" width=\"14\" height=\"9.5\" rx=\"2\"/><path d=\"M8 10.5V8a4 4 0 0 1 8 0v2.5\"/>","logout":"<path d=\"M10 4.5H5.5a1 1 0 0 0-1 1v13a1 1 0 0 0 1 1H10M11 12h9m-3.5-3.5L20 12l-3.5 3.5\"/>","mail":"<rect x=\"3.5\" y=\"5.5\" width=\"17\" height=\"13\" rx=\"2\"/><path d=\"m4.5 7 7.5 6 7.5-6\"/>","more":"<circle cx=\"6\" cy=\"12\" r=\".9\"/><circle cx=\"12\" cy=\"12\" r=\".9\"/><circle cx=\"18\" cy=\"12\" r=\".9\"/>","note":"<path d=\"M13.5 4H7a1.5 1.5 0 0 0-1.5 1.5v13A1.5 1.5 0 0 0 7 20h10a1.5 1.5 0 0 0 1.5-1.5V9Z\"/><path d=\"M13.5 4v5h5M9 13h6M9 16.5h4\"/>","peek":"<path d=\"M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Z\"/><circle cx=\"12\" cy=\"12\" r=\"2.5\"/>","plus":"<path d=\"M12 5v14M5 12h14\"/>","print":"<path d=\"M7 9V4h10v5M7 17H4.5V9.5h15V17H17M7 14h10v6H7Z\"/>","refresh":"<path d=\"M19.5 12a7.5 7.5 0 1 1-2.2-5.3M19.5 4.5v4h-4\"/>","review":"<path d=\"M9 7h11M9 12h11M9 17h11M4.5 7h.5M4.5 12h.5M4.5 17h.5\"/>","search":"<circle cx=\"10.5\" cy=\"10.5\" r=\"6\"/><path d=\"m15 15 5 5\"/>","settings":"<path d=\"M4 6h10M18 6h2M4 12h4M12 12h8M4 18h10M18 18h2\"/><circle cx=\"16\" cy=\"6\" r=\"2\"/><circle cx=\"10\" cy=\"12\" r=\"2\"/><circle cx=\"16\" cy=\"18\" r=\"2\"/>","share":"<path d=\"M12 4v11M8 8l4-4 4 4M5 13v5.5A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5V13\"/>","sidebar":"<rect x=\"3.5\" y=\"4.5\" width=\"17\" height=\"15\" rx=\"2.5\"/><path d=\"M9.5 4.5v15\"/>","star":"<path d=\"m12 4 2.4 5 5.1.6-3.8 3.5 1 5.1L12 15.7l-4.7 2.5 1-5.1-3.8-3.5L9.6 9Z\"/>","table":"<rect x=\"3.5\" y=\"4.5\" width=\"17\" height=\"15\" rx=\"1.5\"/><path d=\"M3.5 9.5h17M3.5 14.5h17M9.5 4.5v15\"/>","terminal":"<path d=\"m5 7 5 5-5 5M12.5 17H19\"/>","up":"<path d=\"M12 19V5m-5 5 5-5 5 5\"/>","upload":"<path d=\"M12 15V4M7.5 8.5 12 4l4.5 4.5M5 19.5h14\"/>","user":"<circle cx=\"12\" cy=\"8.5\" r=\"3.5\"/><path d=\"M5.5 19.5a6.5 6.5 0 0 1 13 0\"/>"};
  // ICONS END
  // One icon set (packages/core/assets/icons.json): 24 grid, 1.5 stroke, shown at 16 px.
  function icon(name) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    for (const [key, value] of Object.entries({ viewBox: "0 0 24 24", width: "16", height: "16", fill: "none", stroke: "currentColor",
      "stroke-width": "1.5", "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true", focusable: "false" }))
      svg.setAttribute(key, value);
    svg.classList.add("bf-ui-icon");
    svg.innerHTML = paths[name] || paths.more;
    return svg;
  }
  function decorate(node, name, iconOnly = false) {
    if (!node || node.querySelector(":scope > .bf-ui-icon")) return node;
    const label = node.getAttribute("aria-label") || node.textContent.trim();
    const text = document.createElement("span");
    text.className = "bf-control-label";
    text.append(...node.childNodes);
    node.append(icon(name), text);
    node.classList.add("bf-control");
    if (iconOnly) {
      node.classList.add("bf-icon-button");
      node.setAttribute("aria-label", label);
      node.title = label;
    }
    return node;
  }
  // IDENTITY START
  const identityMarkup = "<svg class=\"margen-mark\" width=\"30\" height=\"30\" aria-hidden=\"true\" focusable=\"false\" xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 32 32\" fill=\"none\"><g stroke=\"currentColor\" stroke-width=\"1.6\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M16 3 28 10v13l-12 7L4 23V10Z\" stroke-dasharray=\".6 3.2\"/><path d=\"m4 10 12 7 12-7M16 17v13\"/><path d=\"M16 3v13M4 23l12-7 12 7\" opacity=\".35\" stroke-dasharray=\".6 3.2\"/></g></svg>";
  const faviconMarkup = "<link rel=\"icon\" type=\"image/svg+xml\" href=\"data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAzMiAzMiIgZmlsbD0ibm9uZSI+PHN0eWxlPnN2Z3tjb2xvcjojMjgyNzMzfUBtZWRpYShwcmVmZXJzLWNvbG9yLXNjaGVtZTpkYXJrKXtzdmd7Y29sb3I6I2VjZWJmM319PC9zdHlsZT48ZyBzdHJva2U9ImN1cnJlbnRDb2xvciIgc3Ryb2tlLXdpZHRoPSIxLjYiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCI+PHBhdGggZD0iTTE2IDMgMjggMTB2MTNsLTEyIDdMNCAyM1YxMFoiIHN0cm9rZS1kYXNoYXJyYXk9Ii42IDMuMiIvPjxwYXRoIGQ9Im00IDEwIDEyIDcgMTItN00xNiAxN3YxMyIvPjxwYXRoIGQ9Ik0xNiAzdjEzTTQgMjNsMTItNyAxMiA3IiBvcGFjaXR5PSIuMzUiIHN0cm9rZS1kYXNoYXJyYXk9Ii42IDMuMiIvPjwvZz48L3N2Zz4K\">";
  // IDENTITY END
  function mount() {
    for (const brand of document.querySelectorAll('.firma-editorial')) {
      if (!brand.querySelector('.marca-firma,img') && /^Margen(?:Cuadernos)?$/.test(brand.textContent.trim())) {
        brand.innerHTML = identityMarkup;
        brand.setAttribute('aria-label', 'Margen · Inicio');
        brand.title = 'Margen';
      }
    }
    if (!document.querySelector('link[rel="icon"]')) document.head.insertAdjacentHTML('beforeend', faviconMarkup);
    if (document.querySelector("[data-bottifact-interface]")) return;
    const style = document.createElement("style");
    style.dataset.bottifactInterface = "";
    style.textContent = `
    .bf-ui-icon{width:16px;height:16px;flex:none;fill:none;stroke:currentColor;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round;vertical-align:middle}
    .bf-control{display:inline-flex!important;align-items:center;justify-content:center;gap:7px;font-family:var(--sans,system-ui);font-weight:500;letter-spacing:0}
    .bf-control[hidden]{display:none!important}.bf-control-label{min-width:0}.bf-icon-button .bf-control-label{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
    .bf-icon-button{width:34px;min-width:34px;padding:0!important}.bf-control:disabled{opacity:.45;cursor:not-allowed;box-shadow:none}
    .bf-control:focus-visible{outline:2px solid var(--foco);outline-offset:3px}
    @media(prefers-reduced-motion:no-preference){.bf-control{transition:background-color 120ms ease-out,border-color 120ms ease-out,color 120ms ease-out,box-shadow 120ms ease-out}.bf-control:active:not(:disabled){transform:translateY(.5px)}}
    @media(pointer:coarse){.bf-control{min-height:44px}.bf-icon-button{min-width:44px}}
    `;
    document.head.append(style);
  }
  window.BottifactUI = { icon, decorate, paths };
  if (document.readyState === "loading")
    document.addEventListener("DOMContentLoaded", mount, { once: true });
  else mount();
})();
