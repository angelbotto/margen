/* Shared reader shell. Hosts negotiate capabilities; document HTML never receives credentials. */
(() => {
  "use strict";
  if (window.BottifactReaderControls) return;
  window.BottifactReaderControls = { version: 1 };
  function mount() {
    if (document.querySelector(".bottifact-toolbar")) return;
    const bridge = window.BottifactReviewBridge;
    const appearance = document.querySelector("[data-apariencia-menu]");
    const review = document.querySelector(".revision-barra");
    if (!bridge && !appearance && !review) return;
    const make = (tag, text, cls) => {
      const e = document.createElement(tag);
      if (text) e.textContent = text;
      if (cls) e.className = cls;
      return e;
    };
    // ICONS START
    const icons = {"appearance":"<circle cx=\"12\" cy=\"12\" r=\"8.5\"/><path d=\"M12 3.5v17M12 7.5h5M12 12h7.5M12 16.5h5\"/>","agent":"<path d=\"m8 9-3 3 3 3M16 9l3 3-3 3M13.5 6l-3 12\"/>","archive":"<rect x=\"3\" y=\"4\" width=\"18\" height=\"4\" rx=\"1\"/><path d=\"M5 8v11a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8M10 12h4\"/>","arrow":"<path d=\"M5 12h14m-5-5 5 5-5 5\"/>","back":"<path d=\"M19 12H5m5-5-5 5 5 5\"/>","bell":"<path d=\"M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15ZM10 21h4\"/>","bookmark":"<path d=\"M6 4h12v16l-6-4-6 4Z\"/>","cards":"<rect x=\"4\" y=\"4\" width=\"16\" height=\"6\" rx=\"1.5\"/><rect x=\"4\" y=\"14\" width=\"16\" height=\"6\" rx=\"1.5\"/>","chart":"<path d=\"M4 4v16h16M8 16v-4M12 16V8M16 16v-6\"/>","check":"<path d=\"m5 12 4.5 4.5L19 7\"/>","chevron-down":"<path d=\"m7 10 5 5 5-5\"/>","chevron-up":"<path d=\"m7 14 5-5 5 5\"/>","clock":"<circle cx=\"12\" cy=\"12\" r=\"8.5\"/><path d=\"M12 7.5V12l3 2\"/>","close":"<path d=\"M6.5 6.5l11 11M6.5 17.5l11-11\"/>","columns":"<rect x=\"3.5\" y=\"4\" width=\"17\" height=\"16\" rx=\"1.5\"/><path d=\"M9.5 4v16M14.5 4v16\"/>","comment":"<path d=\"M20 11.5a7.5 7.5 0 0 1-11 6.6L4 19.5l1.4-4.6A7.5 7.5 0 1 1 20 11.5Z\"/>","copy":"<rect x=\"8.5\" y=\"8.5\" width=\"11\" height=\"11\" rx=\"1.5\"/><path d=\"M15.5 8.5V6a1.5 1.5 0 0 0-1.5-1.5H6A1.5 1.5 0 0 0 4.5 6v8A1.5 1.5 0 0 0 6 15.5h2.5\"/>","download":"<path d=\"M12 4v11m-4.5-4.5L12 15l4.5-4.5M5 19.5h14\"/>","edit":"<path d=\"M14.5 5.5l4 4M5 19l1-4.5L15.5 5a1.4 1.4 0 0 1 2 0l1.5 1.5a1.4 1.4 0 0 1 0 2L9.5 18Z\"/>","expand":"<path d=\"M9 4H4v5M15 4h5v5M4 15v5h5M20 15v5h-5\"/>","filter":"<path d=\"M4 7h16M7 12h10M10 17h4\"/>","folder":"<path d=\"M4 6.5A1.5 1.5 0 0 1 5.5 5H10l2 2.5h6.5A1.5 1.5 0 0 1 20 9v9.5a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 18.5Z\"/>","globe":"<circle cx=\"12\" cy=\"12\" r=\"8.5\"/><path d=\"M3.5 12h17M12 3.5c-4 4.5-4 12.5 0 17M12 3.5c4 4.5 4 12.5 0 17\"/>","graph":"<circle cx=\"6.5\" cy=\"7\" r=\"2.5\"/><circle cx=\"17.5\" cy=\"10\" r=\"2.5\"/><circle cx=\"9.5\" cy=\"18\" r=\"2.5\"/><path d=\"m9 7.7 6 1.6M7.3 9.4l1.4 6.2M15.6 11.7l-4.2 4.6\"/>","grid":"<rect x=\"4\" y=\"4\" width=\"6.5\" height=\"6.5\" rx=\"1.5\"/><rect x=\"13.5\" y=\"4\" width=\"6.5\" height=\"6.5\" rx=\"1.5\"/><rect x=\"4\" y=\"13.5\" width=\"6.5\" height=\"6.5\" rx=\"1.5\"/><rect x=\"13.5\" y=\"13.5\" width=\"6.5\" height=\"6.5\" rx=\"1.5\"/>","heart":"<path d=\"M12 19.5s-7-4.3-7-9.5a3.8 3.8 0 0 1 7-2.2 3.8 3.8 0 0 1 7 2.2c0 5.2-7 9.5-7 9.5Z\"/>","key":"<circle cx=\"8.5\" cy=\"8.5\" r=\"4\"/><path d=\"m11.5 11.5 8 8M16.5 16.5l2-2M14 14l2-2\"/>","link":"<path d=\"M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1\"/>","list":"<path d=\"M9 7h11M9 12h11M9 17h11\"/><path d=\"M4.5 7h.5M4.5 12h.5M4.5 17h.5\"/>","lock":"<rect x=\"5\" y=\"10.5\" width=\"14\" height=\"9.5\" rx=\"2\"/><path d=\"M8 10.5V8a4 4 0 0 1 8 0v2.5\"/>","logout":"<path d=\"M10 4.5H5.5a1 1 0 0 0-1 1v13a1 1 0 0 0 1 1H10M11 12h9m-3.5-3.5L20 12l-3.5 3.5\"/>","mail":"<rect x=\"3.5\" y=\"5.5\" width=\"17\" height=\"13\" rx=\"2\"/><path d=\"m4.5 7 7.5 6 7.5-6\"/>","more":"<circle cx=\"6\" cy=\"12\" r=\".9\"/><circle cx=\"12\" cy=\"12\" r=\".9\"/><circle cx=\"18\" cy=\"12\" r=\".9\"/>","note":"<path d=\"M13.5 4H7a1.5 1.5 0 0 0-1.5 1.5v13A1.5 1.5 0 0 0 7 20h10a1.5 1.5 0 0 0 1.5-1.5V9Z\"/><path d=\"M13.5 4v5h5M9 13h6M9 16.5h4\"/>","peek":"<path d=\"M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Z\"/><circle cx=\"12\" cy=\"12\" r=\"2.5\"/>","plus":"<path d=\"M12 5v14M5 12h14\"/>","print":"<path d=\"M7 9V4h10v5M7 17H4.5V9.5h15V17H17M7 14h10v6H7Z\"/>","refresh":"<path d=\"M19.5 12a7.5 7.5 0 1 1-2.2-5.3M19.5 4.5v4h-4\"/>","review":"<path d=\"M9 7h11M9 12h11M9 17h11M4.5 7h.5M4.5 12h.5M4.5 17h.5\"/>","search":"<circle cx=\"10.5\" cy=\"10.5\" r=\"6\"/><path d=\"m15 15 5 5\"/>","settings":"<path d=\"M4 6h10M18 6h2M4 12h4M12 12h8M4 18h10M18 18h2\"/><circle cx=\"16\" cy=\"6\" r=\"2\"/><circle cx=\"10\" cy=\"12\" r=\"2\"/><circle cx=\"16\" cy=\"18\" r=\"2\"/>","share":"<path d=\"M12 4v11M8 8l4-4 4 4M5 13v5.5A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5V13\"/>","sidebar":"<rect x=\"3.5\" y=\"4.5\" width=\"17\" height=\"15\" rx=\"2.5\"/><path d=\"M9.5 4.5v15\"/>","star":"<path d=\"m12 4 2.4 5 5.1.6-3.8 3.5 1 5.1L12 15.7l-4.7 2.5 1-5.1-3.8-3.5L9.6 9Z\"/>","table":"<rect x=\"3.5\" y=\"4.5\" width=\"17\" height=\"15\" rx=\"1.5\"/><path d=\"M3.5 9.5h17M3.5 14.5h17M9.5 4.5v15\"/>","terminal":"<path d=\"m5 7 5 5-5 5M12.5 17H19\"/>","up":"<path d=\"M12 19V5m-5 5 5-5 5 5\"/>","upload":"<path d=\"M12 15V4M7.5 8.5 12 4l4.5 4.5M5 19.5h14\"/>","user":"<circle cx=\"12\" cy=\"8.5\" r=\"3.5\"/><path d=\"M5.5 19.5a6.5 6.5 0 0 1 13 0\"/>"};
    // ICONS END
    const style = make("style");
    style.dataset.bottifactControls = "";
    // Fallbacks are system colors (theme-aware, no fixed hex) for documents without the Margen palette.
    style.textContent = `
    .bottifact-toolbar{position:fixed;bottom:max(16px,env(safe-area-inset-bottom));left:0;right:0;width:max-content;margin-inline:auto;z-index:130;display:flex;align-items:center;gap:3px;padding:7px;border:1px solid color-mix(in srgb,var(--tinta, CanvasText) 13%,transparent);border-radius:17px;background:var(--papel, Canvas);color:var(--tinta, CanvasText);box-shadow:0 2px 5px color-mix(in srgb,var(--sombra-tinta) 3.5%,transparent),0 12px 32px color-mix(in srgb,var(--sombra-tinta) 7.8%,transparent),0 0 0 1px color-mix(in srgb,var(--papel, Canvas) 70%,transparent) inset;font:13px/1.45 var(--sans,system-ui)}
    .bottifact-toolbar>button,.bottifact-toolbar>details>summary,.bottifact-toolbar .apariencia-menu>summary{position:relative;display:grid;place-items:center;width:40px;height:40px;min-width:40px;min-height:40px;padding:0;border:0;border-radius:10px;background:transparent;color:var(--tinta-2, GrayText);cursor:pointer;list-style:none;margin:0;box-shadow:none}
    .bottifact-toolbar svg{width:16px;height:16px;fill:none;stroke:currentColor;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}
    .bottifact-toolbar .bf-dock-divider{width:1px;height:22px;margin-inline:4px;background:var(--linea, GrayText)}
    .bottifact-toolbar>details[open]>summary,.bottifact-toolbar>button[aria-pressed=true]{color:var(--foco, Highlight);background:color-mix(in srgb,var(--foco, Highlight) 10%,var(--papel, Canvas))}
    .bottifact-toolbar>button:disabled{opacity:.38;cursor:not-allowed}
    @media(hover:hover){.bottifact-toolbar>button:hover:not(:disabled),.bottifact-toolbar>details>summary:hover{background:var(--panel, Canvas);color:var(--tinta, CanvasText)}}
    .bottifact-toolbar :focus-visible{outline:2px solid var(--foco, Highlight);outline-offset:3px}
    .bottifact-toolbar>details,.bottifact-toolbar>.apariencia-menu{position:static;margin:0}.bottifact-toolbar summary::-webkit-details-marker{display:none}
    .bottifact-toolbar .bf-menu{position:absolute;bottom:65px;left:50%;transform:translateX(-50%);width:min(300px,calc(100vw - 24px));max-height:min(60dvh,480px);overflow:auto;background:var(--papel, Canvas);border:1px solid var(--linea, GrayText);border-radius:13px;box-shadow:0 4px 8px color-mix(in srgb,var(--sombra-tinta) 3.1%,transparent),0 16px 48px color-mix(in srgb,var(--sombra-tinta) 11%,transparent);padding:6px;color:inherit}
    .bottifact-toolbar .bf-menu button{display:flex;width:100%;align-items:center;justify-content:flex-start;gap:10px;text-align:left;padding:10px 11px;border:0;border-radius:7px;background:transparent;color:inherit;font:inherit;min-height:38px;box-shadow:none}
    .bottifact-toolbar .bf-menu button:hover:not(:disabled){background:var(--panel, Canvas)}.bottifact-toolbar .bf-menu button:disabled{opacity:.4;cursor:not-allowed}
    .bottifact-toolbar .bf-menu button svg{width:16px;height:16px;color:var(--tinta-2, GrayText)}.bottifact-toolbar .bf-menu p{margin:8px 11px;font-size:11px;line-height:1.5;color:var(--tinta-2, GrayText)}
    .bottifact-toolbar .bf-menu-heading{font-size:11px;font-weight:600;color:var(--tinta-2, GrayText);padding:8px 11px 5px}
    .bottifact-toolbar [hidden]{display:none!important}.bottifact-controls-ready .revision-barra{display:none!important}
    .bf-dock-tooltip{position:fixed;z-index:160;max-width:calc(100vw - 24px);pointer-events:none;border-radius:7px;padding:7px 10px;background:var(--tinta, CanvasText);color:var(--papel, Canvas);font:500 12px/1.3 var(--sans,system-ui);box-shadow:0 3px 12px color-mix(in srgb,var(--sombra-tinta) 13.3%,transparent);white-space:nowrap}
    .bf-controls-status{position:fixed;bottom:max(20px,env(safe-area-inset-bottom));left:50%;transform:translateX(-50%);z-index:131;max-width:min(440px,calc(100vw - 32px));padding:10px 14px;border-radius:10px;background:var(--papel, Canvas);color:var(--tinta, CanvasText);border:1px solid var(--linea, GrayText);box-shadow:0 3px 16px color-mix(in srgb,var(--sombra-tinta) 6.7%,transparent);font:13px/1.4 var(--sans,system-ui)}.bf-controls-status:empty{display:none}
    .bottifact-controls-ready .revision-panel-v2[open]{position:fixed;inset:64px 12px 12px auto;margin:0;width:min(460px,calc(100vw - 24px));max-width:calc(100vw - 24px);height:auto;max-height:calc(100dvh - 76px);resize:horizontal;overflow:auto;border-radius:16px;padding:22px;border-color:var(--linea, GrayText);box-shadow:0 16px 64px color-mix(in srgb,var(--sombra-tinta) 13.3%,transparent)}.bottifact-controls-ready .revision-panel-v2::backdrop{background:color-mix(in srgb,var(--sombra-tinta) 13.3%,transparent)}
    .bf-theme-favorite{margin:8px 0!important;width:auto!important;font-size:12px!important;min-height:34px;border:0!important;background:transparent!important}.bf-theme-hint{font-size:12px;color:var(--tinta-2, GrayText)}
    @media(prefers-reduced-motion:no-preference){.bottifact-toolbar>button,.bottifact-toolbar>details>summary{transition:background-color 120ms ease-out,color 120ms ease-out}.bottifact-toolbar>button:active:not(:disabled),.bottifact-toolbar>details>summary:active{transform:scale(.95)}}
    @media(max-width:540px){.bottifact-toolbar{bottom:max(10px,env(safe-area-inset-bottom));max-width:calc(100vw - 16px);padding:5px;gap:0;border-radius:16px}.bottifact-toolbar>button,.bottifact-toolbar>details>summary,.bottifact-toolbar .apariencia-menu>summary{width:44px;height:44px;min-width:44px}.bottifact-toolbar .bf-dock-divider{margin-inline:2px;height:20px}.bottifact-controls-ready .revision-panel-v2[open]{inset:auto 8px max(8px,env(safe-area-inset-bottom)) 8px;width:calc(100vw - 16px);max-height:75dvh;resize:none}.bf-controls-status{bottom:max(12px,env(safe-area-inset-bottom))}}
    /* Editorial chrome is isolated from legacy decks' broad nav/button rules. */
    nav.bottifact-toolbar{inset:auto 0 max(18px,env(safe-area-inset-bottom));height:auto;min-height:0;max-height:none;width:max-content;max-width:calc(100vw - 24px);margin:0 auto;padding:6px;gap:2px;flex-direction:row;flex-wrap:nowrap;transform:none;letter-spacing:normal;text-transform:none;border:1px solid color-mix(in srgb,var(--tinta, CanvasText) 18%,transparent);border-radius:12px;background:var(--papel, Canvas);box-shadow:0 2px 4px color-mix(in srgb,var(--sombra-tinta) 2.4%,transparent),0 8px 28px color-mix(in srgb,var(--sombra-tinta) 8.6%,transparent);isolation:isolate}
    nav.bottifact-toolbar::before{content:"";position:absolute;inset:-5px;pointer-events:none;border:1px dotted color-mix(in srgb,var(--tinta, CanvasText) 23%,transparent);border-radius:16px;mask-image:linear-gradient(110deg,black,transparent 35%,transparent 65%,black)}
    .bottifact-toolbar>details{padding:0;border:0;border-radius:0;background:transparent;color:inherit;box-shadow:none;float:none}
    .bottifact-toolbar>details+details{border-left:1px dotted var(--linea, GrayText);padding-left:3px;margin-left:3px}
    .bottifact-toolbar>details>summary,.bottifact-toolbar .apariencia-menu>summary{width:auto;min-width:0;max-width:none;height:44px;min-height:44px;padding:8px 13px;display:flex;flex-direction:row;gap:9px;border-radius:7px;letter-spacing:0;text-transform:none;line-height:1;color:var(--tinta-2, GrayText)}
    .bf-tool-label{font:500 12px/1.2 var(--sans,system-ui);white-space:nowrap;letter-spacing:0;text-transform:none}
    .bottifact-toolbar>details>summary.bf-tool-active,.bottifact-toolbar>details[open]>summary{color:var(--tinta, CanvasText);background:var(--panel, Canvas);box-shadow:inset 0 -2px var(--marcador, var(--foco, Highlight))}
    .bottifact-toolbar [data-review-tool]>summary .bf-review-count{position:relative;inset:auto;order:3;display:grid;place-items:center;min-width:18px;height:18px;padding:0 4px;border:0;border-radius:5px;background:var(--tinta, CanvasText);color:var(--papel, Canvas);font:500 10px/1 var(--mono,monospace)}
    .bottifact-toolbar .bf-menu{bottom:calc(100% + 12px);padding:8px;border-radius:10px;border-color:var(--linea, GrayText);background:var(--papel, Canvas)}
    .bottifact-toolbar .bf-menu-heading{font:500 11px/1.4 var(--mono,monospace);letter-spacing:.02em;border-bottom:1px dotted var(--linea, GrayText);margin:0 5px 5px;padding:7px 5px 10px}
    @media(max-width:540px){nav.bottifact-toolbar{bottom:max(12px,env(safe-area-inset-bottom));padding:5px}.bottifact-toolbar>details>summary,.bottifact-toolbar .apariencia-menu>summary{position:relative;min-width:79px;height:48px;padding:5px 7px;flex-direction:column;gap:4px}.bf-tool-label{font-size:10px}.bottifact-toolbar [data-review-tool]>summary .bf-review-count{position:absolute;top:1px;right:14px;min-width:15px;height:15px;font-size:9px;box-shadow:0 0 0 2px var(--papel, Canvas)}}
    .bottifact-toolbar .bf-menu{width:min(340px,calc(100vw - 24px));padding:8px;border-radius:14px;box-shadow:0 4px 12px color-mix(in srgb,var(--sombra-tinta) 3.1%,transparent),0 18px 60px color-mix(in srgb,var(--sombra-tinta) 12.5%,transparent)}
    .bottifact-toolbar .bf-menu button{min-height:44px;border-radius:8px;gap:12px;padding:11px 12px}
    .bottifact-toolbar .bf-menu button svg{flex:none;align-self:center;width:18px;height:18px}
    .bottifact-toolbar .bf-menu-heading{font:600 10px/1.4 var(--sans,system-ui);letter-spacing:.04em;padding:9px 8px;border:0;margin:0;color:var(--tinta-2, GrayText)}
    .bottifact-toolbar .bf-menu-heading:not(:first-child){border-top:1px solid var(--linea, GrayText);margin-top:5px;padding-top:14px}
    .bf-favorites-row{display:flex;justify-content:space-between;align-items:center;gap:6px;margin:4px 0}
    .bf-favorites-row .bf-theme-favorite{margin:0!important;padding:6px 9px!important;border-radius:7px!important}
    .bf-favorites-row [aria-pressed=true]{background:var(--panel, Canvas)!important;color:var(--tinta, CanvasText)!important}
    .bottifact-toolbar .apariencia-panel{width:min(400px,calc(100vw - 24px));padding:18px;border-radius:16px;box-shadow:0 4px 12px color-mix(in srgb,var(--sombra-tinta) 3.1%,transparent),0 18px 60px color-mix(in srgb,var(--sombra-tinta) 12.5%,transparent)}
    .bottifact-toolbar .apariencia-colores{max-height:min(38dvh,340px);gap:3px}
    .bottifact-toolbar .apariencia-colores label{border:1px solid transparent!important;border-radius:9px;padding:9px!important;min-height:56px}
    .bottifact-toolbar .apariencia-colores label:has(:checked){outline:0!important;border-color:var(--linea-fuerte,var(--linea, GrayText))!important;background:var(--panel, Canvas)!important}
    .bottifact-toolbar .apariencia-colores label small{font-size:11px}
    .bottifact-toolbar .apariencia-pestanas{padding:4px;border-radius:9px;margin-bottom:16px}
    .bottifact-toolbar .apariencia-pestanas button{font-size:12px;min-height:35px;border-radius:6px}
    .bottifact-toolbar .apariencia-filtros{grid-template-columns:minmax(0,1fr) 120px;gap:10px}
    .bottifact-toolbar .apariencia-modos{margin-bottom:14px}
    @media(max-width:540px){.bottifact-toolbar .apariencia-panel{padding:15px}.bottifact-toolbar .apariencia-colores{max-height:32dvh}}
    .bf-topbar{transition:transform 180ms ease-out}.bf-topbar.bf-oculta{transform:translateY(-100%)}
    @media(prefers-reduced-motion:reduce){.bf-topbar{transition:none}}
    .bf-topbar-propia{position:fixed;inset:0 0 auto;z-index:130;height:52px;display:flex;align-items:center;gap:12px;padding:0 max(16px,env(safe-area-inset-right)) 0 max(16px,env(safe-area-inset-left));background:color-mix(in srgb,var(--papel, Canvas) 90%,transparent);-webkit-backdrop-filter:blur(12px);backdrop-filter:blur(12px);border-bottom:1px solid color-mix(in srgb,var(--linea, GrayText) 70%,transparent);color:var(--tinta, CanvasText);font:13px/1 var(--sans,system-ui)}
    .bf-topbar-propia.bf-topbar-flotante{inset:max(12px,env(safe-area-inset-top)) max(12px,env(safe-area-inset-right)) auto auto;height:auto;padding:4px;border:1px solid var(--linea, GrayText);border-radius:12px;box-shadow:0 4px 18px color-mix(in srgb,var(--sombra-tinta) 7.8%,transparent)}.bf-topbar-flotante.bf-oculta{transform:translateY(calc(-100% - 24px))}
    /* Opaque and without a backdrop filter: a filter would become the containing block of the fixed menus and clip them. */
    .bf-topbar-propia.bf-topbar-flotante{background:var(--papel, Canvas);-webkit-backdrop-filter:none;backdrop-filter:none}.bf-topbar-propia[hidden]{display:none!important}
    /* Room after the last line keeps the end of a document readable and its last sections reachable. */
    .bottifact-controls-ready body:has(>main.hoja){padding-bottom:calc(96px + env(safe-area-inset-bottom))}
    /* Thin bar in the manner of Claude's artifact header: mark, title and a "more" menu on the left, Compartir on the right. */
    .barra.capitulos.navegacion-editorial.bf-topbar{align-items:center;min-height:44px;padding-block:0;gap:8px 16px}
    .barra.capitulos.navegacion-editorial.bf-topbar-con-titulo{display:flex;gap:6px;padding-inline:max(16px,env(safe-area-inset-left)) max(16px,env(safe-area-inset-right))}
    .bf-topbar-con-titulo>nav.bottifact-toolbar{display:contents}.bf-topbar-con-titulo>.procedencia{display:none}
    .barra.navegacion-editorial.bf-topbar .firma-editorial{flex:none;align-items:center;margin-right:4px}
    .barra.navegacion-editorial.bf-topbar .firma-editorial svg{width:18px;height:18px}.barra.navegacion-editorial.bf-topbar .firma-editorial img{width:auto;height:18px}.barra.navegacion-editorial.bf-topbar .firma-editorial>span{font-size:17px}
    .bf-topbar-titulo{flex:0 1 auto;min-width:0;max-width:min(56vw,640px);font:400 14px/1.3 var(--sans,system-ui);color:var(--tinta, CanvasText);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .bf-topbar-con-titulo .bf-more{position:relative}.bf-topbar-con-titulo .bottifact-toolbar>details.bf-share{margin-left:auto}
    /* Title and provenance share one cell so swapping them never changes the bar height. */
    .barra.navegacion-editorial.bf-topbar>:is(.bf-topbar-titulo,.procedencia){grid-column:2;grid-row:1}.barra.navegacion-editorial.bf-topbar>.procedencia{justify-self:end}.barra.navegacion-editorial.bf-topbar>.bottifact-toolbar{grid-column:3;grid-row:1}
    .bf-topbar nav.bottifact-toolbar{position:static;inset:auto;justify-self:end;margin:0 0 0 auto;width:auto;max-width:none;padding:0;gap:4px;border:0;border-radius:0;background:transparent;box-shadow:none;isolation:auto}
    .bf-topbar nav.bottifact-toolbar::before{display:none}
    .bf-topbar .bottifact-toolbar>details+details{border:0;padding:0;margin:0}
    .bf-topbar .bottifact-toolbar>details>summary,.bf-topbar .bottifact-toolbar .apariencia-menu>summary{position:relative;display:grid;place-items:center;width:28px;min-width:28px;height:28px;min-height:28px;padding:0;gap:0;flex-direction:row;border-radius:6px;color:var(--tinta-2, GrayText);background:transparent;box-shadow:none}
    .bf-topbar .bottifact-toolbar svg{width:16px;height:16px;stroke-width:1.5}
    /* Chapter bars style every nav button as a tab; the pencil keeps the 28 px icon of its neighbours. */
    html:root .bf-topbar nav.bottifact-toolbar>button.bf-edit{display:grid;place-items:center;align-self:center;width:28px;min-width:28px;height:28px;min-height:28px;padding:0;border:0;border-radius:6px;color:var(--tinta-2, GrayText);background:transparent;box-shadow:none}
    html:root .bf-topbar nav.bottifact-toolbar>button.bf-edit[hidden]{display:none}
    html:root .bf-topbar>button.bf-portal-menu{display:grid;place-items:center;align-self:center;flex:none;width:28px;min-width:28px;height:28px;min-height:28px;margin-right:2px;padding:0;border:0;border-radius:6px;color:var(--tinta-2, GrayText);background:transparent;box-shadow:none}
    html:root .bf-topbar>button.bf-portal-menu svg{width:16px;height:16px}
    html:root .bf-topbar nav.bottifact-toolbar>button.bf-login{align-self:center;height:28px;min-height:28px;padding:0 12px;border:0;border-radius:6px;background:var(--tinta, CanvasText);color:var(--papel, Canvas);font:600 13px/1 var(--sans,system-ui);box-shadow:none}
    html:root .bf-topbar :is(button.bf-portal-menu,button.bf-login)[hidden]{display:none}
    .bf-topbar-con-titulo .bottifact-toolbar>button.bf-edit:not([hidden]){margin-left:auto}.bf-topbar-con-titulo .bottifact-toolbar>button.bf-edit:not([hidden])+details.bf-share{margin-left:0}
    .bf-topbar .bottifact-toolbar>.bf-share>summary{display:inline-flex;align-items:center;justify-content:center;gap:6px;width:auto;height:32px;min-height:32px;padding:0 10px;font:500 13px/1 var(--sans,system-ui)}
    .bf-topbar .bf-tool-label{display:none}.bf-topbar .bf-share .bf-tool-label{display:inline;font:inherit}
    @media(hover:hover){.bf-topbar .bottifact-toolbar>details>summary:hover{background:var(--panel, Canvas);color:var(--tinta, CanvasText)}}
    .bf-topbar .bottifact-toolbar>details>summary.bf-tool-active,.bf-topbar .bottifact-toolbar>details[open]>summary{box-shadow:none;color:var(--tinta, CanvasText);background:var(--panel, Canvas)}
    /* The open-comment count is a dot; the number stays in the accessible name and tooltip. */
    .bf-topbar [data-review-tool]>summary .bf-review-count{position:absolute;inset:3px 3px auto auto;width:7px;min-width:0;height:7px;padding:0;border-radius:50%;background:var(--marcador, var(--foco, Highlight));color:transparent;font-size:0;overflow:hidden;box-shadow:0 0 0 2px var(--papel, Canvas)}
    /* Preferences open from the "more" menu; the original trigger only anchors the panel under the bar. */
    .bf-topbar nav.bottifact-toolbar>.apariencia-menu[data-apariencia-menu]>summary{position:absolute;left:16px;right:auto;bottom:0;width:1px;min-width:0;height:1px;min-height:0;padding:0;border:0;overflow:hidden;clip-path:inset(50%);pointer-events:none}
    .bf-topbar-flotante nav.bottifact-toolbar>.apariencia-menu[data-apariencia-menu]>summary{left:auto;right:0}
    .bf-topbar .bottifact-toolbar .bf-menu{position:fixed;top:50px;bottom:auto;right:12px;left:auto;transform:none;width:min(248px,calc(100vw - 24px));padding:6px;border-radius:12px}
    .bf-topbar-con-titulo .bf-more>.bf-menu{position:absolute;top:calc(100% + 8px);left:-4px;right:auto}
    .bf-topbar-flotante .bottifact-toolbar .bf-menu{top:62px}
    .bf-topbar nav.bottifact-toolbar .bf-menu button{min-height:34px;padding:7px 10px;gap:10px;border-radius:7px;font:400 14px/1.35 var(--sans,system-ui);color:var(--tinta, CanvasText);white-space:nowrap;text-decoration:none}
    .bf-topbar nav.bottifact-toolbar .bf-menu button:hover:not(:disabled){background:var(--panel, Canvas);color:var(--tinta, CanvasText)}
    .bf-topbar nav.bottifact-toolbar .bf-menu button svg{width:16px;height:16px;color:var(--tinta-2, GrayText)}
    .bf-menu-sep{height:1px;margin:5px 4px;background:var(--linea, GrayText)}
    @media(max-width:600px){.barra.capitulos.navegacion-editorial.bf-topbar-con-titulo{gap:2px;padding-inline:max(8px,env(safe-area-inset-left)) max(8px,env(safe-area-inset-right))}.bf-topbar .bottifact-toolbar>details>summary,.bf-topbar .bottifact-toolbar>.bf-share>summary,html:root .bf-topbar nav.bottifact-toolbar>button.bf-edit,html:root .bf-topbar>button.bf-portal-menu{width:40px;min-width:40px;height:40px;min-height:40px;padding:0}.bf-topbar .bf-share .bf-tool-label{display:none}.bf-topbar .bottifact-toolbar .bf-menu,.bf-topbar-con-titulo .bf-more>.bf-menu{position:fixed;top:52px;left:8px;right:8px;width:auto}.bf-topbar nav.bottifact-toolbar .bf-menu button{min-height:44px}.bf-topbar-flotante .bottifact-toolbar .bf-menu{top:calc(env(safe-area-inset-top) + 64px)}}
    @media(max-width:700px){.barra.navegacion-editorial.bf-topbar .procedencia{display:none}}
    /* Chapters stay in the same 44 px row on phones: mark, scrolling chapter tabs, then the tools. */
    @media(max-width:700px){.barra.capitulos.navegacion-editorial.bf-topbar{gap:0 8px;padding-inline:max(12px,env(safe-area-inset-left)) max(8px,env(safe-area-inset-right))}.barra.navegacion-editorial.bf-topbar>.navegacion-scroll{grid-row:1;grid-column:2;align-self:stretch;display:flex;align-items:center;min-width:0}.barra.navegacion-editorial.bf-topbar>.navegacion-scroll nav{flex-wrap:nowrap}}
    @media print{.bf-topbar-propia{display:none!important}}
    @media print{.bottifact-toolbar,.bf-controls-status,.bf-dock-tooltip{display:none!important}}
    /* Reading axes. Without a choice the document keeps its own size, measure, leading and contrast. */
    :root[data-tamano=s]{--escala:.9}:root[data-tamano=l]{--escala:1.12}:root[data-tamano=xl]{--escala:1.25}
    :root[data-medida=narrow]{--medida:28rem}:root[data-medida=wide]{--medida:42rem}
    :root[data-interlineado=tight]{--interlineado:1.45}:root[data-interlineado=loose]{--interlineado:1.9}
    html:root[data-tamano] .hoja:not([data-presentation]){font-size:calc(15.5px * var(--escala))}
    html:root[data-medida] .hoja:not([data-presentation]){--texto:var(--medida)}
    html:root[data-interlineado] .hoja:not([data-presentation]){line-height:var(--interlineado)}
    html:root[data-contraste=alto]{--tinta-2:var(--tinta);--tinta-3:color-mix(in srgb,var(--tinta) 82%,var(--papel));--linea:color-mix(in srgb,var(--tinta) 50%,var(--papel))}
    @media(prefers-contrast:more){html:root:not([data-contraste=normal]){--tinta-2:var(--tinta);--tinta-3:color-mix(in srgb,var(--tinta) 82%,var(--papel));--linea:color-mix(in srgb,var(--tinta) 50%,var(--papel))}}
    .bf-ejes{display:grid;gap:4px;margin:14px 0 0;padding:12px 0 0;border-top:1px solid var(--linea)}
    .bf-eje{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:36px}
    .bf-eje>span{font-size:var(--t-sm);font-weight:var(--peso-medio);color:var(--tinta-2)}
    .bf-segmentos{display:inline-flex;gap:2px;padding:2px;border-radius:8px;background:var(--panel)}
    .bf-segmentos label{position:relative;display:grid;place-items:center;min-width:32px;height:30px;padding:0 9px;border-radius:6px;color:var(--tinta-2);font-size:var(--t-sm);cursor:pointer;line-height:1}
    .bf-segmentos input{position:absolute;inset:0;margin:0;opacity:0;cursor:pointer}
    .bf-segmentos label:has(:checked){background:var(--papel);color:var(--tinta);box-shadow:var(--sombra-1)}
    .bf-segmentos label:has(:focus-visible){outline:2px solid var(--foco);outline-offset:1px}
    .bf-segmentos [data-paso=s]{font-size:.8em}.bf-segmentos [data-paso=l]{font-size:1.1em}.bf-segmentos [data-paso=xl]{font-size:1.25em}
    /* Type pairings as one-line rows: sample in its own face, name, faces in grey; the panel fits without scrolling. */
    .bottifact-toolbar .apariencia-panel .apariencia-estilos{display:grid;grid-template-columns:minmax(0,1fr);gap:1px;max-height:none;overflow:visible;padding:0}
    .bottifact-toolbar .apariencia-panel .apariencia-estilos label{position:relative;display:grid;grid-template-columns:32px minmax(0,1fr);align-items:center;gap:8px;min-height:34px;padding:0 10px;border:0;border-radius:7px;text-align:left;cursor:pointer}
    .bottifact-toolbar .apariencia-panel .apariencia-estilos input{position:absolute;inset:0;width:100%;height:100%;margin:0;opacity:0;cursor:pointer}
    .bottifact-toolbar .apariencia-panel .apariencia-estilos .muestra-letra{font-size:var(--t-md);line-height:1;text-align:left;color:var(--tinta)}
    .bottifact-toolbar .apariencia-panel .apariencia-estilos label>span:last-child{display:flex;align-items:baseline;justify-content:space-between;gap:8px;min-width:0;font-size:var(--t-base);color:var(--tinta)}
    .bottifact-toolbar .apariencia-panel .apariencia-estilos label small{display:inline;font-size:var(--t-xs);color:var(--tinta-3);white-space:nowrap}
    @media(hover:hover){.bottifact-toolbar .apariencia-panel .apariencia-estilos label:hover{background:color-mix(in srgb,var(--panel) 60%,transparent)}}
    .bottifact-toolbar .apariencia-panel .apariencia-estilos label:has(:checked){border:0;outline:0;background:var(--panel)}
    .bottifact-toolbar .apariencia-panel .apariencia-estilos label:has(:checked)>span:last-child{font-weight:var(--peso-medio)}
    .bottifact-toolbar .apariencia-panel .apariencia-estilos label:has(:focus-visible){outline:2px solid var(--foco);outline-offset:-2px}
    .bottifact-toolbar .apariencia-panel [data-preferencia-panel=letras]>fieldset>legend{margin-bottom:6px;font-size:var(--t-xs)}
    .bottifact-toolbar .apariencia-panel .apariencia-muestra{margin-top:10px;padding:10px 2px}
    .bottifact-toolbar .apariencia-panel .apariencia-muestra strong{font-size:var(--t-lg);line-height:1.2}
    .bottifact-toolbar .apariencia-panel .apariencia-muestra :is(strong,p){white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .bottifact-toolbar .apariencia-panel .apariencia-muestra p{margin-top:4px;font-size:var(--t-base);line-height:1.5}
    `;
    document.head.append(style);
    const bar = make("nav", null, "bottifact-toolbar");
    bar.setAttribute("aria-label", "Herramientas del artefacto");
    const status = make("p", null, "bf-controls-status");
    status.setAttribute("role", "status");
    let timer, remote;
    const say = (text) => {
      status.textContent = text;
      clearTimeout(timer);
      timer = setTimeout(() => (status.textContent = ""), 5500);
    };
    const svg = (name) => {
      if (window.BottifactUI) return window.BottifactUI.icon(name);
      const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      s.setAttribute("viewBox", "0 0 24 24");
      s.setAttribute("aria-hidden", "true");
      s.innerHTML = icons[name] || icons.more;
      return s;
    };
    const run = (fn) => async () => {
      try {
        await fn();
      } catch (e) {
        say(e.message || "No se completó la acción.");
      }
    };
    function menu(label, icon) {
      const d = make("details"),
        s = make("summary");
      s.dataset.tooltip = label;
      s.setAttribute("aria-label", label);
      s.append(svg(icon));
      const p = make("div", null, "bf-menu");
      d.append(s, p);
      bar.append(d);
      d.addEventListener("toggle", () => {
        if (d.open)
          for (const other of bar.querySelectorAll(":scope>details[open]"))
            if (other !== d) other.open = false;
      });
      return { d, p };
    }
    function action(menu, label, fn) {
      const b = make("button", label);
      const actionIcons = {
        "Añadir comentario": "comment",
        "Añadir nota personal": "note",
        "Ver comentarios y notas": "review",
        "Siguiente comentario": "arrow",
        "Mostrar u ocultar resueltos": "review",
        "Enviar pendientes al agente": "copy",
        "Preparar contexto para IA": "copy",
        "Gestionar artefacto": "settings",
        "Referencias y conexiones": "graph",
        "Buscar artefactos": "search",
        Preferencias: "appearance",
        "Volver al inicio": "up",
        Imprimir: "print",
        "Imprimir o guardar PDF": "print",
        "Enlace y acceso": "link",
        "Actividad del artefacto": "chart",
        "Historial de cambios": "clock",
      };
      window.BottifactUI?.decorate(b, actionIcons[label] || "arrow");
      const hints = {
        "Añadir comentario": "Tecla C · selecciona texto o señala un punto",
        "Siguiente comentario": "Tecla J · K vuelve al anterior",
        "Mostrar u ocultar resueltos": "Lo hecho desaparece del documento",
        "Enviar pendientes al agente": "Copia los pendientes para Claude, Codex o Hermes",
        "Añadir nota personal": "Privada, sólo para ti",
        "Ver comentarios y notas": "Hilos, respuestas y pendientes",
        "Preparar contexto para IA":
          "Selecciona hilos y copia un prompt con sus fuentes",
        "Enlace y acceso": "Copia el enlace o elige quién puede entrar",
        "Gestionar artefacto": "Versiones y datos del documento",
      };
      b.setAttribute("aria-label", label);
      // One line per row, as in Claude's menus; shortcuts and details stay in the title.
      if (hints[label]) b.title = hints[label];
      b.type = "button";
      b.addEventListener(
        "click",
        run(async () => {
          menu.d.open = false;
          await fn();
        }),
      );
      menu.p.append(b);
      return b;
    }
    // Like Claude's artifact bar: comments and preferences live in one "more" menu; sharing stays visible.
    const reviewMenu = menu("Más opciones", "more");
    reviewMenu.d.classList.add("bf-more");
    reviewMenu.d.dataset.reviewTool = "";
    document.addEventListener("bottifact:review-mode", (event) => {
      reviewMenu.d
        .querySelector("summary")
        .classList.toggle("bf-tool-active", event.detail.active);
      if (!event.detail.active) say("");
    });
    const reviewCount = make("span", "0", "bf-review-count");
    reviewMenu.d.querySelector("summary").append(reviewCount);
    function updateCount(count) {
      reviewCount.textContent = String(count);
      reviewCount.hidden = count === 0;
      const label = count
        ? "Más opciones · " + count + (count === 1 ? " comentario abierto" : " comentarios abiertos")
        : "Más opciones";
      reviewMenu.d.querySelector("summary").setAttribute("aria-label", label);
      reviewMenu.d.querySelector("summary").dataset.tooltip = label;
    }
    updateCount(
      Number(review?.querySelector("button:last-child")?.textContent) || 0,
    );
    document.addEventListener("bottifact:review-count", (e) =>
      updateCount(e.detail.open),
    );
    const original = (label) =>
      review?.querySelector('[aria-label="' + label + '"]');
    const comment = action(reviewMenu, "Añadir comentario", () => {
      if (review) review.querySelector("button").click();
      else return bridge?.action("comment");
      say("Elige un punto del documento. Escape cancela.");
    });
    const note = action(reviewMenu, "Añadir nota personal", () => {
      if (review) original("Añadir nota privada")?.click();
      else return bridge?.action("note");
      say("Elige dónde dejar tu nota.");
    });
    action(reviewMenu, "Ver comentarios y notas", () => {
      if (review) review.querySelector("button:last-child").click();
      else return bridge?.action("review");
    });
    if (review) {
      const reviewAction = (name) => () =>
        document.dispatchEvent(
          new CustomEvent("bottifact:review-action", { detail: { name } }),
        );
      action(reviewMenu, "Siguiente comentario", reviewAction("next"));
      const resolved = action(
        reviewMenu,
        "Mostrar u ocultar resueltos",
        reviewAction("resolved"),
      );
      const agent = action(
        reviewMenu,
        "Enviar pendientes al agente",
        reviewAction("agent"),
      );
      resolved.hidden = !!review.querySelector('[data-review-action="resolved"]')?.hidden;
      agent.hidden = !!review.querySelector('[data-review-action="agent"]')?.hidden;
      document.addEventListener("bottifact:review-count", (e) => {
        resolved.hidden = !e.detail.resolved;
        agent.hidden = !e.detail.open;
      });
    }
    const separator = () => {
      const line = make("div", null, "bf-menu-sep");
      line.setAttribute("aria-hidden", "true");
      return line;
    };
    reviewMenu.p.append(separator());
    const bundle = action(reviewMenu, "Preparar contexto para IA", () => {
      if (bridge) return bridge.action("bundle");
      review?.querySelector("button:last-child")?.click();
      say("Selecciona los hilos y usa Copiar contexto en la revisión local.");
    });
    const history = action(reviewMenu, "Historial de cambios", () => bridge?.action("history"));
    history.hidden = true;
    // The owner's pencil sits beside Compartir, in plain sight; only a portal can edit, so a bare file has none.
    const edit = bridge ? make("button", null, "bf-edit") : null;
    if (edit) {
      edit.type = "button";
      edit.hidden = true;
      edit.dataset.tooltip = "Editar";
      edit.setAttribute("aria-label", "Editar");
      edit.append(svg("edit"));
      edit.addEventListener("click", run(() => bridge.action("edit")));
      bar.append(edit);
    }
    const shareMenu = menu("Compartir", "share");
    action(shareMenu, "Enlace y acceso", async () => {
      if (bridge) return bridge.action("share");
      const canonical = document.querySelector("link[rel=canonical]")?.href;
      const url =
        canonical ||
        (/^https?:$/.test(location.protocol) ? location.href : null);
      if (!url) {
        say(
          "Publica este archivo en tu portal para obtener un enlace compartible.",
        );
        return;
      }
      try {
        await navigator.clipboard.writeText(url);
        say("Enlace copiado. Los permisos no cambian.");
      } catch {
        const d = make("dialog"),
          p = make("p", "Copia el enlace"),
          input = make("input"),
          close = make("button", "Cerrar");
        input.value = url;
        input.readOnly = true;
        input.setAttribute("aria-label", "Enlace");
        close.onclick = () => d.close();
        d.append(p, input, close);
        document.body.append(d);
        d.addEventListener("close", () => d.remove());
        d.showModal();
        input.select();
      }
    });
    const activity = bridge ? action(shareMenu, "Actividad del artefacto", () => bridge.action("activity")) : null;
    if (activity) activity.hidden = true;
    const manage = action(shareMenu, "Gestionar artefacto", () =>
      bridge?.action("manage"),
    );
    manage.hidden = true;
    if (bridge) {
      action(shareMenu, "Referencias y conexiones", () =>
        bridge.action("related"),
      );
    } else action(shareMenu, "Imprimir o guardar PDF", () => print());
    // In the portal the account's menu stays folded while reading: this button opens it. Without an account, «Entrar».
    const portalMenu = bridge ? make("button", null, "bf-portal-menu") : null;
    const login = bridge ? make("button", "Entrar", "bf-login") : null;
    if (bridge) {
      portalMenu.type = login.type = "button";
      portalMenu.hidden = login.hidden = true;
      portalMenu.dataset.tooltip = "Menú";
      portalMenu.setAttribute("aria-label", "Menú");
      portalMenu.append(svg("sidebar"));
      portalMenu.addEventListener("click", run(() => bridge.action("menu")));
      login.addEventListener("click", run(() => bridge.action("login")));
      bar.append(login);
    }
    let appearanceTrigger = null;
    if (appearance) {
      bar.append(appearance);
      appearanceTrigger = appearance.querySelector("summary");
      appearanceTrigger.removeAttribute("title");
      appearanceTrigger.setAttribute("aria-label", "Preferencias");
      // The menu entry opens the panel; the original trigger stays only as its anchor.
      appearanceTrigger.tabIndex = -1;
      appearanceTrigger.setAttribute("aria-hidden", "true");
      if (window.BottifactUI) appearanceTrigger.replaceChildren(svg("appearance"));
      reviewMenu.p.append(separator());
      action(reviewMenu, "Preferencias", () => {
        appearance.open = true;
        requestAnimationFrame(() =>
          appearance
            .querySelector(
              '[data-preferencia-tab][aria-selected="true"],.apariencia-panel :is(button,input,select):not([disabled])',
            )
            ?.focus(),
        );
      });
    }
    for (const trigger of bar.querySelectorAll(":scope>details>summary")) {
      if (trigger === appearanceTrigger) continue;
      trigger.append(
        make(
          "span",
          trigger.getAttribute("aria-label").split(" · ")[0],
          "bf-tool-label",
        ),
      );
    }
    shareMenu.d.classList.add("bf-share");
    delete shareMenu.d.querySelector("summary").dataset.tooltip;
    // Tools live in a thin top bar that hides while reading down and returns on the way up.
    const header = document.querySelector("header.barra.navegacion-editorial");
    // Raw, imported and slide documents keep their own layout. In the portal their tools live in the
    // host's strip above the frame, so nothing covers the document; a standalone file floats them top right.
    const hostChrome = !!bridge && !header && !appearance;
    const top = header || make("div", null, "bf-topbar-propia bf-topbar-flotante");
    top.classList.add("bf-topbar");
    const heading = document.querySelector("main h1") || document.querySelector("h1");
    let title = null;
    if (header && heading && !header.querySelector(".navegacion-scroll")) {
      title = make("span", heading.textContent.trim(), "bf-topbar-titulo");
      header.classList.add("bf-topbar-con-titulo");
      title.setAttribute("aria-hidden", "true");
      const mark = header.querySelector(".firma-editorial");
      if (mark) mark.after(title);
      else header.append(title);
    }
    top.append(bar);
    if (portalMenu) top.prepend(portalMenu);
    if (!header) document.body.prepend(top);
    // The portal draws these tools in its strip; the hidden bar keeps the counts and menus the strip mirrors.
    if (hostChrome) top.hidden = true;
    document.body.append(status);
    // ref is the turning point of the current scroll direction, so slow or smooth scrolls still count.
    let ref = scrollY;
    const place = () => {
      const y = scrollY,
        hidden = top.classList.contains("bf-oculta");
      if (hidden ? y > ref : y < ref) ref = y;
      if (
        y < 120 ||
        top.contains(document.activeElement) ||
        bar.querySelector("details[open]") ||
        (hidden && ref - y > 8)
      ) {
        top.classList.remove("bf-oculta");
        ref = y;
      } else if (!hidden && y - ref > 8) {
        top.classList.add("bf-oculta");
        ref = y;
      }
    };
    addEventListener("scroll", place, { passive: true });
    top.addEventListener("focusin", () => top.classList.remove("bf-oculta"));
    place();
    document.addEventListener("keydown", (event) => {
      if (
        ![
          "ArrowLeft",
          "ArrowRight",
          "ArrowUp",
          "ArrowDown",
          "PageUp",
          "PageDown",
          "Home",
          "End",
          " ",
        ].includes(event.key)
      )
        return;
      if (
        event.target.closest(
          '.bottifact-toolbar,.revision-ui,[data-revision],dialog,input,textarea,[contenteditable="true"]',
        )
      )
        event.stopPropagation();
    });
    const tooltip = make("div", null, "bf-dock-tooltip");
    tooltip.id = "bf-dock-tooltip";
    tooltip.setAttribute("role", "tooltip");
    tooltip.hidden = true;
    document.body.append(tooltip);
    let tipTimer,
      tipTarget,
      recentTip = 0;
    const hideTip = () => {
      clearTimeout(tipTimer);
      tooltip.hidden = true;
      tipTarget?.removeAttribute("aria-describedby");
      tipTarget = null;
    };
    const showTip = (target, immediate = false) => {
      hideTip();
      if (!target?.dataset.tooltip || target.parentElement?.open) return;
      tipTimer = setTimeout(
        () => {
          if (!target.isConnected) return;
          tipTarget = target;
          tooltip.textContent = target.dataset.tooltip;
          tooltip.hidden = false;
          target.setAttribute("aria-describedby", tooltip.id);
          const r = target.getBoundingClientRect(),
            t = tooltip.getBoundingClientRect();
          tooltip.style.left =
            Math.max(
              12,
              Math.min(
                innerWidth - t.width - 12,
                r.left + r.width / 2 - t.width / 2,
              ),
            ) + "px";
          tooltip.style.top = Math.min(innerHeight - t.height - 8, r.bottom + 10) + "px";
          recentTip = Date.now();
        },
        immediate || Date.now() - recentTip < 700 ? 0 : 350,
      );
    };
    bar.addEventListener("pointerover", (e) => {
      if (e.pointerType === "touch") return;
      const target = e.target.closest("[data-tooltip]");
      if (target && !target.contains(e.relatedTarget)) showTip(target);
    });
    bar.addEventListener("pointerout", (e) => {
      const target = e.target.closest("[data-tooltip]");
      if (target && !target.contains(e.relatedTarget)) hideTip();
    });
    bar.addEventListener("focusin", (e) =>
      showTip(e.target.closest("[data-tooltip]"), true),
    );
    bar.addEventListener("focusout", hideTip);
    bar.addEventListener("pointerdown", hideTip);
    // An open menu already names itself; the tooltip would cover its first entry.
    bar.addEventListener("toggle", hideTip, true);
    window.addEventListener("resize", hideTip);
    bar.addEventListener("keydown", (e) => {
      if (e.key === "Escape") hideTip();
      const controls = [
        ...bar.querySelectorAll(":scope>button,:scope>details>summary"),
      ].filter((b) => !b.disabled && !b.hidden && b !== appearanceTrigger);
      const index = controls.indexOf(e.target);
      if (index < 0) return;
      if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) {
        e.preventDefault();
        const next =
          e.key === "Home"
            ? 0
            : e.key === "End"
              ? controls.length - 1
              : (index + (e.key === "ArrowRight" ? 1 : -1) + controls.length) %
                controls.length;
        controls[next].focus();
      }
    });
    document.documentElement.classList.add("bottifact-controls-ready");
    document.addEventListener("pointerdown", (e) => {
      for (const d of bar.querySelectorAll(":scope>details[open]"))
        if (!d.contains(e.target)) d.open = false;
    });
    bar.addEventListener("keydown", (e) => {
      if (e.key === "Escape")
        for (const d of bar.querySelectorAll(":scope>details[open]")) {
          d.open = false;
          (d === appearance ? reviewMenu.d : d).querySelector("summary").focus();
        }
    });
    let favorites = [];
    try {
      favorites = JSON.parse(
        localStorage.getItem("bottifact-theme-favorites") || "[]",
      );
    } catch {}
    // Reading axes: data attributes on the root, CSS variables in the style above.
    const root = document.documentElement;
    const axes = {
      size: { attr: "tamano", label: "Tamaño", steps: [["s", "A", "Pequeño"], ["m", "A", "Normal"], ["l", "A", "Grande"], ["xl", "A", "Muy grande"]] },
      measure: { attr: "medida", label: "Línea", steps: [["narrow", "Estrecha"], ["normal", "Normal"], ["wide", "Ancha"]] },
      leading: { attr: "interlineado", label: "Interlineado", steps: [["tight", "Junto"], ["normal", "Normal"], ["loose", "Amplio"]] },
      contrast: { attr: "contraste", label: "Contraste", steps: [["normal", "Normal"], ["high", "Alto"]] },
    };
    const highContrast = window.matchMedia?.("(prefers-contrast: more)");
    const projectPolicy =
      document.querySelector('meta[name="margen-theme-policy"]')?.content === "project";
    const axis = (key) => {
      const value = root.dataset[axes[key].attr];
      if (key === "contrast") return value === "alto" ? "high" : value === "normal" ? "normal" : highContrast?.matches ? "high" : "normal";
      return value || (key === "size" ? "m" : "normal");
    };
    function setAxis(key, value) {
      const a = axes[key];
      if (!a || !a.steps.some((s) => s[0] === value)) return;
      // Default steps clear the attribute so the document's own rhythm returns; contrast keeps an explicit "normal".
      if (key === "contrast") root.dataset.contraste = value === "high" ? "alto" : "normal";
      else if (value === (key === "size" ? "m" : "normal")) delete root.dataset[a.attr];
      else root.dataset[a.attr] = value;
      for (const input of document.querySelectorAll('[data-eje="' + key + '"]'))
        input.checked = input.value === axis(key);
    }
    // Standalone HTML remembers choices in this browser under one global key; the portal keeps them in the account.
    const localKey = "margen-lectura";
    let local = {};
    try {
      local = JSON.parse(localStorage.getItem(localKey) || "{}") || {};
    } catch {}
    for (const key of Object.keys(axes)) if (local[key]) setAxis(key, local[key]);
    // Only what the reader changes is saved; the author's starting appearance never is.
    const touched = new Set();
    let applying = false;
    function preference() {
      return {
        theme: window.NotaTemas?.get().family,
        mode: window.NotaTemas?.get().mode,
        typography: document.documentElement.dataset.estilo || "editorial",
        favorites,
        sound: window.NotaAudio?.preferred,
        volume: window.NotaAudio?.volume,
        size: axis("size"),
        measure: axis("measure"),
        leading: axis("leading"),
        contrast: axis("contrast"),
      };
    }
    const changes = () => {
      const all = preference();
      return Object.fromEntries([...touched].filter((k) => all[k] !== undefined).map((k) => [k, all[k]]));
    };
    function touch(...keys) {
      if (applying) return;
      keys.forEach((k) => touched.add(k));
      const axisKeys = keys.filter((k) => k in axes);
      if (axisKeys.length) {
        for (const k of axisKeys) local[k] = axis(k);
        try {
          localStorage.setItem(localKey, JSON.stringify(local));
        } catch {}
      }
      if (bridge && applied)
        bridge.preferences(changes()).catch((e) => say(e.message));
    }
    let applied = false;
    function applyPreferences(p) {
      if (!p) return;
      applying = true;
      if (!projectPolicy && (p.theme || p.mode))
        window.NotaTemas?.set({ family: p.theme, mode: p.mode });
      const type = p.typography && document.querySelector(
        '[data-elegir-estilo][value="' + p.typography + '"]',
      );
      if (type && !projectPolicy) {
        type.checked = true;
        type.dispatchEvent(new Event("change", { bubbles: true }));
      }
      if (Array.isArray(p.favorites))
        favorites = p.favorites.filter((s) => typeof s === "string");
      // Sound starts off in the portal, even in documents published when it started on.
      window.NotaAudio?.configure?.({ preferred: p.sound === true, volume: p.volume });
      for (const key of Object.keys(axes)) if (p[key]) setAxis(key, p[key]);
      applying = false;
      updateFavorite();
    }
    if (appearance) {
      const letters = appearance.querySelector('[data-preferencia-panel="letras"]');
      const rows = make("div", null, "bf-ejes");
      const id = appearance.querySelector(".apariencia-panel")?.id || "apariencia";
      for (const [key, a] of Object.entries(axes)) {
        const row = make("div", null, "bf-eje"),
          name = make("span", a.label),
          group = make("div", null, "bf-segmentos");
        name.id = id + "-eje-" + key;
        group.setAttribute("role", "radiogroup");
        group.setAttribute("aria-labelledby", name.id);
        for (const [value, text, title] of a.steps) {
          const option = make("label", text),
            input = make("input");
          option.dataset.paso = value;
          input.type = "radio";
          input.name = id + "-" + key;
          input.value = value;
          input.dataset.eje = key;
          input.checked = value === axis(key);
          if (title) input.setAttribute("aria-label", title);
          option.prepend(input);
          group.append(option);
        }
        row.append(name, group);
        rows.append(row);
      }
      letters?.querySelector(".apariencia-muestra")?.before(rows);
      if (letters && !rows.isConnected) letters.append(rows);
      // Size and leading replace the older single "comfortable reading" switch.
      appearance.querySelectorAll("[data-comodidad]").forEach((b) => (b.hidden = true));
      root.removeAttribute("data-lectura-comoda");
      appearance.addEventListener("change", (e) => {
        const key = e.target.dataset?.eje;
        if (!key) return;
        setAxis(key, e.target.value);
        touch(key);
      });
      highContrast?.addEventListener("change", () => {
        for (const input of appearance.querySelectorAll('[data-eje="contrast"]'))
          input.checked = input.value === axis("contrast");
      });
    }
    if (!Array.isArray(favorites)) favorites = [];
    let favoriteButton,
      favoriteOnly,
      onlyFavorites = false;
    function filterFavorites() {
      if (!appearance) return;
      for (const label of appearance.querySelectorAll("[data-tema-familia]"))
        if (
          onlyFavorites &&
          !favorites.includes(label.querySelector("[data-elegir-tema]")?.value)
        )
          label.hidden = true;
      if (onlyFavorites) {
        const count = [
          ...appearance.querySelectorAll("[data-tema-familia]"),
        ].filter((l) => !l.hidden).length;
        const status = appearance.querySelector("[data-temas-resultados]");
        if (status) status.textContent = count + " temas favoritos visibles";
      }
    }
    function updateFavorite() {
      if (!favoriteButton) return;
      const id = window.NotaTemas?.get().family;
      favoriteButton.textContent = favorites.includes(id)
        ? "Tema guardado"
        : "Guardar tema";
      window.BottifactUI?.decorate(favoriteButton, "star");
      favoriteButton.setAttribute(
        "aria-pressed",
        String(favorites.includes(id)),
      );
      for (const label of appearance.querySelectorAll("[data-tema-familia]"))
        label.dataset.favorite = String(
          favorites.includes(label.querySelector("[data-elegir-tema]")?.value),
        );
      filterFavorites();
    }
    if (appearance) {
      favoriteButton = make("button", null, "bf-theme-favorite");
      favoriteButton.type = "button";
      const themePanel = appearance.querySelector(
        '[data-preferencia-panel="temas"]',
      );
      themePanel?.prepend(favoriteButton);
      favoriteOnly = make("button", "Favoritos", "bf-theme-favorite");
      favoriteOnly.type = "button";
      favoriteOnly.setAttribute("aria-pressed", "false");
      const favoritesRow = make("div", null, "bf-favorites-row");
      favoritesRow.append(favoriteOnly, favoriteButton);
      themePanel?.querySelector(".apariencia-filtros")?.after(favoritesRow);
      favoriteOnly.addEventListener("click", () => {
        onlyFavorites = !onlyFavorites;
        favoriteOnly.setAttribute("aria-pressed", String(onlyFavorites));
        appearance
          .querySelector("[data-buscar-tema]")
          ?.dispatchEvent(new Event("input", { bubbles: true }));
        filterFavorites();
      });
      appearance.addEventListener("input", () =>
        queueMicrotask(filterFavorites),
      );
      appearance.addEventListener("change", () =>
        queueMicrotask(filterFavorites),
      );
      favoriteButton.addEventListener("click", () => {
        const id = window.NotaTemas?.get().family;
        if (!id) return;
        favorites = favorites.includes(id)
          ? favorites.filter((f) => f !== id)
          : [...favorites, id];
        try {
          localStorage.setItem(
            "bottifact-theme-favorites",
            JSON.stringify(favorites),
          );
        } catch {}
        updateFavorite();
        touch("favorites");
      });
      updateFavorite();
    }
    if (bridge) {
      bridge.subscribe((value) => {
        remote = value;
        // Legacy documents can use the host review panel without a local review module.
        if (Array.isArray(value.snapshot?.events)) {
          const events = [...value.snapshot.events].sort(
            (a, b) =>
              a.time - b.time || String(a.id).localeCompare(String(b.id)),
          );
          const threads = new Map(
            events
              .filter((e) => e.kind === "create")
              .map((e) => [e.thread, { resolved: false, deleted: false }]),
          );
          for (const event of events) {
            const thread = threads.get(event.thread);
            if (!thread) continue;
            if (event.kind === "resolve") thread.resolved = event.resolved;
            if (event.kind === "delete") thread.deleted = true;
          }
          updateCount(
            [...threads.values()].filter((t) => !t.resolved && !t.deleted)
              .length,
          );
        }
        manage.hidden = !value.reader?.manage;
        if (portalMenu && value.reader) {
          portalMenu.hidden = !value.reader.account;
          login.hidden = !!value.reader.account;
        }
        edit.hidden = history.hidden = !value.reader?.editing;
        if (activity) {
          const stats = value.reader?.activity;
          activity.hidden = !value.reader?.manage && !stats?.visible;
          const label = Number.isSafeInteger(stats?.views) ? `Actividad · ${stats.views.toLocaleString("es")} visitas` : "Actividad del artefacto";
          // Only the label changes; the icon and the row's alignment stay as in every other entry.
          const text = activity.querySelector(".bf-control-label") || activity;
          text.textContent = label;
          activity.setAttribute("aria-label", label);
        }
        comment.disabled = !value.permissions.comment && !!value.author;
        note.disabled = !value.verified;
        bundle.disabled = !value.verified;
        // null means the host is still loading the account's preferences.
        if (!applied && value.reader && value.reader.preferences !== null) {
          applyPreferences(value.reader.preferences);
          applied = true;
        }
      });
      bridge.controlsReady?.(hostChrome ? { chrome: "host" } : {});
    }
    const keyOf = {
      "data-elegir-tema": "theme",
      "data-elegir-modo": "mode",
      "data-elegir-estilo": "typography",
      "data-audio-volumen": "volume",
    };
    document.addEventListener("change", (e) => {
      if (!bar.contains(e.target)) return;
      updateFavorite();
      const attr = Object.keys(keyOf).find((a) => e.target.hasAttribute?.(a));
      // A project-styled document's appearance changes last only for this reading.
      if (attr && !(projectPolicy && attr !== "data-audio-volumen")) touch(keyOf[attr]);
    });
    document.addEventListener("nota:tema", updateFavorite);
    // Sound toggles are buttons; commit after their own handlers update the preference.
    bar.addEventListener("click", (e) => {
      if (e.target.closest("[data-audio-global]"))
        queueMicrotask(() => touch("sound"));
    });
    window.BottifactReaderControls.get = () => ({
      connected: !!bridge,
      preferences: preference(),
      permissions: remote?.permissions,
    });
  }
  // Margen's controls keep their own palette; only light or dark follows the real document background.
  const ui =
    ".bottifact-toolbar,.bf-topbar-propia,.bf-controls-status,.bf-dock-tooltip,.revision-ui,[data-revision-editor],[data-revision-panel]";
  let probe;
  function channels(color) {
    const m = /^rgba?\(([\d.]+)[ ,]+([\d.]+)[ ,]+([\d.]+)(?:[ ,/]+([\d.]+)(%?))?\)$/.exec(color || "");
    if (m) return [+m[1], +m[2], +m[3], m[4] === undefined ? 255 : m[5] ? m[4] * 2.55 : m[4] * 255];
    if (!window.CanvasRenderingContext2D) return null;
    probe ||=document.createElement("canvas").getContext("2d", { willReadFrequently: true });
    if (!probe) return null;
    probe.clearRect(0, 0, 1, 1);
    probe.fillStyle = "transparent";
    probe.fillStyle = color;
    probe.fillRect(0, 0, 1, 1);
    return probe.getImageData(0, 0, 1, 1).data;
  }
  function backgroundOf(element) {
    for (let e = element; e && e.nodeType === 1; e = e.parentElement) {
      if (e.closest(ui)) continue;
      const c = channels(getComputedStyle(e).backgroundColor);
      if (c && c[3] > 160) return c;
    }
    return null;
  }
  function surface() {
    const sample = (x, y) =>
      document.elementsFromPoint?.(x, y)?.find((e) => !e.closest(ui));
    const c =
      backgroundOf(sample(innerWidth - 160, 72)) ||
      backgroundOf(document.body) ||
      backgroundOf(document.documentElement);
    if (c) {
      const lin = (v) => ((v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
      return 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2]) < 0.18 ? "dark" : "light";
    }
    const root = document.documentElement;
    const declared = root.dataset.colorMode || root.dataset.modo || getComputedStyle(root).colorScheme;
    if (/dark|oscuro/.test(declared || "")) return "dark";
    if (/light|claro/.test(declared || "")) return "light";
    return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  let pending = 0;
  function paintUi() {
    pending = 0;
    if (!document.body) return;
    const mode = surface();
    if (document.documentElement.dataset.mgUi !== mode) document.documentElement.dataset.mgUi = mode;
  }
  const schedule = () => {
    if (!pending) pending = requestAnimationFrame(paintUi);
  };
  window.BottifactReaderControls.surface = paintUi;
  function watchSurface() {
    paintUi();
    const watch = new MutationObserver((records) => {
      if (records.some((r) => r.attributeName !== "data-mg-ui")) schedule();
    });
    for (const node of [document.documentElement, document.body])
      watch.observe(node, { attributes: true });
    window.matchMedia?.("(prefers-color-scheme: dark)").addEventListener?.("change", schedule);
    document.addEventListener("nota:tema", schedule);
    addEventListener("load", schedule, { once: true });
    setTimeout(schedule, 400);
  }
  if (document.readyState === "loading")
    document.addEventListener(
      "DOMContentLoaded",
      () => {
        mount();
        watchSurface();
      },
      { once: true },
    );
  else {
    mount();
    watchSurface();
  }
})();
