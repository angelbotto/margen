// Stamps each relative import of the portal modules with the content hash of its target, the same
// sha256[:12] that portal pages use for ?v=, so /static/app/* is cached as immutable like the rest.
// Leaves first: a module's hash covers the hashes it imports, so a change reaches app.js and index.html.
// Usage: node scripts/version_portal_modules.mjs [--check]
import { createHash } from 'node:crypto';
import { readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { dirname, join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const STATIC = resolve(dirname(fileURLToPath(import.meta.url)), '../portal/static');
const IMPORT = /(\bfrom\s+|\bimport\s+)"(\.{1,2}\/[^"?]+\.js)(?:\?v=[0-9a-f]*)?"/g;
const files = [join(STATIC, 'app.js'), ...readdirSync(join(STATIC, 'app')).filter((f) => f.endsWith('.js')).map((f) => join(STATIC, 'app', f))];
const hash = (path) => createHash('sha256').update(readFileSync(path)).digest('hex').slice(0, 12);
const deps = (path) => [...readFileSync(path, 'utf8').matchAll(IMPORT)].map((m) => resolve(dirname(path), m[2]));

const check = process.argv.includes('--check');
const done = new Set(), visiting = new Set(), stale = [];
function stamp(path) {
  if (done.has(path)) return;
  if (visiting.has(path)) throw Error('Import cycle at ' + relative(STATIC, path) + ': cross-area calls go through `portal` in app/core.js.');
  visiting.add(path);
  deps(path).forEach(stamp);
  const before = readFileSync(path, 'utf8');
  const after = before.replace(IMPORT, (_, head, spec) => head + '"' + spec + '?v=' + hash(resolve(dirname(path), spec)) + '"');
  if (after !== before) {
    stale.push(relative(STATIC, path));
    if (!check) writeFileSync(path, after);
  }
  visiting.delete(path);
  done.add(path);
}
files.forEach(stamp);
if (check && stale.length) {
  console.error('Stale import versions in ' + stale.join(', ') + '. Run: node scripts/version_portal_modules.mjs');
  process.exit(1);
}
