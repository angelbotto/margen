/* Margen · personalización del documento (scripts/look.py).
   La paleta, las letras, los radios y la densidad propias viajan en <style data-margen-marca>.
   Este módulo solo añade la marca al selector de temas y la apaga cuando el lector elige otro
   tema o tipografía; nada más depende de él. */
(() => {
  const data = document.querySelector('script[type="application/json"][data-margen-marca]');
  if (!data) return;
  let spec = {};
  try { spec = JSON.parse(data.textContent); } catch { return; }
  const root = document.documentElement;
  const name = spec.name || 'Marca del documento';
  const key = 'margen-marca:' + (document.querySelector('meta[name="nota-documento"]')?.content || location.pathname);
  const modes = { light: 'Claro', dark: 'Oscuro', system: 'Sistema' };
  let state = {};
  try { state = JSON.parse(localStorage.getItem(key) || '{}') || {}; } catch {}
  const save = () => { try { localStorage.setItem(key, JSON.stringify(state)); } catch {} };
  const palette = () => Boolean(spec.palette) && !state.paletteOff;
  function apply() {
    root.toggleAttribute('data-marca-apagada', !palette());
    root.toggleAttribute('data-marca-letras-apagada', Boolean(state.fontsOff));
  }
  function sync() {
    if (!spec.palette) return;
    const on = palette();
    document.querySelectorAll('[data-elegir-marca]').forEach(input => { input.checked = on; });
    if (!on) return;
    document.querySelectorAll('[data-elegir-tema]').forEach(input => { input.checked = false; });
    const mode = window.NotaTemas?.get().effective || root.dataset.colorMode || 'light';
    const current = name + ' · ' + (modes[mode] || '');
    document.querySelectorAll('[data-tema-actual]').forEach(label => { label.textContent = current; });
    document.querySelectorAll('[data-apariencia-menu] > summary').forEach(summary => {
      summary.setAttribute('aria-label', (summary.closest('.bottifact-toolbar') ? 'Preferencias. ' : 'Apariencia. ') + current + '.');
    });
  }
  function card(list) {
    const group = list.querySelector('[data-elegir-tema]')?.name;
    const label = document.createElement('label');
    label.dataset.temaFamilia = 'marca';
    label.dataset.marcaPropia = '';
    const input = document.createElement('input');
    input.type = 'radio';
    if (group) input.name = group;
    input.value = '';
    input.dataset.elegirMarca = '';
    const swatch = document.createElement('span');
    swatch.className = 'paleta-mini';
    swatch.dataset.muestraTema = 'marca';
    swatch.dataset.muestraMarca = '';
    swatch.setAttribute('aria-hidden', 'true');
    swatch.append(document.createElement('i'), document.createElement('b'));
    const text = document.createElement('span');
    const detail = document.createElement('small');
    text.textContent = name;
    detail.textContent = 'Identidad de este documento';
    text.append(detail);
    label.append(input, swatch, text);
    list.prepend(label);
  }
  if (spec.palette) document.querySelectorAll('.apariencia-colores').forEach(card);
  document.addEventListener('change', event => {
    const target = event.target;
    if (target.matches('[data-elegir-marca]')) {
      state.paletteOff = false; state.fontsOff = false; save(); apply();
      window.NotaTemas?.set({});
    } else if (target.matches('[data-elegir-tema]') && spec.palette) {
      state.paletteOff = true; save(); apply();
      // The reader already announced the theme while the brand was still on; announce it again.
      window.NotaTemas?.set({});
    } else if (target.matches('[data-elegir-estilo]') && spec.fonts) {
      state.fontsOff = true; save(); apply();
    }
    sync();
  });
  document.addEventListener('nota:tema', sync);
  window.MargenMarca = Object.freeze({
    name,
    active: palette,
    set(on) { state.paletteOff = !on; save(); apply(); sync(); },
  });
  apply();
  sync();
})();
