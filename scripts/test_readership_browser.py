"""Lectura por persona en un navegador real: panel de administración, actividad del creador y privacidad.

MARGEN_READERSHIP_SHOTS=<carpeta> guarda capturas del panel (1280 y 390, claro y oscuro).
"""
import os
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import test_community_marketplace as harness
from portal import test_app

ADMIN = {'BOTTIFACT_ADMIN_EMAILS': 'owner@example.com'}
SHOTS = os.environ.get('MARGEN_READERSHIP_SHOTS')


class ReadershipBrowserTests(unittest.TestCase):
    setUp = harness.BrowserTests.setUp
    tearDown = harness.BrowserTests.tearDown
    page = harness.BrowserTests.page
    assert_layout = harness.BrowserTests.assert_layout

    def seed(self):
        f = self.fixture
        f.owner.put('/api/creator/analytics', json={'enabled': True})
        f.owner.put(f.path + '/access', json={'visibility': 'public', 'comments': 'readers', 'grants': [], 'guests': False})
        titles = ['Plan comercial 2027', 'Informe de riesgos del trimestre', 'Guía de incorporación', 'Propuesta de precios',
                  'Bitácora de producto', 'Análisis de cohortes con un título largo para comprobar el recorte']
        docs = [f.a] + [f.owner.post('/api/artifacts', json={'title': t, 'html': test_app.HTML.replace('informe-prueba', f'lectura-{i}')}).json()
                        for i, t in enumerate(titles)]
        people = [f.store.user(f'persona{i}@example.com', n) for i, n in enumerate(
            ['Ana Restrepo', 'Bruno Díaz', 'Carla Mejía', 'Diego Ortiz', 'Elena Gómez', 'Felipe Rojas'])]
        now = int(time.time())
        with f.store.db() as db:
            for n, d in enumerate(docs):
                for k, u in enumerate(people[:len(people) - n % 4]):
                    for back in range(k % 3 + 1):
                        day = time.strftime('%Y-%m-%d', time.gmtime(now - back * 3 * 86400))
                        db.execute('INSERT INTO artifact_views VALUES(?,?,?,?,?,?)', (d['id'], u['id'], day, now - back * 3 * 86400 - 900, now - back * 3 * 86400 - n * 60, 1 + (n + k) % 4))
                for a in range(n % 3 + 1):
                    db.execute('INSERT INTO artifact_views VALUES(?,?,?,?,?,?)', (d['id'], 'v:' + f'anon{n}{a}'.ljust(24, 'x'), time.strftime('%Y-%m-%d', time.gmtime(now)), now - 300, now - 200, 2))
        return docs, people

    def shoot(self, page, name):
        if not SHOTS:
            return
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        for dark in (False, True):
            page.evaluate('(d) => document.documentElement.toggleAttribute("data-dark", d)', dark)
            for width in (1280, 390):
                page.set_viewport_size({'width': width, 'height': 1000})
                page.screenshot(path=f'{SHOTS}/{name}-{width}-{"oscuro" if dark else "claro"}.png')
        page.evaluate('() => document.documentElement.removeAttribute("data-dark")')
        page.set_viewport_size({'width': 1440, 'height': 1000})

    def test_admin_top_and_detail(self):
        docs, people = self.seed()
        with patch.dict('os.environ', ADMIN):
            page = self.page(self.fixture.owner)
            page.goto('https://portal.test/?view=admin&section=lectura')
            view = page.locator('#admin-view')
            view.locator('.adm-rk').first.wait_for()
            self.assertEqual(view.locator('.adm-rk').count(), len(docs))
            detail = view.locator('.detail-col')
            detail.locator('.ui-t').wait_for()
            self.assertIn('cuentan en los únicos', view.locator('.adm-kpi', has_text='Sin cuenta').inner_text())
            self.assertIn('Sin cuenta', detail.inner_text())
            self.assertNotIn('v:anon', view.inner_text())
            self.assert_layout(page)
            self.shoot(page, 'lectura-resumen')
            page.set_viewport_size({'width': 1440, 'height': 1000})
            page.get_by_role('button', name='7 d', exact=True).click()
            self.assertEqual(page.get_by_role('button', name='7 d', exact=True).get_attribute('aria-pressed'), 'true')
            view.get_by_role('button', name='Lectores', exact=True).click()
            page.wait_for_function('() => document.querySelectorAll("#admin-view .adm-rk").length === 6')
            view.locator('.adm-rk', has_text='Ana Restrepo').click()
            detail.locator('h2', has_text='Ana Restrepo').wait_for()
            self.assertIn('persona0@example.com', detail.inner_text())
            self.assertEqual(detail.locator('.ui-t tbody tr').count(), len(docs))
            self.assert_layout(page)
            self.shoot(page, 'lectura-lector')
            page.set_viewport_size({'width': 390, 'height': 900})
            self.assertTrue(detail.is_visible())
            view.locator('.adm-back').click()
            view.get_by_role('button', name='Documentos', exact=True).click()
            view.locator('.adm-rk', has_text='Plan comercial 2027').click()
            detail.locator('h2', has_text='Plan comercial 2027').wait_for()
            self.assertTrue(view.locator('.adm-back').evaluate('(e) => e === document.activeElement'))
            self.assertIn('Sin cuenta', detail.inner_text())
            self.assertIn('Ana Restrepo', detail.inner_text())
            self.shoot(page, 'lectura-documento')
            self.assertFalse(self.errors, self.errors)

    def test_owner_sees_readers_and_reader_can_hide(self):
        f = self.fixture
        f.owner.put('/api/creator/analytics', json={'enabled': True})
        f.owner.put(f.path + '/access', json={'visibility': 'public', 'comments': 'readers', 'grants': [], 'guests': False})
        reader = self.page(f.other)
        reader.goto('https://portal.test/a/' + f.a['id'])
        reader.wait_for_function('() => !!document.querySelector("#review-status").textContent')
        deadline = time.time() + 5
        while time.time() < deadline and not f.owner.get(f.path + '/activity').json().get('readers'):
            time.sleep(.1)
        self.assertEqual([r['email'] for r in f.owner.get(f.path + '/activity').json()['readers']], ['other@example.com'])
        owner = self.page(f.owner)
        owner.goto('https://portal.test/a/' + f.a['id'])
        owner.wait_for_function('() => !!document.querySelector("#review-status").textContent')
        # Compartir → Actividad: who read it, in the share dialog itself.
        owner.locator('#reader-strip').get_by_role('button', name='Compartir', exact=True).click()
        owner.locator('#share-dialog [data-tab=activity]').click()
        dialog = owner.locator('#share-dialog .share-activity')
        dialog.locator('.ui-t').wait_for()
        self.assertIn('other@example.com', dialog.inner_text())
        self.assert_layout(owner)
        if SHOTS:
            owner.set_viewport_size({'width': 1280, 'height': 1000})
            dialog.screenshot(path=f'{SHOTS}/actividad-creador-1280.png')
        home = self.page(f.other)
        home.goto('https://portal.test/')
        home.locator('#profile-name', has_text='Otra persona').wait_for(state='attached')
        home.locator('#profile-trigger').click()
        toggle = home.get_by_role('menuitemcheckbox', name='Ocultar mis lecturas')
        home.wait_for_function('() => !document.querySelector("#hide-reads").hidden')
        self.assertEqual(toggle.get_attribute('aria-checked'), 'false')
        toggle.click()
        home.wait_for_function('() => document.querySelector("#hide-reads").getAttribute("aria-checked") === "true"')
        if SHOTS:
            home.locator('#profile-trigger').click()
            home.locator('#profile-trigger').click()
            home.locator('#profile-menu').screenshot(path=f'{SHOTS}/menu-cuenta-ocultar.png')
        self.assertTrue(f.other.get('/api/me/privacy').json()['hide_reads'])
        self.assertEqual(f.owner.get(f.path + '/activity').json()['readers'], [])
        self.assertFalse(self.errors, self.errors)


if __name__ == '__main__':
    unittest.main()
