"""Las llaves para otra aplicación (leer, comentar o cambiar quién ve) en un navegador real: crearlas, ver qué puede y cuándo vence, y quitarla.

MARGEN_LLAVES_SHOTS=<carpeta> guarda capturas a 1440 y 390, claro y oscuro.
"""
import os
import unittest

import test_community_marketplace as harness
from fastapi.testclient import TestClient
from portal.test_app import ORIGIN

SHOTS = os.environ.get('MARGEN_LLAVES_SHOTS')
MANAGE = ('manage', 'Cambiar quién ve', 'No puede abrirlo a cualquiera')
CASES = {(1440, False): ('review', 'Leer y comentar', 'sale con tu nombre'), (1440, True): MANAGE,
         (390, False): MANAGE, (390, True): ('read', 'Solo leer', 'No escribe nada')}


class LimitedKeysBrowserTests(unittest.TestCase):
    setUp = harness.BrowserTests.setUp
    tearDown = harness.BrowserTests.tearDown

    def test_create_read_and_revoke(self):
        owner = self.fixture.owner
        owner.post('/api/tokens', json={'label': 'Mi portátil · Claude'})
        for width in (1440, 390):
            for dark in (False, True):
                with self.subTest(width=width, dark=dark):
                    page = harness.BrowserTests.page(self, owner)
                    page.context.add_init_script('try { localStorage.setItem("bottifact-portal-dark", %s) } catch {}' % ('"true"' if dark else '"false"'))
                    page.set_viewport_size({'width': width, 'height': 900 if width > 600 else 844})
                    page.goto(ORIGIN + '/?view=settings&section=agentes')
                    form = page.locator('.limited-key'); form.wait_for(); rows = page.locator('.token-row')
                    self.assertEqual(rows.count(), 1)
                    form.get_by_role('button', name='Crear llave').click()
                    self.assertEqual(len(owner.get('/api/tokens').json()['tokens']), 1)
                    form.get_by_label('Llave para otra aplicación tuya').fill('Herdr'); self.assertIn('No escribe nada', form.text_content())
                    access, name, says = CASES[width, dark]; form.get_by_label('Qué puede hacer').select_option(access); self.assertIn(says, form.text_content())
                    form.get_by_label('Cuánto dura').select_option('30')
                    form.get_by_role('button', name='Crear llave').click()
                    row = rows.filter(has_text='Herdr'); row.wait_for(); self.assertIn(name + ' · vence el', row.text_content())
                    token = form.locator('.connection-secret').text_content()
                    key = TestClient(self.fixture.app, base_url=ORIGIN, headers={'Authorization': 'Bearer ' + token})
                    self.assertEqual((key.get('/api/session').status_code, key.get('/api/tokens').status_code), (200, 403)); self.assertEqual(key.get('/api/session').json()['user']['access'], access)
                    self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'))
                    if SHOTS:
                        os.makedirs(SHOTS, exist_ok=True)
                        form.scroll_into_view_if_needed(); form.locator('.connection-secret').evaluate('e => { e.textContent = "bf_········ (oculta en la captura)"; }')
                        page.screenshot(path=os.path.join(SHOTS, f'llave-{width}-{"oscuro" if dark else "claro"}.png'))
                    row.get_by_role('button', name='Revocar la llave Herdr').click(); row.wait_for(state='detached')
                    self.assertEqual(key.get('/api/session').status_code, 401); self.assertEqual(rows.count(), 1)
                    page.context.close()
        self.assertEqual(self.errors, [])


    def test_link_opens_with_the_access_already_chosen(self):
        for query, access, name in [('&llave=manage&nombre=Herdr%20%C2%B7%20MacBook', 'manage', 'Herdr · MacBook'), ('&llave=todo&nombre=X', 'read', ''), ('&llave=constructor', 'read', ''), ('', 'read', '')]:
            with self.subTest(query=query):
                page = harness.BrowserTests.page(self, self.fixture.owner); page.goto(ORIGIN + '/?view=settings&section=agentes' + query)
                form = page.locator('.limited-key'); form.wait_for()
                self.assertEqual(form.get_by_label('Qué puede hacer').input_value(), access); self.assertEqual(form.get_by_label('Llave para otra aplicación tuya').input_value(), name)
                self.assertEqual('No puede abrirlo a cualquiera' in form.text_content(), access == 'manage')
                self.assertEqual(self.fixture.owner.get('/api/tokens').json()['tokens'], [])
                page.context.close()
        self.assertEqual(self.errors, [])


if __name__ == '__main__': unittest.main()
