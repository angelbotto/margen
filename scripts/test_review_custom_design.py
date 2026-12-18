"""Tecla C, compositor en sitio y paleta propia de los controles, en Chromium real.

Un documento Margen y uno con diseño propio oscuro cuyas variables chocan con las del lector
(--tinta, --papel, --sans, --radio…). Playwright enruta https://portal.test al FastAPI real.
"""
import sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts')]
from fastapi.testclient import TestClient
from portal.app import create_app, COOKIE
from contract_artifact import build

ORIGIN = 'https://portal.test'
PAGES = [{'id': 'informe', 'titulo': 'Informe', 'html': '<section class="prosa" id="s1"><h2>Sección</h2><p id="p1">Texto con una cifra importante.</p><p id="p2">Otro párrafo.</p></section>'}]
DARK = '''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="nota-documento" content="colmena-oscuro"><title>Colmena</title><style>
:root{--papel:#17171a;--tinta:#f4f4f5;--linea:#f4f4f5;--panel:#17171a;--bg:#0e0e10;--text:#f4f4f5;--sans:"Comic Sans MS",cursive;--radio:9;--t-sm:22px}
body{margin:0;background:#0e0e10;color:#f4f4f5;font-family:Georgia,serif}button{background:#f4f4f5;color:#0e0e10;text-transform:uppercase}
main{max-width:720px;margin:40px auto}</style></head><body><main><h1>Colmena</h1><p id="p1">Conecta al menos una cuenta.</p><p id="p2">Política de modelos.</p></main></body></html>'''
CONTRAST = '''sel=>{const lin=v=>(v/=255)<=.04045?v/12.92:((v+.055)/1.055)**2.4,c=document.createElement('canvas').getContext('2d');
 const px=s=>{c.clearRect(0,0,1,1);c.fillStyle='transparent';c.fillStyle=s;c.fillRect(0,0,1,1);return c.getImageData(0,0,1,1).data;};
 const L=p=>.2126*lin(p[0])+.7152*lin(p[1])+.0722*lin(p[2]);
 const bg=e=>{for(;e;e=e.parentElement){const p=px(getComputedStyle(e).backgroundColor);if(p[3]>200)return p;}return [255,255,255,255];};
 return [...document.querySelectorAll(sel)].filter(e=>e.getClientRects().length).map(e=>{const a=L(px(getComputedStyle(e).color)),b=L(bg(e));return (Math.max(a,b)+.05)/(Math.min(a,b)+.05);});}'''


