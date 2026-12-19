"""Portal de cada persona en un navegador real: menú de cinco entradas, menú plegado al leer, «Nuevo» con tres caminos,
Ajustes por secciones, Compartir → Actividad y la vista sin cuenta, en escritorio y teléfono, claro y oscuro.

MARGEN_USUARIOS_SHOTS=<carpeta> guarda capturas de cada pantalla a 1440 y 390, claro y oscuro.
"""
import os
import time
import unittest

import test_community_marketplace as harness
from portal import test_app

SHOTS = os.environ.get('MARGEN_USUARIOS_SHOTS')
ORIGIN = 'https://portal.test'
MAIN = ['mine', 'shared', 'saved', 'inbox', 'public']


class PortalUsuariosTests(unittest.TestCase):
    setUp = harness.BrowserTests.setUp
    tearDown = harness.BrowserTests.tearDown
    assert_layout = harness.BrowserTests.assert_layout

    def page(self, client, width=1440, dark=False):
        page = harness.BrowserTests.page(self, client)
        page.context.add_init_script('try { localStorage.setItem("bottifact-portal-dark", %s) } catch {}' % ('"true"' if dark else '"false"'))
        page.set_viewport_size({'width': width, 'height': 900 if width > 600 else 844})
        return page

    def library(self, page):
        page.goto(ORIGIN + '/')
        page.locator('#profile-name', has_text='Propietaria').wait_for(state='attached')
        page.locator('#results .card').first.wait_for()

    def shot(self, page, name, width, dark):
        if SHOTS:
            os.makedirs(SHOTS, exist_ok=True)
            page.screenshot(path=os.path.join(SHOTS, f'{name}-{width}-{"oscuro" if dark else "claro"}.png'))

    def seed_readers(self):
        f = self.fixture
        people = [f.store.user(f'lector{i}@example.com', n) for i, n in enumerate(['Ana Restrepo', 'Bruno Díaz'])]
        now = int(time.time())
        day = time.strftime('%Y-%m-%d', time.gmtime(now))
        with f.store.db() as db:
            for k, person in enumerate(people):
                db.execute('INSERT OR IGNORE INTO artifact_views VALUES(?,?,?,?,?,?)', (f.a['id'], person['id'], day, now - 900, now - k * 600, 2 + k))
            db.execute('INSERT INTO artifact_visits VALUES(?,?,?) ON CONFLICT(artifact,day) DO UPDATE SET views=views+excluded.views', (f.a['id'], day, 5))

    def test_menu_new_and_settings_on_desktop_and_phone(self):
        for width in (1440, 390):
            for dark in (False, True):
                with self.subTest(width=width, dark=dark):
                    page = self.page(self.fixture.owner, width, dark)
                    self.library(page)
                    self.assertEqual(page.evaluate('document.documentElement.hasAttribute("data-dark")'), dark)
                    self.assertEqual([b.get_attribute('data-view') for b in page.locator('#portal-sidebar .nav-main > [data-view]').all()], MAIN)
                    self.assertEqual(page.locator('#portal-sidebar .nav-tools > summary').text_content(), 'Herramientas')
                    self.assertFalse(page.locator('#portal-sidebar .nav-inside').is_visible())
                    chips = page.locator('#view-tabs [data-chip]')
                    self.assertEqual(chips.all_text_contents(), ['Todos', 'Borradores', 'Compartidos por mí', 'Archivados'])
                    if width > 600:
                        self.assertTrue(page.locator('#portal-sidebar .nav-main').is_visible())
                        self.assertFalse(page.locator('#tabbar').is_visible())
                        new = page.locator('#nav-new')
                    else:
                        self.assertFalse(page.locator('#portal-sidebar').is_visible())
                        self.assertTrue(page.locator('#tabbar').is_visible())
                        self.assertEqual(page.locator('#tabbar button').count(), 5)
                        new = page.locator('#tabbar .tabbar-new')
                    self.shot(page, 'mis-documentos', width, dark)
                    self.assert_layout(page)
                    page.set_viewport_size({'width': width, 'height': 900 if width > 600 else 844})

                    new.click()
                    dialog = page.locator('#new-dialog[open]')
                    dialog.wait_for()
                    self.assertEqual(dialog.locator('[data-path]').all_inner_texts().__len__(), 3)
                    self.assertEqual(dialog.locator('[data-path][aria-pressed=true]').get_attribute('data-path'), 'style')
                    self.assertEqual(dialog.locator('[data-estilo][aria-checked=true]').get_attribute('data-estilo'), 'producto')
                    self.shot(page, 'nuevo', width, dark)
                    dialog.locator('[data-path=upload]').click()
                    dialog.locator('input[type=file]').wait_for(state='attached')
                    dialog.locator('[data-path=agent]').click()
                    self.assertIn('Margen', dialog.locator('pre').inner_text())
                    self.assert_layout(page)
                    page.set_viewport_size({'width': width, 'height': 900 if width > 600 else 844})
                    page.keyboard.press('Escape')

                    page.goto(ORIGIN + '/?view=settings&section=lectura')
                    page.locator('.settings .sprev').wait_for()
                    self.assertEqual(page.locator('.settings .snav [data-section]').count(), 6)
                    self.assertEqual(page.locator('.settings .snav [aria-current=page]').get_attribute('data-section'), 'lectura')
                    self.shot(page, 'ajustes', width, dark)
                    page.locator('.settings .snav [data-section=privacidad]').click()
                    page.locator('.settings .sw[role=switch]').wait_for()
                    self.assertIn('section=privacidad', page.url)
                    self.assert_layout(page)
                    self.assertFalse(self.errors, self.errors)
                    page.context.close()

    def test_reading_keeps_the_menu_folded_and_share_shows_activity(self):
        self.seed_readers()
        for width in (1440, 390):
            for dark in (False, True):
                with self.subTest(width=width, dark=dark):
                    page = self.page(self.fixture.owner, width, dark)
                    page.goto(ORIGIN + '/a/' + self.fixture.a['id'])
                    page.locator('#reader-strip:not([hidden])').wait_for()
                    page.wait_for_function('() => !!document.querySelector("#review-status").textContent')
                    # Reading: the menu stays folded and the document takes the whole screen.
                    self.assertFalse(page.locator('#portal-sidebar').is_visible())
                    self.assertEqual(page.locator('#artifact-frame').bounding_box()['x'], 0)
                    self.assertEqual(page.locator('#artifact-frame').bounding_box()['width'], width)
                    self.shot(page, 'documento', width, dark)
                    toggle = page.locator('#reader-strip .reader-strip-menu-toggle')
                    toggle.click()
                    page.locator('#portal-sidebar .nav-main').wait_for(state='visible')
                    self.assertTrue(page.locator('#reader').evaluate('(e)=>e.inert'))
                    self.assertEqual(toggle.get_attribute('aria-expanded'), 'true')
                    self.shot(page, 'documento-menu', width, dark)
                    page.keyboard.press('Escape')
                    page.wait_for_function('() => !document.body.classList.contains("sidebar-open")')
                    self.assertFalse(page.locator('#reader').evaluate('(e)=>e.inert'))

                    page.locator('#reader-strip .reader-strip-share').click()
                    page.locator('#share-dialog[open]').wait_for()
                    page.locator('#share-dialog [data-tab=activity]').click()
                    readers = page.locator('#share-dialog .share-activity .ui-t')
                    readers.wait_for()
                    self.assertIn('lector0@example.com', readers.inner_text())
                    self.assertIn('Ocultar mis lecturas', page.locator('#share-dialog .share-activity').inner_text())
                    self.shot(page, 'compartir-actividad', width, dark)
                    self.assert_layout(page)
                    self.assertFalse(self.errors, self.errors)
                    page.context.close()

    def test_people_without_an_account_read_or_meet_the_private_screen(self):
        f = self.fixture
        f.owner.put('/api/artifacts/' + f.a['id'] + '/access', json={'visibility': 'public', 'comments': 'readers', 'grants': [], 'guests': False})
        private = f.owner.post('/api/artifacts', json={'title': 'Privado', 'html': test_app.HTML.replace('informe-prueba', 'privado')}).json()
        for width in (1440, 390):
            for dark in (False, True):
                with self.subTest(width=width, dark=dark):
                    page = self.page(f.guest, width, dark)
                    page.goto(ORIGIN + '/a/' + f.a['id'])
                    page.locator('#reader-strip:not([hidden])').wait_for()
                    login = page.locator('#reader-strip .reader-strip-login')
                    login.wait_for(state='visible')
                    self.assertIn('/login', login.get_attribute('href'))
                    self.assertFalse(page.locator('#reader-strip .reader-strip-menu-toggle').is_visible())
                    self.assertFalse(page.locator('#reader-strip .reader-strip-share').is_visible())
                    if width > 600:
                        self.assertTrue(page.locator('#reader-strip .reader-strip-guest').is_visible())
                    self.shot(page, 'sin-cuenta', width, dark)
                    self.assert_layout(page)
                    page.set_viewport_size({'width': width, 'height': 900 if width > 600 else 844})
                    page.goto(ORIGIN + '/a/' + private['id'])
                    page.get_by_role('heading', name='Este documento es privado').wait_for()
                    self.shot(page, 'sin-acceso', width, dark)
                    self.assertFalse(self.errors, self.errors)
                    page.context.close()


if __name__ == '__main__':
    unittest.main()
