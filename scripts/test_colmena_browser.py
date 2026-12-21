"""«Entrar con Colmena» en un navegador real: conectar las dos cuentas, el botón de entrar y los avisos a un canal,
en escritorio y teléfono, claro y oscuro. MARGEN_COLMENA_SHOTS=<carpeta> guarda capturas.
"""
import os
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import test_community_marketplace as harness
from fastapi.testclient import TestClient
from portal import test_channel_hooks, test_colmena

ORIGIN = 'https://portal.test'
SHOTS = os.environ.get('MARGEN_COLMENA_SHOTS')


class ColmenaBrowserTests(unittest.TestCase):
    setUp, tearDown, assert_layout = harness.BrowserTests.setUp, harness.BrowserTests.tearDown, harness.BrowserTests.assert_layout

    @classmethod
    def setUpClass(cls):
        cls.issuer = test_colmena.Issuer()
        cls.addClassCleanup(cls.issuer.server.server_close); cls.addClassCleanup(cls.issuer.server.shutdown)

    def run(self, result=None):
        # Todo el caso, también la creación de la aplicación, con Colmena configurada.
        with patch.dict(os.environ, {'BOTTIFACT_COLMENA_ISSUER': self.issuer.url, 'BOTTIFACT_COLMENA_CLIENT': test_colmena.CLIENT}):
            test_colmena.colmena.signing_keys.cache_clear()
            return super().run(result)

    def page(self, client, width, dark):
        page = harness.BrowserTests.page(self, client)

        def proxy(route):
            # Como la del arnés, pero conserva varias Set-Cookie: una de ellas es la que lee access.js.
            req = route.request
            headers = {k: v for k, v in req.headers.items() if k not in {'host', 'cookie', 'accept-encoding'}}
            response = client.request(req.method, req.url, headers=headers, content=req.post_data_buffer, follow_redirects=False)
            headers = {k: v for k, v in response.headers.items() if k not in {'content-encoding', 'content-length', 'set-cookie'}}
            if cookies := response.headers.get_list('set-cookie'): headers['set-cookie'] = '\n'.join(cookies)
            route.fulfill(status=response.status_code, headers=headers, body=response.content)
        page.context.route(ORIGIN + '/**', proxy)
        page.context.add_init_script('try { localStorage.setItem("bottifact-portal-dark", "%s") } catch {}' % str(dark).lower())
        page.set_viewport_size({'width': width, 'height': 900})
        return page

    def shot(self, page, name, width, dark):
        if SHOTS:
            os.makedirs(SHOTS, exist_ok=True)
            page.screenshot(path=os.path.join(SHOTS, f'{name}-{width}-{"oscuro" if dark else "claro"}.png'), full_page=True)

    def arrive(self, client, sub):
        """La vuelta de Colmena, sin pasar por su pantalla."""
        location = client.get('/auth/colmena', params={'espacio': 'taller'}, follow_redirects=False).headers['location']
        sent = {k: v[0] for k, v in parse_qs(urlsplit(location).query).items()}
        self.issuer.codes['c'] = (self.issuer.sign(self.issuer.claims(nonce=sent['nonce'], sub=sub, name='Ana <b>Ruiz</b>')), sent['code_challenge'])
        return client.get('/auth/colmena/callback', params={'code': 'c', 'state': sent['state']}, follow_redirects=False).headers['location']

    def small_targets(self, page, scope):
        return page.locator(scope + ' :is(button,a.button,select,input):visible').evaluate_all('(all) => all.filter((e) => e.getBoundingClientRect().height < 44).map((e) => e.textContent || e.id)')

    def test_every_screen_on_desktop(self): self.every_screen(1440)

    def test_every_screen_on_the_phone(self): self.every_screen(390)

    def every_screen(self, width):
        owner = self.fixture.owner
        for n, dark in enumerate([False, True]):
            with self.subTest(width=width, dark=dark), patch('portal.channel_hooks.public_addresses', return_value=['93.184.216.34']):
                visitor = TestClient(self.fixture.app, base_url=ORIGIN, headers={'Origin': ORIGIN})
                self.assertEqual(self.arrive(visitor, f'persona:v{n}'), '/auth/colmena/link')
                page = self.page(visitor, width, dark)
                page.goto(ORIGIN + '/auth/colmena/link')
                page.locator('#link-login').wait_for()
                self.assertFalse(page.locator('#link-confirm').is_visible())
                self.assertIn('next=%2Fauth%2Fcolmena%2Flink', page.locator('#link-login').get_attribute('href'))
                page.context.close()

                self.assertEqual(self.arrive(owner, f'persona:{n}'), '/auth/colmena/link')
                page = self.page(owner, width, dark)
                page.goto(ORIGIN + '/auth/colmena/link')
                page.locator('#link-confirm').wait_for()
                self.assertEqual(page.locator('#link-from b').inner_text(), 'Ana <b>Ruiz</b>')
                self.assertIn('owner@example.com', page.locator('#link-to').inner_text())
                self.shot(page, 'conectar', width, dark); self.assert_layout(page)
                page.set_viewport_size({'width': width, 'height': 900})
                self.assertEqual(self.small_targets(page, '#link-card'), [])
                page.locator('#link-confirm').click()
                page.wait_for_url(ORIGIN + '/')

                page.goto(ORIGIN + '/?view=settings&section=agentes')
                card = page.locator('.colmena', has_text='Avisos a un canal')
                card.wait_for()
                self.assertEqual(page.locator('.colmena', has_text='Entrar con Colmena').get_by_role('button').count(), n + 1)
                url = test_channel_hooks.URL.replace('canal-1', f'canal-{n}')
                card.get_by_label('Dirección del webhook').fill(url)
                card.get_by_role('button', name='Crear aviso').click()
                rows = card.locator('.srow')
                page.wait_for_function('(n) => document.querySelectorAll(".colmena .sform").length && document.querySelectorAll(".colmena")[1].querySelectorAll(".srow").length === n', arg=n + 1)
                self.assertIn('termina en wxyz', rows.last.inner_text())
                self.assertNotIn(test_channel_hooks.SECRET, page.content())
                with patch('portal.channel_hooks.post', return_value=('gone', 'Colmena ya no reconoce esta dirección. Crea otra en el canal y agrégala aquí.')):
                    rows.last.get_by_role('button', name='Probar').click()
                    rows.last.get_by_role('button', name='Reanudar').wait_for()
                self.assertIn('ya no reconoce', rows.last.locator('.serr').inner_text())
                self.shot(page, 'avisos', width, dark); self.assert_layout(page)
                page.set_viewport_size({'width': width, 'height': 900})
                if width < 850: self.assertEqual(self.small_targets(page, '.scolmena'), [])
                self.assertFalse(self.errors, self.errors)
                page.context.close()

    def test_the_button_appears_after_entering_once_and_nothing_shows_when_off(self):
        owner = self.fixture.owner
        page = self.page(owner, 1440, False)
        self.arrive(owner, 'persona:1')
        page.goto(ORIGIN + '/auth/colmena/link'); page.locator('#link-confirm').click(); page.wait_for_url(ORIGIN + '/')
        page.wait_for_function('() => localStorage.getItem("margen-colmena-espacio") === "taller"')
        self.assertNotIn('espacio', page.evaluate('document.cookie'))
        owner.post('/api/logout', json={})
        page.goto(ORIGIN + '/login'); page.locator('#colmena').wait_for()
        self.assertEqual(page.locator('#colmena').get_attribute('href'), '/auth/colmena?espacio=taller&next=%2F')
        self.shot(page, 'entrar', 1440, False)
        with patch.dict(os.environ, {'BOTTIFACT_COLMENA_CLIENT': ''}):
            page.goto(ORIGIN + '/login'); page.locator('#access-loading').wait_for(state='hidden')
            self.assertFalse(page.locator('#colmena').is_visible())
            other = self.page(self.fixture.other, 1440, False)
            other.goto(ORIGIN + '/?view=settings&section=agentes'); other.locator('.sagents .connection-form').first.wait_for()
            other.locator('.sbody[aria-busy=false]').wait_for()
            self.assertEqual(other.locator('.colmena').count(), 0)
        self.assertFalse(self.errors, self.errors)


if __name__ == '__main__':
    unittest.main()