class ReviewCustomDesign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.tmp = tempfile.TemporaryDirectory()
        app = create_app(cls.tmp.name, origin=ORIGIN, issuer='https://identity.test', audience='our-app')
        cls.owner = TestClient(app, base_url=ORIGIN, headers={'Origin': ORIGIN})
        cls.owner.cookies.set(COOKIE, app.state.store.session(app.state.store.user('owner@example.com', 'Propietaria')['id']))
        publish = lambda title, html: cls.owner.post('/api/artifacts', json={'title': title, 'html': html}).json()['id']
        cls.margen = publish('Informe', build('Informe', PAGES, mode='light'))
        cls.dark = publish('Colmena', DARK)
        store = app.state.store
        cls.reader_cookie = store.session(store.user('lectora@example.com', 'Lectora')['id'])
        for aid in (cls.margen, cls.dark):
            cls.owner.put('/api/artifacts/' + aid + '/access', json={'visibility': 'invited', 'grants': [{'email': 'lectora@example.com', 'role': 'viewer'}]})
        def proxy(route, *_):
            req = route.request
            headers = {k: v for k, v in req.headers.items() if k not in {'host', 'cookie', 'accept-encoding'}}
            r = cls.owner.request(req.method, req.url, headers=headers, content=req.post_data_buffer, follow_redirects=False)
            route.fulfill(status=r.status_code, headers={k: v for k, v in r.headers.items() if k not in {'content-encoding', 'content-length'}}, body=r.content)
        cls.pw = sync_playwright().start(); cls.browser = cls.pw.chromium.launch()
        cls.context = cls.browser.new_context(viewport={'width': 1280, 'height': 860})
        cls.proxy = staticmethod(proxy)
        cls.context.route(ORIGIN + '/**', proxy)
        cls.context.route('https://fonts.googleapis.com/**', lambda r: r.abort())

    @classmethod
    def tearDownClass(cls):
        cls.browser.close(); cls.pw.stop(); cls.tmp.cleanup()

    def open(self, aid):
        page = self.context.new_page(); errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(ORIGIN + '/a/' + aid)
        frame = page.frame_locator('#artifact-frame'); frame.locator('#p1').wait_for()
        doc = page.locator('#artifact-frame').element_handle().content_frame()
        for _ in range(20):
            if doc.evaluate('document.documentElement.dataset.mgUi'): break
            page.wait_for_timeout(100)
        return page, frame, doc, errors

    def press_c_and_compose(self, page, frame, doc):
        frame.locator('#p1').click()
        page.keyboard.press('c')
        self.assertTrue(doc.evaluate('document.documentElement.hasAttribute("data-revisando")'), 'C no activó el modo comentar')
        frame.locator('#p2').click()
        frame.locator('dialog.rv-composer[open] textarea').wait_for()
        self.assertTrue(doc.evaluate('document.activeElement.matches("dialog.rv-composer textarea")'))
        page.keyboard.press('Escape')

    def test_c_opens_the_in_place_composer_in_a_margen_document(self):
        page, frame, doc, errors = self.open(self.margen)
        self.press_c_and_compose(page, frame, doc)
        self.assertEqual(errors, []); page.close()

    def test_custom_dark_design_gets_c_composer_and_a_legible_menu(self):
        page, frame, doc, errors = self.open(self.dark)
        self.assertEqual(doc.evaluate('document.documentElement.dataset.mgUi'), 'dark')
        self.press_c_and_compose(page, frame, doc)
        # Its tools live in the portal's strip above the frame, never over the document.
        page.locator('#reader-strip [data-strip-menu=more]').click()
        ratios = page.evaluate(CONTRAST, '.reader-strip-menu:not([hidden]) .reader-strip-item')
        self.assertTrue(ratios)
        self.assertGreaterEqual(min(ratios), 4.5, ratios)
        font = page.evaluate('getComputedStyle(document.querySelector(".reader-strip-item")).fontFamily')
        self.assertNotIn('Comic', font); self.assertNotIn('Georgia', font)
        self.assertEqual(page.evaluate('document.querySelector("#reader-strip").dataset.mgUi'), 'dark')
        self.assertEqual(errors, []); page.close()

    def test_custom_design_tools_live_above_the_frame_and_never_cover_it(self):
        for width in (1440, 1024, 390):
            context = self.browser.new_context(viewport={'width': width, 'height': 800}, has_touch=width < 500)
            context.route(ORIGIN + '/**', self.proxy)
            page = context.new_page(); page.goto(ORIGIN + '/a/' + self.dark)
            page.frame_locator('#artifact-frame').locator('#p1').wait_for()
            page.locator('#reader-strip:not([hidden])').wait_for()
            doc = page.locator('#artifact-frame').element_handle().content_frame()
            frame_box = page.locator('#artifact-frame').bounding_box()
            self.assertEqual(page.locator('#reader-strip').bounding_box()['height'], 44)
            self.assertEqual(frame_box['y'], 44, width)
            self.assertEqual(frame_box['height'], 800 - 44, width)
            self.assertFalse(doc.evaluate('!!document.querySelector(".bf-topbar-propia")?.getClientRects().length'), 'la barra flotante sigue dentro del documento')
            for name in ('more', 'share'):
                page.locator('#reader-strip [data-strip-menu=%s]' % name).click()
                box = page.locator('.reader-strip-menu').bounding_box()
                self.assertGreaterEqual(box['x'], 0); self.assertLessEqual(box['x'] + box['width'], width, (name, width, box))
                self.assertGreaterEqual(box['width'], min(240, width - 16), (name, width, box))
                page.keyboard.press('Escape')
                self.assertTrue(page.locator('.reader-strip-menu').is_hidden())
            context.close()

    def test_the_first_c_on_load_enters_comment_mode_once_the_identity_arrives(self):
        # The account's review answers late: the C pressed before it must still enter the mode, once.
        context = self.browser.new_context(viewport={'width': 1280, 'height': 860})
        held = []
        def slow(route):
            if route.request.url.endswith('/review') and route.request.method == 'GET' and not held: held.append(route)
            else: self.proxy(route)
        context.route(ORIGIN + '/**', slow)
        for aid in (self.margen, self.dark):
            page = context.new_page(); page.goto(ORIGIN + '/a/' + aid, wait_until='commit')
            frame = page.frame_locator('#artifact-frame'); frame.locator('#p1').wait_for()
            doc = page.locator('#artifact-frame').element_handle().content_frame()
            doc.wait_for_function('() => !!window.NotaRevision')
            frame.locator('#p2').focus()
            self.assertFalse(doc.evaluate('!!window.BottifactReaderControls.get?.().permissions'), 'la identidad ya había llegado: la prueba no cubre la carrera')
            page.keyboard.press('c')
            page.wait_for_timeout(200)
            self.assertFalse(doc.evaluate('document.documentElement.hasAttribute("data-revisando")'))
            self.proxy(held.pop())
            doc.wait_for_function('() => document.documentElement.hasAttribute("data-revisando")', timeout=5000)
            page.wait_for_timeout(300)
            self.assertTrue(doc.evaluate('document.documentElement.hasAttribute("data-revisando")'), 'una sola C no dejó el modo activo')
            page.close()
        context.close()

    def reader_context(self):
        context = self.browser.new_context(viewport={'width': 1280, 'height': 860})
        def as_reader(route, *_):
            req = route.request
            headers = {k: v for k, v in req.headers.items() if k not in {'host', 'cookie', 'accept-encoding'}}
            client = TestClient(self.owner.app, base_url=ORIGIN, headers={'Origin': ORIGIN})
            client.cookies.set(COOKIE, self.reader_cookie)
            r = client.request(req.method, req.url, headers=headers, content=req.post_data_buffer, follow_redirects=False)
            route.fulfill(status=r.status_code, headers={k: v for k, v in r.headers.items() if k not in {'content-encoding', 'content-length'}}, body=r.content)
        context.route(ORIGIN + '/**', as_reader)
        context.route('https://fonts.googleapis.com/**', lambda r: r.abort())
        return context

    def test_owner_pencil_sits_beside_share_in_the_margen_bar_and_opens_the_editor(self):
        page, frame, doc, errors = self.open(self.margen)
        pencil = frame.locator('header.bf-topbar .bottifact-toolbar>button.bf-edit')
        pencil.wait_for(state='visible', timeout=5000)
        self.assertEqual(pencil.get_attribute('aria-label'), 'Editar')
        self.assertEqual(pencil.get_attribute('data-tooltip'), 'Editar')
        share = frame.locator('header.bf-topbar details.bf-share>summary')
        p, s = pencil.bounding_box(), share.bounding_box()
        self.assertLess(p['x'], s['x']); self.assertLess(s['x'] - (p['x'] + p['width']), 16, (p, s))
        share.click()
        labels = frame.locator('details.bf-share .bf-menu button:visible').all_inner_texts()
        self.assertFalse([l for l in labels if 'Editar' in l or 'Historial' in l], labels)
        frame.locator('details.bf-more>summary').click()
        self.assertIn('Historial de cambios', ' '.join(frame.locator('details.bf-more .bf-menu button:visible').all_inner_texts()))
        page.keyboard.press('Escape')
        pencil.click()
        page.locator('dialog.block-editor[open]').wait_for(timeout=5000)
        self.assertEqual(errors, []); page.close()

    def test_owner_pencil_lives_in_the_portal_strip_for_custom_designs(self):
        page, frame, doc, errors = self.open(self.dark)
        pencil = page.locator('#reader-strip .reader-strip-edit')
        pencil.wait_for(state='visible', timeout=5000)
        self.assertEqual(pencil.get_attribute('aria-label'), 'Editar')
        share = page.locator('#reader-strip [data-strip-menu=share]')
        self.assertLess(pencil.bounding_box()['x'], share.bounding_box()['x'])
        share.click()
        labels = page.locator('.reader-strip-menu .reader-strip-item').all_inner_texts()
        self.assertFalse([l for l in labels if 'Editar' in l or 'Historial' in l], labels)
        page.keyboard.press('Escape')
        page.locator('#reader-strip [data-strip-menu=more]').click()
        self.assertIn('Historial de cambios', page.locator('.reader-strip-menu .reader-strip-item').all_inner_texts())
        page.keyboard.press('Escape')
        pencil.click()
        page.locator('dialog.block-editor[open]').wait_for(timeout=5000)
        self.assertEqual(errors, []); page.close()

    def test_pencil_fits_the_one_row_bars_at_390(self):
        context = self.browser.new_context(viewport={'width': 390, 'height': 800}, has_touch=True)
        context.route(ORIGIN + '/**', self.proxy)
        page = context.new_page(); page.goto(ORIGIN + '/a/' + self.margen)
        frame = page.frame_locator('#artifact-frame')
        bar = frame.locator('header.bf-topbar')
        pencil = frame.locator('header.bf-topbar button.bf-edit'); pencil.wait_for(state='visible', timeout=5000)
        share = frame.locator('header.bf-topbar details.bf-share>summary')
        bar_box, p, s = bar.bounding_box(), pencil.bounding_box(), share.bounding_box()
        self.assertEqual(round(p['y']), round(s['y'])); self.assertLessEqual(s['x'] + s['width'], 390)
        self.assertLessEqual(bar_box['height'], 52, bar_box)
        page.goto(ORIGIN + '/a/' + self.dark)
        pencil = page.locator('#reader-strip .reader-strip-edit'); pencil.wait_for(state='visible', timeout=5000)
        self.assertEqual(page.locator('#reader-strip').bounding_box()['height'], 44)
        share = page.locator('#reader-strip [data-strip-menu=share]')
        self.assertEqual(pencil.bounding_box()['y'], share.bounding_box()['y'])
        self.assertLessEqual(share.bounding_box()['x'] + share.bounding_box()['width'], 390)
        context.close()

    def test_a_reader_never_sees_the_pencil_or_the_history(self):
        context = self.reader_context()
        page = context.new_page(); page.goto(ORIGIN + '/a/' + self.margen)
        frame = page.frame_locator('#artifact-frame'); frame.locator('#p1').wait_for()
        frame.locator('header.bf-topbar details.bf-share>summary').wait_for()
        page.wait_for_timeout(800)
        self.assertEqual(frame.locator('button.bf-edit:visible').count(), 0)
        frame.locator('details.bf-more>summary').click()
        self.assertNotIn('Historial de cambios', ' '.join(frame.locator('details.bf-more .bf-menu button:visible').all_inner_texts()))
        page.goto(ORIGIN + '/a/' + self.dark)
        page.locator('#reader-strip:not([hidden])').wait_for()
        page.wait_for_timeout(800)
        self.assertTrue(page.locator('#reader-strip .reader-strip-edit').is_hidden())
        page.locator('#reader-strip [data-strip-menu=more]').click()
        self.assertNotIn('Historial de cambios', page.locator('.reader-strip-menu .reader-strip-item').all_inner_texts())
        context.close()

    def test_without_saved_preferences_documents_follow_the_dark_system(self):
        context = self.browser.new_context(viewport={'width': 1280, 'height': 860}, color_scheme='dark')
        context.route(ORIGIN + '/**', self.proxy)
        page = context.new_page(); page.goto(ORIGIN + '/a/' + self.margen)
        page.frame_locator('#artifact-frame').locator('#p1').wait_for()
        doc = page.locator('#artifact-frame').element_handle().content_frame()
        doc.wait_for_function('() => document.documentElement.dataset.colorMode === "dark"', timeout=5000)
        self.assertEqual(doc.evaluate('window.NotaTemas.get().mode'), 'system')
        self.assertTrue(doc.evaluate('document.querySelector("[data-elegir-modo][value=system]").checked'))
        context.close()


if __name__ == '__main__':
    unittest.main()
