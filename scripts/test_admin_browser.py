"""Administración en un navegador real: seis secciones, período único, maestro-detalle, aportes y actividad.

MARGEN_ADMIN_SHOTS=<carpeta> guarda una captura por sección a 1280 y 390, claro y oscuro.
"""
import json
import os
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import test_community_marketplace as harness
from portal import test_app

ADMIN = {'BOTTIFACT_ADMIN_EMAILS': 'owner@example.com'}
SHOTS = os.environ.get('MARGEN_ADMIN_SHOTS')
SECTIONS = ('resumen', 'lectura', 'documentos', 'personas', 'agentes', 'sistema')


class AdminBrowserTests(unittest.TestCase):
    setUp = harness.BrowserTests.setUp
    tearDown = harness.BrowserTests.tearDown
    page = harness.BrowserTests.page

    def seed(self):
        f = self.fixture
        titles = ['Plan comercial 2027', 'Informe de cierre de noviembre', 'Propuesta: nuevo onboarding', 'Guía de marca 2.0',
                  'Retro del lanzamiento de pagos', 'Análisis de abandono por cohorte con un título largo para comprobar el recorte']
        docs = [f.a] + [f.owner.post('/api/artifacts', json={'title': t, 'html': test_app.HTML.replace('informe-prueba', f'admin-{i}')}).json()
                        for i, t in enumerate(titles)]
        f.owner.put('/api/artifacts/' + docs[1]['id'] + '/access', json={'visibility': 'public', 'comments': 'readers', 'grants': [], 'guests': False})
        f.owner.put('/api/artifacts/' + docs[2]['id'] + '/access', json={'visibility': 'unlisted', 'comments': 'readers', 'grants': [], 'guests': False})
        people = [f.store.user(f'persona{i}@example.com', n) for i, n in enumerate(
            ['Ana Restrepo', 'Bruno Díaz', 'Carla Mejía', 'Diego Ortiz', 'Elena Gómez', 'Felipe Rojas'])]
        now = int(time.time())
        with f.store.db() as db:
            for n, d in enumerate(docs):
                for k, u in enumerate(people[:len(people) - n % 4]):
                    for back in range(k % 3 + 1):
                        at = now - (back * 4 + n) * 86400
                        day = time.strftime('%Y-%m-%d', time.gmtime(at))
                        db.execute('INSERT OR IGNORE INTO artifact_views VALUES(?,?,?,?,?,?)', (d['id'], u['id'], day, at - 900, at - n * 60, 1 + (n + k) % 4))
                        db.execute('INSERT INTO artifact_visits VALUES(?,?,?) ON CONFLICT(artifact,day) DO UPDATE SET views=views+excluded.views', (d['id'], day, 2))
                for a in range(n % 3 + 1):
                    db.execute('INSERT INTO artifact_views VALUES(?,?,?,?,?,?)', (d['id'], 'v:' + f'anon{n}{a}'.ljust(24, 'x'), time.strftime('%Y-%m-%d', time.gmtime(now)), now - 300, now - 200, 2))
            db.execute('INSERT INTO users VALUES(?,?,?,0)', (uuid.uuid4().hex, None, 'Camila Suárez'))
            db.execute('INSERT INTO reader_privacy VALUES(?,1)', (people[5]['id'],))
            for key, age in (('backup', 3600), ('restore', 86400), ('worker', 30), ('external', 4 * 86400)):
                db.execute('INSERT INTO operation_status VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',
                           (key, json.dumps({'ok': True, 'at': now - age, 'detail': 'Copia verificada.'})))
            for i in range(2):
                vid = uuid.uuid4().hex
                db.execute('INSERT INTO versions VALUES(?,?,?,?)', (vid, docs[3]['id'], 'sha-borrador', now - i))
                db.execute("INSERT INTO version_meta(version,state,title,space) VALUES(?,'draft',?,?)", (vid, 'Borrador', 'General'))
        for person, label in ((people[0], 'Portátil · Claude'), (people[0], 'Mac mini · Codex'), (people[2], 'Servidor · Hermes')):
            f.store.token(person['id'], label)
        for slug, title in (('tabla-semaforo', 'Tabla comparativa con semáforo'), ('linea-tiempo', 'Línea de tiempo vertical')):
            package = dict(f.package('component'), slug=slug, title=title)
            f.submit(package, 'review', client=f.other)
        return docs, people

    def open(self, section=''):
        page = self.page(self.fixture.owner)
        page.goto('https://portal.test/?view=admin' + ('&section=' + section if section else ''))
        page.locator('#admin-view[aria-busy=false] > :not(.adm-empty)').first.wait_for()
        return page

    def settle(self, page):
        page.wait_for_function('() => document.querySelector("#admin-view")?.getAttribute("aria-busy") === "false" && !document.querySelector(".ui-load.on")')

    def assert_fits(self, page):
        for width in (1280, 390, 320):
            page.set_viewport_size({'width': width, 'height': 900})
            overflow = page.evaluate('''() => {
              const boxes = [document.documentElement, document.querySelector(".ui-main"), document.querySelector(".ui-nav")];
              const right = document.querySelector(".ui-main").getBoundingClientRect().right;
              const culprits = [...document.querySelectorAll(".ui-main *")].filter((e) => e.getBoundingClientRect().right > right + 1 && !e.closest(".ui-tbx"));
              return boxes.filter((e) => e && e.scrollWidth > e.clientWidth + 1).map((e) => e.className || e.tagName)
                .concat(culprits.slice(0, 3).map((e) => "> " + (e.getAttribute("class") || e.tagName) + " " + (e.textContent || "").slice(0, 30)));
            }''')
            self.assertEqual(overflow, [], f'Desborde a {width}px')
        page.set_viewport_size({'width': 1280, 'height': 900})

    def shoot(self, page, name):
        if not SHOTS:
            return
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        size = page.viewport_size
        for dark in (False, True):
            page.evaluate('(d) => document.documentElement.toggleAttribute("data-dark", d)', dark)
            for width, height in ((1280, 800), (390, 780)):
                page.set_viewport_size({'width': width, 'height': height})
                page.wait_for_timeout(350)
                page.screenshot(path=f'{SHOTS}/{"d" if width > 400 else "m"}-{"dark" if dark else "light"}-{name}.png')
        page.evaluate('() => document.documentElement.removeAttribute("data-dark")')
        page.set_viewport_size(size)

    def test_sections_period_and_master_detail(self):
        docs, people = self.seed()
        with patch.dict('os.environ', ADMIN):
            page = self.open()
            self.assertFalse(page.locator('#portal-sidebar').is_visible())
            attention = page.locator('.adm-attn').inner_text()
            for text in ('La copia fuera del NAS no se comprueba hace 4 días', '2 aportes de la comunidad esperan tu revisión', '2 borradores sin publicar'):
                self.assertIn(text, attention)
            self.assertEqual(page.locator('[data-section=agentes] .ui-badge').inner_text(), '2')
            self.assertEqual(page.locator('[data-section=sistema] .ui-badge').inner_text(), '1')
            self.assertEqual(page.locator('.adm-spark').count(), 1)
            self.assertIn('Plan comercial 2027', page.locator('.adm-rank').inner_text())
            self.assert_fits(page)
            self.shoot(page, 'resumen')

            # El período no desmonta la pantalla: las tarjetas siguen ahí mientras llega el dato nuevo.
            page.evaluate('''() => { const v = document.querySelector("#admin-view"); window.__seen = [];
              new MutationObserver(() => window.__seen.push(!!v.querySelector(".adm-kpis") + ":" + v.className)).observe(v, {childList: true, attributes: true}); }''')
            page.get_by_role('button', name='7 d', exact=True).click()
            self.settle(page)
            self.assertIn('days=7', page.url)
            self.assertIn('últimos 7 días', page.locator('.adm-kpis').inner_text())
            seen = page.evaluate('window.__seen')
            self.assertIn('true:adm-view busy', seen)
            self.assertTrue(all(s.startswith('true') for s in seen), seen)

            page.locator('[data-section=lectura]').click()
            self.settle(page)
            self.assertIn('section=lectura', page.url)
            self.assertEqual(page.locator('.adm-rk[aria-current=true]').count(), 1)
            detail = page.locator('.detail-col')
            self.assertIn('Ana Restrepo', detail.inner_text())
            self.assertNotIn('v:anon', page.locator('#admin-view').inner_text())
            self.assertIn('1 cuenta lo tiene', page.locator('#admin-view').inner_text())
            self.assert_fits(page)
            self.shoot(page, 'lectura')
            page.get_by_role('button', name='Lectores', exact=True).click()
            self.settle(page)
            page.locator('.adm-rk', has_text='Bruno Díaz').click()
            page.locator('.detail-col h2', has_text='Bruno Díaz').wait_for()
            self.assertIn('persona1@example.com', detail.inner_text())
            page.set_viewport_size({'width': 390, 'height': 800})
            # En móvil el detalle abierto ocupa la pantalla; «regresar» vuelve a la lista.
            page.locator('.adm-back').click()
            page.get_by_role('button', name='Documentos', exact=True).click()
            self.settle(page)
            self.assertFalse(detail.is_visible())
            page.locator('.adm-rk', has_text='Guía de marca').click()
            page.locator('.detail-col h2', has_text='Guía de marca').wait_for()
            self.assertTrue(detail.is_visible())
            self.assertTrue(page.locator('.adm-back').evaluate('(e) => e === document.activeElement'))
            self.shoot(page, 'lectura-detalle')
            page.locator('.adm-back').click()
            self.assertTrue(page.locator('.list-col').is_visible())
            page.set_viewport_size({'width': 1280, 'height': 900})

            page.locator('[data-section=documentos]').click()
            self.settle(page)
            self.assertEqual(page.locator('.ui-t tbody tr').count(), len(docs))
            self.assertIn('Personas y dominios', page.locator('.adm-legend').inner_text())
            self.assert_fits(page)
            self.shoot(page, 'documentos')
            page.get_by_role('button', name='Filtrar y ordenar').click()
            page.get_by_role('button', name='Públicos', exact=True).click()
            page.wait_for_function('() => document.querySelectorAll(".ui-t tbody tr").length === 1')
            page.get_by_role('button', name='Todos los accesos', exact=True).click()
            page.get_by_label('Buscar entre 7 documentos').fill('marca')
            page.wait_for_function('() => document.querySelectorAll(".ui-t tbody tr").length === 1')

            page.locator('[data-section=personas]').click()
            self.settle(page)
            table = page.locator('.list-col .ui-t')
            self.assertIn('Camila Suárez', table.inner_text())
            self.assertIn('Oculto', table.locator('tr', has_text='Felipe Rojas').inner_text())
            table.get_by_role('button', name='Ana Restrepo').click()
            page.locator('.detail-col h2', has_text='Ana Restrepo').wait_for()
            self.assertIn('Portátil · Claude', page.locator('.detail-col').inner_text())
            self.assert_fits(page)
            self.shoot(page, 'personas')

            page.locator('[data-section=agentes]').click()
            self.settle(page)
            self.assertEqual(page.locator('.adm-sub-row').count(), 2)
            self.assertIn('Servidor · Hermes', page.locator('#admin-view').inner_text())
            self.assert_fits(page)
            self.shoot(page, 'agentes')
            row = page.locator('.adm-sub-row', has_text='Línea de tiempo')
            row.get_by_role('button', name='Pedir cambios').click()
            page.get_by_label('Qué debe cambiar en «Línea de tiempo vertical»').fill('Falta la versión en oscuro.')
            page.get_by_role('button', name='Enviar', exact=True).click()
            page.wait_for_function('() => document.querySelectorAll(".adm-sub-row").length === 1')
            page.locator('.adm-sub-row').get_by_role('button', name='Publicar').click()
            page.locator('.adm-empty', has_text='No hay aportes esperando revisión.').wait_for()
            page.wait_for_function('() => document.querySelector("[data-section=agentes] .ui-badge").hidden')

            page.locator('[data-section=sistema]').click()
            self.settle(page)
            self.assertEqual(page.locator('.adm-op').count(), 4)
            self.assertIn('Requiere atención', page.locator('.adm-op', has_text='Copia fuera del NAS').inner_text())
            page.locator('.adm-route').first.wait_for()
            self.assert_fits(page)
            self.shoot(page, 'sistema')

            page.get_by_role('button', name='Actividad reciente').click()
            panel = page.locator('#admin-activity')
            panel.locator('.adm-fe').first.wait_for()
            self.assertIn('cambió el acceso de', panel.inner_text())
            panel.get_by_role('button', name='Nombres', exact=True).click()
            panel.locator('.adm-empty', has_text='Sin cambios de este tipo.').wait_for()
            panel.get_by_role('button', name='Accesos', exact=True).click()
            panel.locator('.adm-fe', has_text='cambió el acceso de').first.wait_for()
            page.locator('[data-section=lectura]').click()
            self.settle(page)
            self.assert_fits(page)
            self.shoot(page, 'actividad')
            page.keyboard.press('Escape')
            self.assertFalse(panel.is_visible())

            page.keyboard.press('Meta+k')
            page.get_by_label('Buscar documento o persona').fill('Elena')
            page.locator('.adm-results button', has_text='Elena Gómez').click()
            page.locator('.detail-col h2', has_text='Elena Gómez').wait_for()
            self.assertIn('section=personas', page.url)
            self.assertFalse(self.errors, self.errors)

    def test_only_admins_see_it(self):
        page = self.page(self.fixture.other)
        page.goto('https://portal.test/?view=admin')
        page.locator('#profile-name', has_text='Otra persona').wait_for(state='attached')
        self.assertTrue(page.locator('#admin-tab').is_hidden())
        self.assertEqual(page.locator('#admin-app').count(), 0)
        self.assertEqual(self.fixture.other.get('/api/admin/summary').status_code, 403)
        self.assertFalse(self.errors, self.errors)


if __name__ == '__main__':
    unittest.main()
