/* Portal de revisión: ningún HTML de un artefacto se inserta en el DOM de la cuenta. */
// Cada área vive en portal/static/app/. Los import llevan el hash de su archivo:
// tras editar un módulo, corre `node scripts/version_portal_modules.mjs`.
import { state } from "./app/core.js?v=6ef2b07000cf";
import * as library from "./app/library.js?v=5e3835baa74b";
import * as router from "./app/router.js?v=d37251eaae34";
import * as artifact from "./app/artifact.js?v=6f66ca3daa35";
import * as share from "./app/share.js?v=d8aa7ad56387";
import * as comments from "./app/comments.js?v=3f5cc7cd4ac7";
import * as workbench from "./app/workbench.js?v=276fbb6c5285";
import * as reader from "./app/reader.js?v=bf4fb0dc85be";
import "./app/admin.js?v=fe300e665736";
import "./app/admin-panel.js?v=35f9d6708364";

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
