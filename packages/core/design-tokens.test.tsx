// Lint de diseño: colores solo en definiciones de tokens.
import { expect, it } from "vitest";
import { readdirSync, readFileSync } from "node:fs";

const root = process.cwd() + "/";
const read = (path: string) => readFileSync(root + path, "utf8");
const list = (dir: string, ext: string) =>
  readdirSync(root + dir)
    .filter((name) => name.endsWith(ext) && !name.includes(".test."))
    .map((name) => dir + "/" + name);

const COLOR = /#[0-9a-f]{3,8}(?![\w-])|\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch)\(/i;

// Declaraciones sin comentarios, con el selector que las contiene.
function declarations(css: string) {
  const out: { selector: string; declaration: string }[] = [];
  const stack: string[] = [];
  let buffer = "";
  for (const ch of css.replace(/\/\*[\s\S]*?\*\//g, "")) {
    if (ch === "{") { stack.push(buffer.trim()); buffer = ""; }
    else if (ch === "}") {
      if (buffer.trim()) out.push({ selector: stack.at(-1) || "", declaration: buffer.trim() });
      stack.pop(); buffer = "";
    } else if (ch === ";" && stack.length) {
      out.push({ selector: stack.at(-1) || "", declaration: buffer.trim() }); buffer = "";
    } else buffer += ch;
  }
  return out;
}

const STYLES = [
  ...list("packages/core/styles", ".css").filter((f) => !/fonts\.css$/.test(f)),
  ...list("portal/static", ".css").filter((f) => !/fonts\.css$/.test(f)),
];

it("solo las definiciones de tokens llevan colores literales en CSS", () => {
  const offenders: string[] = [];
  for (const file of STYLES)
    for (const { selector, declaration } of declarations(read(file)))
      if (COLOR.test(declaration) && !declaration.startsWith("--"))
        offenders.push(`${file} · ${selector.slice(0, 60)} · ${declaration.slice(0, 80)}`);
  expect(offenders).toEqual([]);
});

// Paletas de temas como datos (developers.js, community-studio.js) y sintaxis generada quedan fuera.
const SCRIPTS = [
  ...list("portal/static", ".js").filter((f) => !/(developers|community-studio|editorial-code)\.js$/.test(f)),
  "packages/core/components/reader-controls.js",
  "packages/core/components/interface.js",
  "packages/core/components/review.js",
  "packages/core/components/reader.js",
];
const SCRIPT_COLOR = /(?<=[\s:,('"])#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})(?![\w-])|\b(?:rgba?|hsla?|oklch)\(/i;

it("los scripts de interfaz no fijan colores", () => {
  const offenders = SCRIPTS.flatMap((file) =>
    read(file).split("\n").flatMap((line, i) => {
      // setProperty("--token", …) define un token en tiempo de ejecución: permitido.
      const match = /setProperty\(\s*["']--/.test(line) ? null : line.match(SCRIPT_COLOR);
      return match ? [`${file}:${i + 1} · ${line.slice(Math.max(0, match.index! - 50), match.index! + 20).trim()}`] : [];
    }),
  );
  expect(offenders).toEqual([]);
});
