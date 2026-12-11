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
    const icons = {
      comment: "M21 12a8.5 8.5 0 0 1-12.4 7.6L3 21l1.4-5.6A8.5 8.5 0 1 1 21 12Z",
      review: "M21 11a8 8 0 0 1-8 8H5l-3 3V11a9 9 0 0 1 19 0Z",
      share: "M12 3v12M8 7l4-4 4 4M5 13v6a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6",
      more: "M5 12h.01M12 12h.01M19 12h.01",
      note: "m15 4 5 5-10 10-6 1 1-6Z",
    };
    const style = make("style");
    style.dataset.bottifactControls = "";
    style.textContent = `
    .bottifact-toolbar{position:fixed;bottom:max(16px,env(safe-area-inset-bottom));left:0;right:0;width:max-content;margin-inline:auto;z-index:130;display:flex;align-items:center;gap:3px;padding:7px;border:1px solid color-mix(in srgb,var(--tinta,#252322) 13%,transparent);border-radius:17px;background:var(--papel,#faf9f7);color:var(--tinta,#252322);box-shadow:0 2px 5px #00000009,0 12px 32px #00000014,0 0 0 1px color-mix(in srgb,var(--papel,#faf9f7) 70%,transparent) inset;font:13px/1.45 var(--sans,system-ui)}
    .bottifact-toolbar>button,.bottifact-toolbar>details>summary,.bottifact-toolbar .apariencia-menu>summary{position:relative;display:grid;place-items:center;width:40px;height:40px;min-width:40px;min-height:40px;padding:0;border:0;border-radius:10px;background:transparent;color:var(--tinta-2,#625f5a);cursor:pointer;list-style:none;margin:0;box-shadow:none}
    .bottifact-toolbar svg{width:19px;height:19px;fill:none;stroke:currentColor;stroke-width:1.65;stroke-linecap:round;stroke-linejoin:round}
    .bottifact-toolbar .bf-dock-divider{width:1px;height:22px;margin-inline:4px;background:var(--linea,#d8d5ce)}
    .bottifact-toolbar>details[open]>summary,.bottifact-toolbar>button[aria-pressed=true]{color:var(--foco,#6865c8);background:color-mix(in srgb,var(--foco,#6865c8) 10%,var(--papel,#faf9f7))}
    .bottifact-toolbar>button:disabled{opacity:.38;cursor:not-allowed}
    @media(hover:hover){.bottifact-toolbar>button:hover:not(:disabled),.bottifact-toolbar>details>summary:hover{background:var(--panel,#edeae5);color:var(--tinta,#252322)}}
    .bottifact-toolbar :focus-visible{outline:2px solid var(--foco,#6865c8);outline-offset:3px}
    .bottifact-toolbar>details,.bottifact-toolbar>.apariencia-menu{position:static;margin:0}.bottifact-toolbar summary::-webkit-details-marker{display:none}
    .bottifact-toolbar .bf-menu{position:absolute;bottom:65px;left:50%;transform:translateX(-50%);width:min(300px,calc(100vw - 24px));max-height:min(60dvh,480px);overflow:auto;background:var(--papel,#faf9f7);border:1px solid var(--linea,#d8d5ce);border-radius:13px;box-shadow:0 4px 8px #00000008,0 16px 48px #0000001c;padding:6px;color:inherit}
    .bottifact-toolbar .bf-menu button{display:flex;width:100%;align-items:center;justify-content:flex-start;gap:10px;text-align:left;padding:10px 11px;border:0;border-radius:7px;background:transparent;color:inherit;font:inherit;min-height:38px;box-shadow:none}
    .bottifact-toolbar .bf-menu button:hover:not(:disabled){background:var(--panel,#edeae5)}.bottifact-toolbar .bf-menu button:disabled{opacity:.4;cursor:not-allowed}
    .bottifact-toolbar .bf-menu button svg{width:16px;height:16px;color:var(--tinta-2,#625f5a)}.bottifact-toolbar .bf-menu p{margin:8px 11px;font-size:11px;line-height:1.5;color:var(--tinta-2,#625f5a)}
    .bottifact-toolbar .bf-menu-heading{font-size:11px;font-weight:600;color:var(--tinta-2,#625f5a);padding:8px 11px 5px}
    .bottifact-toolbar [hidden]{display:none!important}.bottifact-controls-ready .revision-barra{display:none!important}
    .bf-dock-tooltip{position:fixed;z-index:160;max-width:calc(100vw - 24px);pointer-events:none;border-radius:7px;padding:7px 10px;background:var(--tinta,#252322);color:var(--papel,#faf9f7);font:500 12px/1.3 var(--sans,system-ui);box-shadow:0 3px 12px #0002;white-space:nowrap}
    .bf-controls-status{position:fixed;bottom:max(20px,env(safe-area-inset-bottom));left:50%;transform:translateX(-50%);z-index:131;max-width:min(440px,calc(100vw - 32px));padding:10px 14px;border-radius:10px;background:var(--papel,#faf9f7);color:var(--tinta,#252322);border:1px solid var(--linea,#d8d5ce);box-shadow:0 3px 16px #0001;font:13px/1.4 var(--sans,system-ui)}.bf-controls-status:empty{display:none}
    .bottifact-controls-ready .revision-panel-v2[open]{position:fixed;inset:64px 12px 12px auto;margin:0;width:min(460px,calc(100vw - 24px));max-width:calc(100vw - 24px);height:auto;max-height:calc(100dvh - 76px);resize:horizontal;overflow:auto;border-radius:16px;padding:22px;border-color:var(--linea);box-shadow:0 16px 64px #0002}.bottifact-controls-ready .revision-panel-v2::backdrop{background:#0002}
    .bf-theme-favorite{margin:8px 0!important;width:auto!important;font-size:12px!important;min-height:34px;border:0!important;background:transparent!important}.bf-theme-hint{font-size:12px;color:var(--tinta-2,#625f5a)}
    @media(prefers-reduced-motion:no-preference){.bottifact-toolbar>button,.bottifact-toolbar>details>summary{transition:background-color 120ms ease-out,color 120ms ease-out}.bottifact-toolbar>button:active:not(:disabled),.bottifact-toolbar>details>summary:active{transform:scale(.95)}}
    @media(max-width:540px){.bottifact-toolbar{bottom:max(10px,env(safe-area-inset-bottom));max-width:calc(100vw - 16px);padding:5px;gap:0;border-radius:16px}.bottifact-toolbar>button,.bottifact-toolbar>details>summary,.bottifact-toolbar .apariencia-menu>summary{width:44px;height:44px;min-width:44px}.bottifact-toolbar .bf-dock-divider{margin-inline:2px;height:20px}.bottifact-controls-ready .revision-panel-v2[open]{inset:auto 8px max(8px,env(safe-area-inset-bottom)) 8px;width:calc(100vw - 16px);max-height:75dvh;resize:none}.bf-controls-status{bottom:max(12px,env(safe-area-inset-bottom))}}
    /* Editorial chrome is isolated from legacy decks' broad nav/button rules. */
    nav.bottifact-toolbar{inset:auto 0 max(18px,env(safe-area-inset-bottom));height:auto;min-height:0;max-height:none;width:max-content;max-width:calc(100vw - 24px);margin:0 auto;padding:6px;gap:2px;flex-direction:row;flex-wrap:nowrap;transform:none;letter-spacing:normal;text-transform:none;border:1px solid color-mix(in srgb,var(--tinta,#302b28) 18%,transparent);border-radius:12px;background:var(--papel,#faf8f4);box-shadow:0 2px 4px #00000006,0 8px 28px #00000016;isolation:isolate}
    nav.bottifact-toolbar::before{content:"";position:absolute;inset:-5px;pointer-events:none;border:1px dotted color-mix(in srgb,var(--tinta,#302b28) 23%,transparent);border-radius:16px;mask-image:linear-gradient(110deg,#000,transparent 35%,transparent 65%,#000)}
    .bottifact-toolbar>details{padding:0;border:0;border-radius:0;background:transparent;color:inherit;box-shadow:none;float:none}
    .bottifact-toolbar>details+details{border-left:1px dotted var(--linea,#d9d1c8);padding-left:3px;margin-left:3px}
    .bottifact-toolbar>details>summary,.bottifact-toolbar .apariencia-menu>summary{width:auto;min-width:0;max-width:none;height:44px;min-height:44px;padding:8px 13px;display:flex;flex-direction:row;gap:9px;border-radius:7px;letter-spacing:0;text-transform:none;line-height:1;color:var(--tinta-2,#655e56)}
    .bf-tool-label{font:500 12px/1.2 var(--sans,system-ui);white-space:nowrap;letter-spacing:0;text-transform:none}
    .bottifact-toolbar>details>summary.bf-tool-active,.bottifact-toolbar>details[open]>summary{color:var(--tinta,#302b28);background:var(--panel,#efe9e1);box-shadow:inset 0 -2px var(--marcador,var(--foco,#aa5635))}
    .bottifact-toolbar [data-review-tool]>summary .bf-review-count{position:relative;inset:auto;order:3;display:grid;place-items:center;min-width:18px;height:18px;padding:0 4px;border:0;border-radius:5px;background:var(--tinta,#302b28);color:var(--papel,#faf8f4);font:500 10px/1 var(--mono,monospace)}
    .bottifact-toolbar .bf-menu{bottom:calc(100% + 12px);padding:8px;border-radius:10px;border-color:var(--linea,#d9d1c8);background:var(--papel,#faf8f4)}
    .bottifact-toolbar .bf-menu-heading{font:500 11px/1.4 var(--mono,monospace);letter-spacing:.02em;border-bottom:1px dotted var(--linea,#d9d1c8);margin:0 5px 5px;padding:7px 5px 10px}
    @media(max-width:540px){nav.bottifact-toolbar{bottom:max(12px,env(safe-area-inset-bottom));padding:5px}.bottifact-toolbar>details>summary,.bottifact-toolbar .apariencia-menu>summary{position:relative;min-width:79px;height:48px;padding:5px 7px;flex-direction:column;gap:4px}.bf-tool-label{font-size:10px}.bottifact-toolbar [data-review-tool]>summary .bf-review-count{position:absolute;top:1px;right:14px;min-width:15px;height:15px;font-size:9px;box-shadow:0 0 0 2px var(--papel,#faf8f4)}}
    .bottifact-toolbar .bf-menu{width:min(340px,calc(100vw - 24px));padding:8px;border-radius:14px;box-shadow:0 4px 12px #00000008,0 18px 60px #00000020}
    .bottifact-toolbar .bf-menu button{min-height:44px;border-radius:8px;gap:12px;padding:11px 12px}
    .bottifact-toolbar .bf-menu button svg{flex:none;align-self:center;width:18px;height:18px}
    .bottifact-toolbar .bf-menu-heading{font:600 10px/1.4 var(--sans,system-ui);letter-spacing:.04em;padding:9px 8px;border:0;margin:0;color:var(--tinta-2,#625f5a)}
    .bottifact-toolbar .bf-menu-heading:not(:first-child){border-top:1px solid var(--linea,#ddd);margin-top:5px;padding-top:14px}
    .bf-favorites-row{display:flex;justify-content:space-between;align-items:center;gap:6px;margin:4px 0}
    .bf-favorites-row .bf-theme-favorite{margin:0!important;padding:6px 9px!important;border-radius:7px!important}
    .bf-favorites-row [aria-pressed=true]{background:var(--panel)!important;color:var(--tinta)!important}
    .bottifact-toolbar .apariencia-panel{width:min(400px,calc(100vw - 24px));padding:18px;border-radius:16px;box-shadow:0 4px 12px #00000008,0 18px 60px #00000020}
    .bottifact-toolbar .apariencia-colores{max-height:min(38dvh,340px);gap:3px}
    .bottifact-toolbar .apariencia-colores label{border:1px solid transparent!important;border-radius:9px;padding:9px!important;min-height:56px}
    .bottifact-toolbar .apariencia-colores label:has(:checked){outline:0!important;border-color:var(--linea-fuerte,var(--linea))!important;background:var(--panel)!important}
    .bottifact-toolbar .apariencia-colores label small{font-size:11px}
    .bottifact-toolbar .apariencia-pestanas{padding:4px;border-radius:9px;margin-bottom:16px}
    .bottifact-toolbar .apariencia-pestanas button{font-size:12px;min-height:35px;border-radius:6px}
    .bottifact-toolbar .apariencia-filtros{grid-template-columns:minmax(0,1fr) 120px;gap:10px}
    .bottifact-toolbar .apariencia-modos{margin-bottom:14px}
    @media(max-width:540px){.bottifact-toolbar .apariencia-panel{padding:15px}.bottifact-toolbar .apariencia-colores{max-height:32dvh}}
    .bf-topbar{transition:transform 180ms ease-out}.bf-topbar.bf-oculta{transform:translateY(-100%)}
    @media(prefers-reduced-motion:reduce){.bf-topbar{transition:none}}
    .bf-topbar-propia{position:fixed;inset:0 0 auto;z-index:130;height:52px;display:flex;align-items:center;gap:12px;padding:0 max(16px,env(safe-area-inset-right)) 0 max(16px,env(safe-area-inset-left));background:color-mix(in srgb,var(--papel,#faf9f7) 90%,transparent);-webkit-backdrop-filter:blur(12px);backdrop-filter:blur(12px);border-bottom:1px solid color-mix(in srgb,var(--linea,#d8d5ce) 70%,transparent);color:var(--tinta,#252322);font:13px/1 var(--sans,system-ui)}
    .bf-topbar-propia.bf-topbar-flotante{inset:max(12px,env(safe-area-inset-top)) max(12px,env(safe-area-inset-right)) auto auto;height:auto;padding:4px;border:1px solid var(--linea,#d8d5ce);border-radius:12px;box-shadow:0 4px 18px #00000014}.bf-topbar-flotante.bf-oculta{transform:translateY(calc(-100% - 24px))}
    /* Room after the last line keeps the end of a document readable and its last sections reachable. */
    .bottifact-controls-ready body:has(>main.hoja){padding-bottom:calc(96px + env(safe-area-inset-bottom))}
    /* Thin bar in the manner of Claude's artifact header: mark, title and a "more" menu on the left, Compartir on the right. */
    .barra.capitulos.navegacion-editorial.bf-topbar{align-items:center;min-height:44px;padding-block:0;gap:8px 16px}
    .barra.capitulos.navegacion-editorial.bf-topbar-con-titulo{display:flex;gap:6px;padding-inline:max(16px,env(safe-area-inset-left)) max(16px,env(safe-area-inset-right))}
    .bf-topbar-con-titulo>nav.bottifact-toolbar{display:contents}.bf-topbar-con-titulo>.procedencia{display:none}
    .barra.navegacion-editorial.bf-topbar .firma-editorial{flex:none;align-items:center;margin-right:4px}
    .barra.navegacion-editorial.bf-topbar .firma-editorial svg{width:18px;height:18px}.barra.navegacion-editorial.bf-topbar .firma-editorial img{width:auto;height:18px}.barra.navegacion-editorial.bf-topbar .firma-editorial>span{font-size:17px}
    .bf-topbar-titulo{flex:0 1 auto;min-width:0;max-width:min(56vw,640px);font:400 14px/1.3 var(--sans,system-ui);color:var(--tinta,#252322);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .bf-topbar-con-titulo .bf-more{position:relative}.bf-topbar-con-titulo .bottifact-toolbar>details.bf-share{margin-left:auto}
    /* Title and provenance share one cell so swapping them never changes the bar height. */
    .barra.navegacion-editorial.bf-topbar>:is(.bf-topbar-titulo,.procedencia){grid-column:2;grid-row:1}.barra.navegacion-editorial.bf-topbar>.procedencia{justify-self:end}.barra.navegacion-editorial.bf-topbar>.bottifact-toolbar{grid-column:3;grid-row:1}
    .bf-topbar nav.bottifact-toolbar{position:static;inset:auto;justify-self:end;margin:0 0 0 auto;width:auto;max-width:none;padding:0;gap:4px;border:0;border-radius:0;background:transparent;box-shadow:none;isolation:auto}
    .bf-topbar nav.bottifact-toolbar::before{display:none}
    .bf-topbar .bottifact-toolbar>details+details{border:0;padding:0;margin:0}
    .bf-topbar .bottifact-toolbar>details>summary,.bf-topbar .bottifact-toolbar .apariencia-menu>summary{position:relative;display:grid;place-items:center;width:28px;min-width:28px;height:28px;min-height:28px;padding:0;gap:0;flex-direction:row;border-radius:6px;color:var(--tinta-2,#625f5a);background:transparent;box-shadow:none}
    .bf-topbar .bottifact-toolbar svg{width:16px;height:16px;stroke-width:1.5}.bf-topbar .bf-more>summary svg{stroke-width:2.6}
    .bf-topbar .bottifact-toolbar>.bf-share>summary{display:inline-flex;align-items:center;justify-content:center;gap:6px;width:auto;height:32px;min-height:32px;padding:0 10px;font:500 13px/1 var(--sans,system-ui)}
    .bf-topbar .bf-tool-label{display:none}.bf-topbar .bf-share .bf-tool-label{display:inline;font:inherit}
    @media(hover:hover){.bf-topbar .bottifact-toolbar>details>summary:hover{background:var(--panel,#edeae5);color:var(--tinta,#252322)}}
    .bf-topbar .bottifact-toolbar>details>summary.bf-tool-active,.bf-topbar .bottifact-toolbar>details[open]>summary{box-shadow:none;color:var(--tinta,#252322);background:var(--panel,#edeae5)}
    /* The open-comment count is a dot; the number stays in the accessible name and tooltip. */
    .bf-topbar [data-review-tool]>summary .bf-review-count{position:absolute;inset:3px 3px auto auto;width:7px;min-width:0;height:7px;padding:0;border-radius:50%;background:var(--marcador,var(--foco,#6865c8));color:transparent;font-size:0;overflow:hidden;box-shadow:0 0 0 2px var(--papel,#faf9f7)}
    /* Preferences open from the "more" menu; the original trigger only anchors the panel under the bar. */
    .bf-topbar nav.bottifact-toolbar>.apariencia-menu[data-apariencia-menu]>summary{position:absolute;left:16px;right:auto;bottom:0;width:1px;min-width:0;height:1px;min-height:0;padding:0;border:0;overflow:hidden;clip-path:inset(50%);pointer-events:none}
    .bf-topbar-flotante nav.bottifact-toolbar>.apariencia-menu[data-apariencia-menu]>summary{left:auto;right:0}
    .bf-topbar .bottifact-toolbar .bf-menu{position:fixed;top:50px;bottom:auto;right:12px;left:auto;transform:none;width:min(248px,calc(100vw - 24px));padding:6px;border-radius:12px}
    .bf-topbar-con-titulo .bf-more>.bf-menu{position:absolute;top:calc(100% + 8px);left:-4px;right:auto}
    .bf-topbar-flotante .bottifact-toolbar .bf-menu{top:62px}
    .bf-topbar nav.bottifact-toolbar .bf-menu button{min-height:34px;padding:7px 10px;gap:10px;border-radius:7px;font:400 14px/1.35 var(--sans,system-ui);color:var(--tinta,#252322);white-space:nowrap;text-decoration:none}
    .bf-topbar nav.bottifact-toolbar .bf-menu button:hover:not(:disabled){background:var(--panel,#edeae5);color:var(--tinta,#252322)}
    .bf-topbar nav.bottifact-toolbar .bf-menu button svg{width:16px;height:16px;color:var(--tinta-2,#625f5a)}
    .bf-menu-sep{height:1px;margin:5px 4px;background:var(--linea,#d8d5ce)}
    @media(max-width:600px){.barra.capitulos.navegacion-editorial.bf-topbar-con-titulo{gap:2px;padding-inline:max(8px,env(safe-area-inset-left)) max(8px,env(safe-area-inset-right))}.bf-topbar .bottifact-toolbar>details>summary,.bf-topbar .bottifact-toolbar>.bf-share>summary{width:40px;min-width:40px;height:40px;min-height:40px;padding:0}.bf-topbar .bf-share .bf-tool-label{display:none}.bf-topbar .bottifact-toolbar .bf-menu,.bf-topbar-con-titulo .bf-more>.bf-menu{position:fixed;top:52px;left:8px;right:8px;width:auto}.bf-topbar nav.bottifact-toolbar .bf-menu button{min-height:44px}}
    @media(max-width:700px){.barra.navegacion-editorial.bf-topbar .procedencia{display:none}}
    @media print{.bf-topbar-propia{display:none!important}}
    @media print{.bottifact-toolbar,.bf-controls-status,.bf-dock-tooltip{display:none!important}}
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
      const p = document.createElementNS(s.namespaceURI, "path");
      p.setAttribute("d", icons[name]);
      s.append(p);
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
    const edit = action(shareMenu, "Editar contenido", () => bridge?.action("edit"));
    const history = action(shareMenu, "Historial de cambios", () => bridge?.action("history"));
    edit.hidden = history.hidden = true;
    if (bridge) {
      action(shareMenu, "Referencias y conexiones", () =>
        bridge.action("related"),
      );
    } else action(shareMenu, "Imprimir o guardar PDF", () => print());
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
    // Raw, imported and slide documents keep their own layout: the tools float top right instead.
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
    if (!header) document.body.prepend(top);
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
    function preference() {
      return {
        theme: window.NotaTemas?.get().family,
        mode: window.NotaTemas?.get().mode,
        typography: document.documentElement.dataset.estilo || "editorial",
        favorites,
        sound: window.NotaAudio?.preferred,
        volume: window.NotaAudio?.volume,
      };
    }
    let applied = false;
    function applyPreferences(p) {
      if (!p) return;
      const projectAppearance =
        document.querySelector('meta[name="margen-theme-policy"]')?.content ===
        "project";
      if (!projectAppearance && p.theme && p.mode)
        window.NotaTemas?.set({ family: p.theme, mode: p.mode });
      const type = document.querySelector(
        '[data-elegir-estilo][value="' + (p.typography || "editorial") + '"]',
      );
      if (type && !projectAppearance) {
        type.checked = true;
        type.dispatchEvent(new Event("change", { bubbles: true }));
      }
      if (Array.isArray(p.favorites))
        favorites = p.favorites.filter((s) => typeof s === "string");
      window.NotaAudio?.configure?.({ preferred: p.sound, volume: p.volume });
      updateFavorite();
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
        if (bridge)
          bridge.preferences(preference()).catch((e) => say(e.message));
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
        edit.hidden = history.hidden = !value.reader?.editing;
        if (activity) {
          const stats = value.reader?.activity;
          activity.hidden = !value.reader?.manage && !stats?.visible;
          const label = Number.isSafeInteger(stats?.views) ? `Actividad · ${stats.views.toLocaleString("es")} visitas` : "Actividad del artefacto";
          activity.textContent = label;
        }
        comment.disabled = !value.permissions.comment && !!value.author;
        note.disabled = !value.verified;
        bundle.disabled = !value.verified;
        if (!applied && value.reader) {
          applyPreferences(value.reader.preferences);
          applied = true;
        }
      });
      bridge.controlsReady?.();
    }
    document.addEventListener("change", (e) => {
      if (!bar.contains(e.target)) return;
      updateFavorite();
      if (bridge && applied)
        bridge.preferences(preference()).catch((e) => say(e.message));
    });
    document.addEventListener("nota:tema", updateFavorite);
    // Sound toggles are buttons; commit after their own handlers update the preference.
    bar.addEventListener("click", (e) => {
      if (e.target.closest("[data-audio-global]") && bridge && applied)
        queueMicrotask(() => bridge.preferences(preference()).catch(() => {}));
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
