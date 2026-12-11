/* Portal de revisión: ningún HTML de un artefacto se inserta en el DOM de la cuenta. */
// Cada área vive en portal/static/app/. Los import llevan el hash de su archivo:
// tras editar un módulo, corre `node scripts/version_portal_modules.mjs`.
import { state } from "./app/core.js?v=590ea2f2114c";
import * as library from "./app/library.js?v=c1508db3ebcc";
import * as router from "./app/router.js?v=febcf9ff0ca7";
import * as artifact from "./app/artifact.js?v=4b1b542ba80c";
import * as share from "./app/share.js?v=c2f6f4178724";
import * as comments from "./app/comments.js?v=4c10d1b7c7be";
import * as workbench from "./app/workbench.js?v=bf2497c0ec94";
import * as reader from "./app/reader.js?v=0bea1447995e";
import "./app/admin.js?v=5a882b560efc";

// Mismo orden de arranque que el script único anterior: escuchas y nodos se crean en esta secuencia.
library.init();
router.init();
library.initFilters();
router.initShell();
artifact.init();
share.init();
comments.init();
workbench.init();
reader.init();
comments.initReader();
artifact.initVersions();
addEventListener("beforeunload", () => {
  clearInterval(state.poll);
  clearInterval(state.noticePoll);
  library.teardown();
});
router.boot();
