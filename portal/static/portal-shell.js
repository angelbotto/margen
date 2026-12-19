/* Portal navigation owns chrome only. Artifact readers keep their own controls. */
window.MargenPortalShell = (() => {
  const $ = (selector) => document.querySelector(selector);
  const sidebar = $('#portal-sidebar');
  if (!sidebar) return {updateIdentity() {}, openMenu() {}};
  const toggle = $('#sidebar-toggle'), close = $('#sidebar-close');
  const trigger = $('#profile-trigger'), menu = $('#profile-menu');
  const mobile = matchMedia('(max-width: 850px)');
  // While reading, the menu stays folded and the document takes the whole window; a button opens it over the page.
  const reading = () => document.body.classList.contains('reading');
  const drawer = () => mobile.matches || reading();
  const background = [$('.shell-topbar'), $('#main'), $('#footer'), $('#tabbar')];
  let drawerOpen = false, collapsed = false, wasMobile = mobile.matches, opener = null;
  try { collapsed = localStorage.getItem('margen-sidebar-collapsed') === 'true'; } catch { /* optional preference */ }
  const visible = (root) => [...root.querySelectorAll('a[href],button,input,select,summary,[tabindex="0"]')]
    .filter((node) => !node.disabled && !node.closest('[hidden]') && node.getClientRects().length);
  function closeProfile(restore = false) {
    menu.hidden = true;
    trigger.setAttribute('aria-expanded', 'false');
    if (restore) trigger.focus();
  }
  function sync() {
    document.body.classList.toggle('sidebar-collapsed', collapsed && !drawer());
    document.body.classList.toggle('sidebar-open', drawerOpen && drawer());
    sidebar.inert = drawer() && !drawerOpen;
    $('#sidebar-backdrop').hidden = !drawerOpen;
    for (const node of background) if (node) node.inert = drawerOpen;
    if ($('#reader')) $('#reader').inert = drawerOpen;
    if (drawerOpen) {
      sidebar.setAttribute('role', 'dialog');
      sidebar.setAttribute('aria-modal', 'true');
    } else {
      sidebar.removeAttribute('role');
      sidebar.removeAttribute('aria-modal');
    }
    toggle.setAttribute('aria-expanded', String(mobile.matches ? drawerOpen : !collapsed));
    toggle.setAttribute('aria-label', mobile.matches ? 'Abrir navegación' : collapsed ? 'Expandir navegación' : 'Contraer navegación');
    for (const button of document.querySelectorAll('[data-open-menu],#tabbar [data-tab=more]')) button.setAttribute('aria-expanded', String(drawerOpen));
  }
  function setDrawer(open, restore = true) {
    if (open) opener = document.activeElement;
    drawerOpen = open;
    closeProfile();
    sync();
    if (open) close.focus();
    else if (restore) (opener?.isConnected && opener !== document.body ? opener : toggle).focus();
  }
  toggle.addEventListener('click', () => {
    if (mobile.matches) return setDrawer(true);
    collapsed = !collapsed;
    closeProfile();
    try { localStorage.setItem('margen-sidebar-collapsed', String(collapsed)); } catch { /* optional preference */ }
    sync();
  });
  close.addEventListener('click', () => setDrawer(false));
  $('#sidebar-backdrop').addEventListener('click', () => setDrawer(false));
  document.addEventListener('click', (event) => {
    if (event.target.closest('[data-open-menu],#tabbar [data-tab=more]')) setDrawer(true);
  });
  mobile.addEventListener('change', (event) => {
    if (event.matches !== mobile.matches || event.matches === wasMobile) return;
    wasMobile = event.matches;
    const hadFocus = sidebar.contains(document.activeElement);
    if (!reading()) setDrawer(false, mobile.matches && hadFocus);
    else sync();
  });
  trigger.addEventListener('click', () => {
    menu.hidden = !menu.hidden;
    trigger.setAttribute('aria-expanded', String(!menu.hidden));
    if (!menu.hidden) visible(menu)[0]?.focus();
  });
  menu.addEventListener('click', (event) => {
    if (event.target.closest('[role="menuitem"]')) closeProfile(true);
  });
  document.addEventListener('click', (event) => {
    if (!event.target.closest('.sidebar-account')) closeProfile();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
      if (!menu.hidden) { event.preventDefault(); event.stopPropagation(); closeProfile(true); }
      else if (drawerOpen) { event.preventDefault(); setDrawer(false); }
      return;
    }
    if (!menu.hidden && ['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) {
      const items = visible(menu), current = items.indexOf(document.activeElement);
      const next = event.key === 'Home' ? 0 : event.key === 'End' ? items.length - 1 :
        (current + (event.key === 'ArrowUp' ? -1 : 1) + items.length) % items.length;
      event.preventDefault(); items[next]?.focus();
    }
    if (drawerOpen && event.key === 'Tab') {
      const items = visible(sidebar), first = items[0], last = items.at(-1);
      if (event.shiftKey && (document.activeElement === first || document.activeElement === sidebar)) {
        event.preventDefault(); last?.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault(); first?.focus();
      }
    }
  });
  document.addEventListener('focusin', (event) => {
    if (!menu.hidden && !event.target.closest('.sidebar-account')) closeProfile();
  });
  sidebar.addEventListener('click', (event) => {
    if (event.target.closest('button[data-view],[data-new],.sidebar-facet-list button,[data-settings]') && drawerOpen) setDrawer(false, false);
  });
  function updateLocation() {
    for (const button of sidebar.querySelectorAll('[data-view]')) {
      button.title = button.textContent.trim();
      button.setAttribute('aria-label', button.textContent.trim());
    }
  }
  new MutationObserver(updateLocation).observe(document.body, {attributes:true, attributeFilter:['data-view']});
  function updateIdentity(user) {
    const name = user?.name || user?.email || 'Tu cuenta';
    const initials = user ? name.split(/\s+/).filter(Boolean).map((w) => w[0]).slice(0, 2).join('').toUpperCase() : 'M';
    $('#profile-name').textContent = name;
    $('#profile-role').textContent = user?.verified ? (user.email || (user.admin ? 'Administrador' : 'Cuenta personal')) : user ? 'Invitado' : 'Explorar Margen';
    $('#profile-avatar').textContent = initials;
    trigger.setAttribute('aria-label', 'Menú de cuenta: ' + name);
    const account = $('#shell-account');
    if (account) { account.textContent = initials; account.hidden = !user?.verified; }
    updateLocation();
  }
  sync();
  return {updateIdentity, openMenu: () => setDrawer(true), sync};
})();
