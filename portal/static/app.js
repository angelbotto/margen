/* Portal de revisión: ningún HTML de un artefacto se inserta en el DOM de la cuenta. */
// Cada área vive en portal/static/app/. Los import llevan el hash de su archivo:
// tras editar un módulo, corre `node scripts/version_portal_modules.mjs`.
import { state } from "./app/core.js?v=869e9463bb0d";
import * as library from "./app/library.js?v=0033c8194454";
import * as router from "./app/router.js?v=3979601447aa";
import * as artifact from "./app/artifact.js?v=85518d6052dd";
import * as share from "./app/share.js?v=d7fb534720aa";
import * as comments from "./app/comments.js?v=4a58c0d40471";
import * as workbench from "./app/workbench.js?v=1e884ccdf284";
import * as reader from "./app/reader.js?v=b50ac166636b";
import "./app/admin.js?v=cc6dd8f7cbb6";
import "./app/admin-panel.js?v=b38e3714ac33";
import * as user from "./app/user.js?v=f324bf448a73";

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
user.init();
addEventListener("beforeunload", () => {
  clearInterval(state.poll);
  clearInterval(state.noticePoll);
  library.teardown();
});
router.boot();
