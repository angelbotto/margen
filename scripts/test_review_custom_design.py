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
        cls.margen = publish('Informe', build('Informe', PAGES))
        cls.dark = publish('Colmena', DARK)
        def proxy(route):
            req = route.request
            headers = {k: v for k, v in req.headers.items() if k not in {'host', 'cookie', 'accept-encoding'}}
            r = cls.owner.request(req.method, req.url, headers=headers, content=req.post_data_buffer, follow_redirects=False)
            route.fulfill(status=r.status_code, headers={k: v for k, v in r.headers.items() if k not in {'content-encoding', 'content-length'}}, body=r.content)
        cls.pw = sync_playwright().start(); cls.browser = cls.pw.chromium.launch()
        cls.context = cls.browser.new_context(viewport={'width': 1280, 'height': 860})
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
        frame.locator('.bf-more > summary').click()
        ratios = doc.evaluate(CONTRAST, '.bf-more[open] .bf-menu button')
        self.assertTrue(ratios)
        self.assertGreaterEqual(min(ratios), 4.5, ratios)
        font = doc.evaluate('getComputedStyle(document.querySelector(".bf-more[open] .bf-menu button")).fontFamily')
        self.assertNotIn('Comic', font); self.assertNotIn('Georgia', font)
        self.assertEqual(errors, []); page.close()


if __name__ == '__main__':
    unittest.main()
