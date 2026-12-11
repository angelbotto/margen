import {describe, expect, it} from 'vitest';
import {createHash} from 'node:crypto';
import {readFileSync, readdirSync} from 'node:fs';

const dir = 'portal/static/app/';
const modules = readdirSync(dir).filter((f) => f.endsWith('.js'));
const sources: Record<string, string> = {'../app.js': readFileSync('portal/static/app.js', 'utf8')};
for (const f of modules) sources[f] = readFileSync(dir + f, 'utf8');
const hash = (path: string) => createHash('sha256').update(readFileSync(path)).digest('hex').slice(0, 12);
const imports = (source: string) => [...source.matchAll(/\b(?:from|import)\s+"([^"]+)"/g)].map((m) => m[1]);

describe('módulos del portal', () => {
  it('cada import lleva el hash de su archivo, como el ?v= de las páginas', () => {
    for (const [name, source] of Object.entries(sources))
      for (const spec of imports(source)) {
        const [path, version] = spec.split('?v=');
        const target = name === '../app.js' ? 'portal/static/' + path.slice(2) : dir + path.slice(2);
        expect(version, name + ' → ' + spec + ' (node scripts/version_portal_modules.mjs)').toBe(hash(target));
      }
  });
  it('las áreas sólo importan core.js; lo que comparten va por portal', () => {
    for (const f of modules) if (f !== 'core.js')
      for (const spec of imports(sources[f])) expect(spec.split('?')[0], f).toBe('./core.js');
    expect(imports(sources['core.js'])).toEqual([]);
  });
  it('index.html carga app.js como módulo y precarga cada área', () => {
    const html = readFileSync('portal/static/index.html', 'utf8');
    expect(html).toContain('<script type="module" src="/static/app.js"></script>');
    for (const f of modules) expect(html, f).toContain('<link rel="modulepreload" href="/static/app/' + f + '">');
  });
});
