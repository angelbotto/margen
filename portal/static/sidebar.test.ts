import { beforeEach, expect, it, vi } from 'vitest';
import { readFileSync } from 'node:fs';
let nav: HTMLElement;
beforeEach(() => {
  document.body.innerHTML = '<nav class="tabs"><button data-view="mine">Mine</button><button data-view="shared">Shared</button><button data-view="brain">Graph</button><button data-view="admin" hidden>Admin</button></nav>';
  nav = document.querySelector('nav')!;
  window.eval(readFileSync('portal/static/sidebar.js', 'utf8'));
});
it('moves existing destinations without dropping handlers or revealing admin', () => {
  const shared = nav.querySelector<HTMLButtonElement>('[data-view=shared]')!;
  const click = vi.fn(); shared.addEventListener('click', click);
  (window as any).MargenSidebar.init(nav);
  (window as any).MargenSidebar.init(nav);
  expect(nav.querySelectorAll('.nav-group')).toHaveLength(2);
  expect(nav.querySelector('.nav-library [data-view=shared]')).toBe(shared);
  shared.click(); expect(click).toHaveBeenCalledOnce();
  expect(nav.querySelector<HTMLButtonElement>('[data-view=admin]')!.hidden).toBe(true);
  expect(nav.querySelector('.nav-settings [data-view=admin]')).not.toBeNull();
});
it('shows five entries and keeps every other view one step away', () => {
  document.body.innerHTML = '<nav class="tabs">' + ['mine', 'brain', 'insights', 'work', 'saved', 'shared', 'inbox', 'public', 'notifications', 'archived', 'all', 'admin', 'themes', 'components', 'developers', 'connections']
    .map((v) => '<button data-view="' + v + '">' + v + (v === 'notifications' ? ' <span id="notification-count"></span>' : '') + '</button>').join('') + '</nav>';
  nav = document.querySelector('nav')!;
  (window as any).MargenSidebar.init(nav);
  const visible = [...nav.querySelectorAll('.nav-library > [data-view], .nav-parent > [data-view]')].map((b) => (b as HTMLElement).dataset.view);
  expect(visible.sort()).toEqual(['archived', 'inbox', 'mine', 'shared']);
  expect(nav.querySelector('.nav-settings > summary')!.textContent).toBe('Ajustes');
  expect(nav.querySelectorAll('[data-view]')).toHaveLength(16);
  const more = nav.querySelector<HTMLElement>('#nav-library-more')!, toggle = nav.querySelector<HTMLButtonElement>('.nav-toggle')!;
  expect(more.hidden).toBe(true);
  toggle.click();
  expect(more.hidden).toBe(false);
  expect(toggle.getAttribute('aria-expanded')).toBe('true');
});
it('opens the group that holds the active view and flags pending notices', async () => {
  document.body.innerHTML = '<nav class="tabs"><button data-view="mine">mine</button><button data-view="saved">saved</button><button data-view="notifications">Avisos <span id="notification-count"></span></button><button data-view="themes">themes</button></nav>';
  nav = document.querySelector('nav')!;
  (window as any).MargenSidebar.init(nav);
  const settings = nav.querySelector<HTMLDetailsElement>('.nav-settings')!;
  expect(settings.open).toBe(false);
  nav.querySelector('[data-view=themes]')!.classList.add('active');
  nav.querySelector('#notification-count')!.textContent = '2';
  await new Promise((r) => setTimeout(r));
  expect(settings.open).toBe(true);
  expect(nav.querySelector<HTMLElement>('.nav-dot')!.hidden).toBe(false);
  nav.querySelector('[data-view=themes]')!.classList.remove('active');
  nav.querySelector('[data-view=saved]')!.classList.add('active');
  await new Promise((r) => setTimeout(r));
  expect(nav.querySelector<HTMLElement>('#nav-library-more')!.hidden).toBe(false);
});
it('searches all spaces, preserves focus and uses selected rows as toggles', () => {
  const sidebar = (window as any).MargenSidebar;
  sidebar.init(nav);
  const onSelect = vi.fn();
  const props = {id:'company-nav', label:'Espacios', values:['Ágora','B','C','D','E','F','G','<img src=x>'], selected:'Ágora', onSelect, open:true};
  sidebar.facets(nav, props);
  const input = nav.querySelector<HTMLInputElement>('input')!;
  input.focus(); input.value = 'agora'; input.dispatchEvent(new Event('input'));
  const rows = [...nav.querySelectorAll<HTMLButtonElement>('[data-value]')];
  expect(rows.filter(b => !b.hidden)).toHaveLength(1);
  rows[0].click(); expect(onSelect).toHaveBeenLastCalledWith('');
  sidebar.facets(nav, {...props, selected:''});
  expect(document.activeElement).toBe(input);
  expect(rows[0].getAttribute('aria-pressed')).toBe('false');
  expect(nav.querySelector('img')).toBeNull();
  input.value = 'missing'; input.dispatchEvent(new Event('input'));
  expect(nav.querySelector<HTMLElement>('[role=status]')!.hidden).toBe(false);
});
