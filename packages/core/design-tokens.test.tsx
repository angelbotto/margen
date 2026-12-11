// Lint de diseño: colores solo en definiciones de tokens, escala tipográfica corta e íconos de un solo set.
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

const PORTAL = list("portal/static", ".css").filter(
  (f) => !/(fonts|editorial-reference|review-additions|tokens)\.css$/.test(f),
);
const SIZE = /^(?:var\(--t-(?:xs|sm|base|md|lg|xl)\)|inherit|(?:\d*\.)?\d+em|0|100%)$/;

it("el portal usa la escala tipográfica corta y pesos ligeros", () => {
  const offenders: string[] = [];
  for (const file of PORTAL)
    for (const { selector, declaration } of declarations(read(file))) {
      const [property, ...rest] = declaration.split(":");
      const value = rest.join(":").replace(/!important/, "").trim();
      const where = `${file} · ${selector.slice(0, 50)} · ${declaration.slice(0, 70)}`;
      if (property.trim() === "font-size" && !SIZE.test(value)) offenders.push(where);
      if (property.trim() === "font-weight" && !/^(?:400|500|600|normal|inherit|var\(--peso-(?:normal|medio|fuerte)\))$/.test(value)) offenders.push(where);
      if (property.trim() === "font") {
        const size = value.match(/(?:^|\s)((?:\d*\.)?\d+(?:px|rem|em|%)|clamp\([^)]*\))(?=\/|\s)/);
        if (size && !/^(?:1em|100%)$/.test(size[1])) offenders.push(where);
        const weight = value.match(/^(?:italic\s+)?(\d{3})\s/);
        if (weight && !["400", "500", "600"].includes(weight[1])) offenders.push(where);
      }
    }
  expect(offenders).toEqual([]);
});

it("la escala tipográfica tiene seis pasos y ninguno baja de 11 px", () => {
  const tokens = read("packages/core/styles/tokens.css");
  const steps = [...tokens.matchAll(/--t-(xs|sm|base|md|lg|xl):\s*([^;]+);/g)];
  expect(steps.map((m) => m[1])).toEqual(["xs", "sm", "base", "md", "lg", "xl"]);
  for (const [, , value] of steps)
    for (const px of value.matchAll(/(\d+)px/g)) expect(Number(px[1])).toBeGreaterThanOrEqual(11);
});

const ICON_GLYPHS = /[◐◑▦☷▤⋈×⌃⌄✓✕]/;

it("los íconos salen de un solo set de trazo 1.5", () => {
  const set = JSON.parse(read("packages/core/assets/icons.json"));
  const icons = Object.fromEntries(Object.entries<string>(set).filter(([name]) => name !== "_"));
  for (const [name, markup] of Object.entries(icons)) {
    expect(markup, name).toMatch(/^(?:<(?:path|circle|rect) [^>]*\/>)+$/);
    expect(markup, name).not.toMatch(/fill=|stroke-width=/);
  }
  for (const file of ["packages/core/components/interface.js", "packages/core/components/reader-controls.js"])
    expect(read(file)).toContain(JSON.stringify(icons));
  const strokes = [
    "packages/core/components/interface.js", "packages/core/components/reader-controls.js", "packages/core/components/review.js",
    "packages/core/components/reader.js", "portal/static/access.js", "portal/static/install-command.js",
    "portal/static/portal-shell.css", "portal/static/style.css", "portal/static/upload.css", "portal/static/interface.css",
  ].flatMap((file) => [...read(file).matchAll(/stroke-width\s*[:=]\s*"?([\d.]+)/g)].map((m) => file + " " + m[1]));
  expect(strokes.filter((s) => !s.endsWith(" 1.5"))).toEqual([]);
});

it("el portal no usa glifos de texto como íconos", () => {
  const files = [
    ...list("portal/static", ".html"),
    ...list("portal/static", ".css").filter((f) => !/fonts\.css$/.test(f)),
    "portal/static/app.js", "portal/static/library-controls.js", "portal/static/reader-actions.js", "portal/static/media-embeds.js",
  ];
  const offenders = files.flatMap((file) =>
    read(file).split("\n").flatMap((line, i) => (ICON_GLYPHS.test(line) ? [`${file}:${i + 1} ${line.match(ICON_GLYPHS)![0]}`] : [])),
  );
  expect(offenders).toEqual([]);
});
