/* Organize existing navigation nodes without replacing handlers or state. */
window.MargenSidebar = (() => {
  const el = (tag, text, cls) => {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  };
  const normalized = (value) => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  // Menú por lo que la persona hace: cinco entradas fijas, espacios a la vista y un grupo «Herramientas» plegable.
  const MAIN = ['mine', 'shared', 'saved', 'inbox', 'public'];
  const TOOLS = ['work', 'brain', 'insights'];
  const ADMIN = ['admin', 'all'];
  // Estas vistas conservan su ruta, pero viven dentro de otra: un filtro, una pestaña o una sección de Ajustes.
  const INSIDE = {archived: 'mine', notifications: 'inbox', themes: 'public', components: 'public'};
  const TOOLS_KEY = 'margen-nav-herramientas';
  function init(nav) {
    if (nav.dataset.organized) return;
    nav.dataset.organized = 'true';
    const pick = (view) => nav.querySelector('[data-view="' + view + '"]');
    const main = el('section', null, 'nav-group nav-main');
    main.setAttribute('aria-label', 'Biblioteca');
    main.append(...MAIN.map(pick).filter(Boolean));
    const tools = el('details', null, 'nav-group nav-tools');
    tools.setAttribute('aria-label', 'Herramientas');
    const summary = el('summary');
    summary.append(el('span', 'Herramientas', 'nav-tools-label'), ...(window.BottifactUI ? [window.BottifactUI.icon('chevron-down')] : []));
    tools.append(summary, ...TOOLS.map(pick).filter(Boolean));
    try { tools.open = localStorage.getItem(TOOLS_KEY) !== 'false'; } catch { tools.open = true; }
    tools.addEventListener('toggle', () => { try { localStorage.setItem(TOOLS_KEY, String(tools.open)); } catch { /* preferencia opcional */ } });
    const admin = el('section', null, 'nav-group nav-admin');
    admin.setAttribute('aria-label', 'Administración');
    admin.append(...ADMIN.map(pick).filter(Boolean));
    const inside = el('div', null, 'nav-inside');
    inside.hidden = true;
    inside.append(...[...nav.querySelectorAll('[data-view]')].filter((b) => !main.contains(b) && !tools.contains(b) && !admin.contains(b)));
    nav.append(main, tools, admin, inside);
    // The active view lights its entry even when it lives inside another one; a folded group opens for it.
    const reveal = () => {
      const active = nav.querySelector('[data-view].active');
      const view = active?.dataset.view;
      for (const button of main.querySelectorAll('[data-view]')) {
        const within = !!view && INSIDE[view] === button.dataset.view;
        if (button.classList.contains('within') !== within) button.classList.toggle('within', within);
      }
      if (active && tools.contains(active)) tools.open = true;
      const none = ![...admin.children].some((b) => !b.hidden);
      if (admin.hidden !== none) admin.hidden = none;
    };
    new MutationObserver(reveal).observe(nav, {subtree: true, attributes: true, attributeFilter: ['class', 'hidden'], childList: true, characterData: true});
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
      nav.insertBefore(group, nav.querySelector('.nav-tools') || nav.querySelector('.nav-account'));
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
          const initial = el('span', value.slice(0, 1).toUpperCase(), 'company-initial');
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
  return {init, facets, INSIDE};
})();
