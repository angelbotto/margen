/* Organize existing navigation nodes without replacing handlers or state. */
window.MargenSidebar = (() => {
  const el = (tag, text, cls) => {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  };
  const normalized = (value) => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const icon = (name) => window.BottifactUI ? [window.BottifactUI.icon(name)] : [];
  // Five entries: Biblioteca (its other views fold under it), Compartidos, Comentarios, Archivo and Ajustes.
  const LIBRARY_MORE = ['saved', 'public', 'work', 'brain', 'insights'];
  const SETTINGS = ['notifications', 'themes', 'components', 'developers', 'connections', 'all', 'admin'];
  function init(nav) {
    if (nav.dataset.organized) return;
    nav.dataset.organized = 'true';
    const pick = (view) => nav.querySelector('[data-view="' + view + '"]');
    const library = el('section', null, 'nav-group nav-library');
    library.setAttribute('aria-label', 'Biblioteca');
    const more = el('div', null, 'nav-sub');
    more.id = 'nav-library-more';
    more.hidden = true;
    more.append(...LIBRARY_MORE.map(pick).filter(Boolean));
    const toggle = el('button', null, 'nav-toggle');
    toggle.type = 'button';
    toggle.setAttribute('aria-controls', more.id);
    toggle.setAttribute('aria-expanded', 'false');
    toggle.setAttribute('aria-label', 'Más vistas de la biblioteca');
    toggle.title = 'Más vistas de la biblioteca';
    toggle.append(...icon('chevron-down'));
    const expand = (open) => {
      more.hidden = !open;
      toggle.setAttribute('aria-expanded', String(open));
    };
    toggle.addEventListener('click', () => expand(more.hidden));
    const home = el('div', null, 'nav-parent');
    home.append(...[pick('mine'), toggle].filter(Boolean));
    library.append(home, more, ...['shared', 'inbox', 'archived'].map(pick).filter(Boolean));
    const settings = el('details', null, 'nav-group nav-account nav-settings');
    settings.setAttribute('aria-label', 'Ajustes');
    const summary = el('summary');
    const dot = el('span', null, 'nav-dot');
    dot.hidden = true;
    summary.append(...icon('settings'), el('span', 'Ajustes', 'bf-control-label'), dot);
    settings.append(summary, ...SETTINGS.map(pick).filter(Boolean));
    nav.append(library, settings);
    // The active view and pending notices stay visible even inside a folded group.
    const reveal = () => {
      const active = nav.querySelector('[data-view].active');
      if (active && more.contains(active)) expand(true);
      if (active && settings.contains(active)) settings.open = true;
      dot.hidden = !pick('notifications')?.textContent.match(/\d/);
    };
    new MutationObserver(reveal).observe(nav, {subtree: true, attributes: true, attributeFilter: ['class'], childList: true, characterData: true});
    reveal();
  }
  function facets(nav, {id, label, values, selected, onSelect, open = false}) {
    let group = nav.querySelector('#' + id);
    if (!group) {
      group = el('details', null, 'category-nav sidebar-facets ' + (id === 'company-nav' ? 'company-nav' : ''));
      group.id = id;
      group.open = open;
      const summary = el('summary');
      summary.append(el('span', label), el('span', '', 'nav-count'));
      const search = el('input');
      search.type = 'search';
      search.placeholder = 'Buscar ' + label.toLowerCase();
      search.setAttribute('aria-label', search.placeholder);
      const list = el('div', null, 'sidebar-facet-list');
      const empty = el('p', 'Sin coincidencias.', 'sidebar-no-matches');
      empty.setAttribute('role', 'status');
      empty.hidden = true;
      group.append(summary, search, list, empty);
      search.addEventListener('input', () => {
        let count = 0;
        for (const button of list.children) {
          button.hidden = !normalized(button.dataset.value).includes(normalized(search.value.trim()));
          if (!button.hidden) count++;
        }
        empty.hidden = count > 0;
      });
      nav.insertBefore(group, nav.querySelector('.nav-account'));
    }
    group.hidden = !values.length;
    group.querySelector('.nav-count').textContent = String(values.length);
    const key = JSON.stringify(values);
    const list = group.querySelector('.sidebar-facet-list');
    group.onSelect = onSelect;
    if (group.dataset.values !== key) {
      group.dataset.values = key;
      list.replaceChildren();
      for (const value of values) {
        const button = el('button');
        button.type = 'button';
        button.dataset.value = value;
        button.title = value;
        if (id === 'company-nav') {
          const initial = el('span', value.slice(0, 2), 'company-initial');
          initial.setAttribute('aria-hidden', 'true');
          button.append(initial);
        }
        button.append(el('span', value, 'nav-label'));
        button.addEventListener('click', () => group.onSelect(button.getAttribute('aria-pressed') === 'true' ? '' : value));
        list.append(button);
      }
      group.querySelector('input').dispatchEvent(new Event('input'));
    }
    group.querySelector('input').hidden = values.length < 7;
    for (const button of list.children) {
      const chosen = button.dataset.value === selected;
      button.classList.toggle('chosen', chosen);
      button.setAttribute('aria-pressed', String(chosen));
    }
    if (selected) group.open = true;
  }
  return {init, facets};
})();
