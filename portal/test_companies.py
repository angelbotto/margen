"""Varias empresas de Colmena: primera cuenta, de quién es cada artefacto, qué se ve desde cada una y cómo se sale."""
import base64
import json
import os
import re
import sqlite3
import tempfile
import time
import unittest
import uuid
from html import unescape
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from portal import colmena, companies
from portal.app import COOKIE, create_app
from portal.core import Store, digest
from portal.preview import Still, standalone
from portal.test_app import HTML, ORIGIN
from portal.test_colmena import CLIENT, LINK, ColmenaCase

DOWN = Path(__file__).parent / 'migraciones/1306_vuelta.sql'
NEW = {'identity_spaces', 'artifact_spaces', 'colmena_sessions', 'colmena_logouts', 'access_requests', 'identity_checks', 'identity_exits'}
NOWHERE = ORIGIN + '/a/' + 'f' * 32


class CompanyCase(ColmenaCase):
    def fresh(self): return TestClient(self.app, base_url=ORIGIN, headers={'Origin': ORIGIN})

    def born(self, sub='persona:7', ws='taller', **changes):
        """Alguien sin cuenta llega de Colmena y crea la suya."""
        client = self.fresh()
        self.assertEqual(self.arrive(client, self.begin(client, space=ws), sub=sub, ws=ws, **changes).headers['location'], LINK)
        done = client.post('/api/auth/colmena/create', json={'id': client.get('/api/auth/colmena/pending').json()['id']})
        self.assertEqual(done.status_code, 200, done.text)
        return client

    def come(self, client, sub='persona:7', ws='taller'):
        response = self.arrive(client, self.begin(client, space=ws), sub=sub, ws=ws)
        self.assertEqual(response.headers['location'], '/')
        return client

    def publish(self, client, title='Plan de la empresa', space='Informes', **more):
        response = client.post('/api/artifacts', json={'title': title, 'space': space, 'html': HTML.replace('informe-prueba', 'doc-' + uuid.uuid4().hex[:8]), **more})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()['id']

    def share(self, client, aid, *who, visibility='invited', **more):
        response = client.put(f'/api/artifacts/{aid}/access', json={'visibility': visibility, 'grants': [{'email': w, 'role': 'viewer'} for w in who], **more})
        self.assertEqual(response.status_code, 200, response.text)

    def token(self, **changes): return self.issuer.sign(self.issuer.claims(**{'uso': 'vista', 'name': None, 'email': None, **changes}))

    def call(self, path, url, headers=None, **changes):
        headers = {'Authorization': 'Bearer ' + self.token(**changes), **(headers or {})}
        client = TestClient(self.app, base_url=ORIGIN)
        if path == 'access-request': return client.post('/api/colmena/access-request', json={'url': url}, headers=headers)
        return client.get('/api/colmena/' + path, params={'url': url}, headers=headers)

    def everywhere(self, aid, **changes): return [self.call(p, ORIGIN + '/a/' + aid, **changes) for p in ('preview', 'preview/page', 'access-request')]

    def assertUnknown(self, aid, **changes):
        """Responde igual que si no existiera: mismo código, mismo cuerpo y mismas cabeceras."""
        for path in ('preview', 'preview/page', 'access-request'):
            real, none = self.call(path, ORIGIN + '/a/' + aid, **changes), self.call(path, NOWHERE, **changes)
            self.assertEqual((real.status_code, real.content, dict(real.headers)), (404, none.content, dict(none.headers)), path)
            self.assertEqual(real.json(), {'detail': 'Artefacto no disponible.'}); self.assertEqual(real.headers['cache-control'], 'no-store')

    def uid(self, client): return self.who(client)['id']

    def rows(self, table):
        with self.store.db(read=True) as db: return [dict(r) for r in db.execute('SELECT * FROM ' + table)]

    def logout(self, token=None, client=None, **changes):
        token = token or self.issuer.sign(self.issuer.claims(**{'ws': None, 'name': None, 'email': None, 'jti': uuid.uuid4().hex, 'events': {colmena.LOGOUT_EVENT: {}}, **changes}))
        return (client or TestClient(self.app, base_url=ORIGIN)).post(colmena.LOGOUT, content='logout_token=' + token, headers={'Content-Type': 'application/x-www-form-urlencoded'})

    def age(self, seconds):
        """Como si la última comprobación con Colmena hubiera sido hace tanto."""
        colmena._tried.clear()
        with self.store.db() as db:
            for table in ('colmena_sessions', 'identity_checks'): db.execute(f'UPDATE {table} SET checked=?', (int(time.time()) - seconds,))


class FirstEntryTests(CompanyCase):
    def test_a_new_person_gets_an_account_bound_to_the_identity_only(self):
        client = self.born(email='owner@example.com', name='Ana Ruiz')
        me = self.who(client)
        self.assertEqual((me['name'], me['email'], me['verified'], me['emails'], me['admin']), ('Ana Ruiz', None, 1, [], False))
        self.assertNotEqual(me['id'], self.uid(self.owner))
        self.assertEqual([(r['subject'], r['user_id']) for r in self.identities()], [('persona:7', me['id'])])
        self.assertEqual(self.uid(self.come(self.fresh())), me['id'])
        # Otra persona de la misma empresa es otra cuenta.
        self.assertNotEqual(self.uid(self.born('persona:8')), me['id'])

    def test_the_list_of_companies_is_closed(self):
        for listed in ('', 'otra', 'taller-dos', None):
            with self.subTest(listed), patch.dict(os.environ):
                os.environ.pop('BOTTIFACT_COLMENA_SPACES')
                if listed is not None: os.environ['BOTTIFACT_COLMENA_SPACES'] = listed
                client = self.fresh()
                self.assertEqual(self.enter(client).headers['location'], LINK)
                waiting = client.get('/api/auth/colmena/pending').json()
                self.assertFalse(waiting['create'])
                self.assertEqual(client.post('/api/auth/colmena/create', json={'id': waiting['id']}).status_code, 403)
                self.assertIsNone(self.who(client)); self.assertEqual(self.identities(), [])
        # Lo de siempre sigue: quien ya tiene cuenta la conecta con su clic, aunque su empresa no esté en la lista.
        with patch.dict(os.environ, {'BOTTIFACT_COLMENA_SPACES': ''}):
            self.connect(self.other); self.assertEqual(self.uid(self.come(self.fresh())), self.uid(self.other))
            self.assertUnknown(self.a['id'])

    def test_creating_needs_its_own_pending_entry_and_works_once(self):
        client = self.fresh(); self.enter(client)
        waiting = client.get('/api/auth/colmena/pending').json(); cookie = client.cookies.get(colmena.LINK_COOKIE)
        self.assertEqual(self.fresh().post('/api/auth/colmena/create', json={'id': waiting['id']}).status_code, 410)
        self.assertEqual(client.post('/api/auth/colmena/create', json={'id': 'x'}).status_code, 410)
        self.assertEqual(client.post('/api/auth/colmena/create', json={'id': waiting['id']}, headers={'Origin': 'https://evil.test'}).status_code, 403)
        second = self.fresh(); self.enter(second); other = second.get('/api/auth/colmena/pending').json()
        self.assertEqual(client.post('/api/auth/colmena/create', json={'id': waiting['id']}).status_code, 200)
        client.cookies.set(colmena.LINK_COOKIE, cookie)
        self.assertEqual(client.post('/api/auth/colmena/create', json={'id': waiting['id']}).status_code, 410)
        self.assertEqual(second.post('/api/auth/colmena/create', json={'id': other['id']}).status_code, 409)
        self.assertEqual(len(self.identities()), 1)

    def test_a_grant_by_email_never_reaches_it_but_one_by_person_does(self):
        aid = self.a['id']; path = '/api/artifacts/' + aid
        client = self.born(email='ana@example.com')
        self.share(self.owner, aid, 'ana@example.com', domain_grants=[{'domain': 'example.com', 'role': 'viewer'}])
        self.assertEqual(client.get(path).status_code, 404)
        self.assertEqual(client.get('/api/artifacts?view=shared').json()['total'], 0)
        self.assertEqual(self.client('ana@example.com', 'Ana').get(path).status_code, 200)  # quien sí probó el correo
        self.share(self.owner, aid, 'persona:7', domain_grants=[])
        self.assertEqual(client.get(path).status_code, 200)
        self.assertEqual(client.get('/api/artifacts?view=shared').json()['total'], 1)
        self.assertEqual(self.born('persona:77').get(path).status_code, 404)
        self.assertEqual(self.other.get(path).status_code, 404)
        self.assertEqual(self.owner.put(path + '/access', json={'visibility': 'invited', 'grants': [{'email': 'persona:', 'role': 'viewer'}]}).status_code, 422)

    def test_an_account_without_email_does_not_break_the_rest(self):
        client = self.born(); aid = self.publish(client)
        self.share(client, aid, 'owner@example.com', comments='readers')
        version = client.get('/api/artifacts/' + aid).json()['current_version']
        self.assertEqual(client.post(f'/api/artifacts/{aid}/review', json=self.event(version=version)).status_code, 200)
        self.share(self.owner, self.a['id'], 'persona:7')
        self.assertEqual(self.owner.post(self.path + '/review', json=self.event(id='otro-1')).status_code, 200)
        self.assertEqual(client.get(f'/api/artifacts/{aid}/review').status_code, 200)
        only = client.get('/api/me/identities').json()['identities'][0]['id']
        self.assertEqual(client.delete('/api/me/identities/' + only).status_code, 409)


class DoneTests(CompanyCase):
    DONE = '/auth/colmena/done'

    def test_the_window_opened_by_colmena_ends_there_whoever_enters(self):
        client = self.fresh()
        self.assertEqual(self.enter(client, self.DONE).headers['location'], LINK)
        made = client.post('/api/auth/colmena/create', json={'id': client.get('/api/auth/colmena/pending').json()['id']})
        self.assertEqual(made.json()['next'], self.DONE)
        self.assertEqual(self.connect(self.other, next=self.DONE, sub='persona:8').json()['next'], self.DONE)
        self.assertEqual(self.enter(self.fresh(), self.DONE).headers['location'], self.DONE)
        self.assertEqual(self.enter(self.fresh(), self.DONE + '/otra', sub='persona:8').headers['location'], '/')

    def test_the_page_says_the_same_to_everyone_and_runs_only_our_script(self):
        page = self.fresh().get(self.DONE)
        self.assertEqual((page.status_code, page.text), (200, self.born().get(self.DONE).text))
        self.assertIn('Listo. Ya puedes volver a Colmena.', page.text); self.assertIn('/static/colmena-done.js?v=', page.text)
        self.assertIn("script-src 'self';", page.headers['content-security-policy']); self.assertNotIn('<script>', page.text)
        self.assertIn('window.close()', self.fresh().get('/static/colmena-done.js').text)


class CompanyWallTests(CompanyCase):
    def setUp(self):
        super().setUp()
        self.ana = self.born('persona:7'); self.beto = self.born('persona:8', name='Beto Gil')
        self.vera = self.born('persona:9', 'vecino', name='Vera Sol')
        self.doc = self.publish(self.ana)

    def test_what_is_published_from_a_company_belongs_to_it(self):
        self.assertEqual([(r['artifact'], r['space']) for r in self.rows('artifact_spaces')], [(self.doc, 'taller')])
        # Una llave creada en esa sesión publica para la misma empresa; una sesión directa, para nadie.
        key = self.ana.post('/api/tokens', json={}).json()['token']
        made = TestClient(self.app, base_url=ORIGIN).post('/api/artifacts', json={'title': 'X', 'space': 'Informes', 'html': HTML.replace('informe-prueba', 'llave')}, headers={'Authorization': 'Bearer ' + key}).json()['id']
        direct = self.publish(self.owner)
        self.assertEqual({r['artifact'] for r in self.rows('artifact_spaces')}, {self.doc, made})
        # Una versión nueva no lo cambia de empresa.
        with self.store.db(read=True) as db: docid = db.execute('SELECT document_id FROM artifacts WHERE id=?', (direct,)).fetchone()[0]
        self.connect(self.owner, sub='persona:20'); entered = self.come(self.fresh(), 'persona:20')
        self.assertEqual(entered.post(f'/api/artifacts/{direct}/versions', json={'title': 'X', 'space': 'Informes', 'html': HTML.replace('informe-prueba', docid) + 'dos'}).status_code, 200)
        self.assertNotIn(direct, {r['artifact'] for r in self.rows('artifact_spaces')})

    def test_a_company_outside_the_list_owns_nothing(self):
        with patch.dict(os.environ, {'BOTTIFACT_COLMENA_SPACES': 'vecino'}):
            aid = self.publish(self.ana)
            self.assertUnknown(self.doc)
        self.assertNotIn(aid, {r['artifact'] for r in self.rows('artifact_spaces')})

    def test_the_owner_sees_the_card_and_a_colleague_only_whom_to_ask(self):
        card = self.call('preview', ORIGIN + '/a/' + self.doc)
        self.assertEqual((card.status_code, card.json()['title'], card.json()['page']), (200, 'Plan de la empresa', True))
        for response in self.everywhere(self.doc, sub='persona:8'):
            self.assertIn(response.status_code, (403, 200))
            self.assertEqual(response.json(), {'owner': {'name': 'Ana Ruiz', 'subject': 'persona:7'}})
            self.assertNotIn('Plan', response.text); self.assertEqual(response.headers['cache-control'], 'no-store')
        self.share(self.ana, self.doc, 'persona:8')
        self.assertEqual([r.status_code for r in self.everywhere(self.doc, sub='persona:8')], [200, 200, 404])

    def test_nothing_crosses_to_another_company(self):
        self.assertUnknown(self.doc, sub='persona:9', ws='vecino')
        # Ni con permiso, ni público, ni para su propia dueña mirando desde la otra empresa.
        self.share(self.ana, self.doc, 'persona:9'); self.assertUnknown(self.doc, sub='persona:9', ws='vecino')
        self.share(self.ana, self.doc, visibility='public'); self.assertUnknown(self.doc, sub='persona:9', ws='vecino')
        self.come(self.fresh(), 'persona:7', 'vecino'); self.assertUnknown(self.doc, ws='vecino')
        self.assertEqual(self.call('preview', ORIGIN + '/a/' + self.doc).status_code, 200)

    def test_personal_is_only_for_its_owner_from_any_company(self):
        self.come(self.fresh(), 'persona:7', 'vecino')
        with self.store.db() as db: db.execute('DELETE FROM artifact_spaces WHERE artifact=?', (self.doc,))
        for name, aid in {'en Personal': self.publish(self.ana, 'Diario', 'Personal'), 'sin empresa': self.doc}.items():
            with self.subTest(name):
                self.share(self.ana, aid, 'persona:8', visibility='public')
                self.assertUnknown(aid, sub='persona:8')
                self.assertEqual([self.call('preview', ORIGIN + '/a/' + aid, ws=ws).status_code for ws in ('taller', 'vecino')], [200, 200])

    def test_the_company_comes_only_from_the_signed_token(self):
        self.share(self.ana, self.doc, 'persona:9')
        for extra in ('?espacio=taller', '?ws=taller', '?space=taller'):
            url = '/api/colmena/preview' + extra + '&url=' + ORIGIN + '/a/' + self.doc
            seen = TestClient(self.app, base_url=ORIGIN, cookies={colmena.SPACE_COOKIE: 'taller'}).get(url, headers={'Authorization': 'Bearer ' + self.token(sub='persona:9', ws='vecino')})
            self.assertEqual(seen.status_code, 404)
        for changes in ({'aud': 'otra-app'}, {'aud': ['margen-prueba', 'otra-app']}, {'iss': 'https://otro.test/oidc'}, {'iss': self.issuer.url + '/'}, {'uso': None, 'nonce': 'n'}, {'ws': None}):
            with self.subTest(changes): self.assertEqual([(r.status_code, r.text[:40]) for r in self.everywhere(self.doc, **changes)], [(401, '{"detail":"Token inválido."}')] * 3)
        # Entrar pidiendo una empresa con un token de otra no abre nada.
        client = self.fresh(); params = self.begin(client, space='vecino')
        self.assertIn('error=', self.arrive(client, params, ws='taller').headers['location']); self.assertIsNone(self.who(client))

    def test_someone_unlinked_is_told_to_connect(self):
        for response in self.everywhere(self.doc, sub='persona:99') + [self.call('preview', NOWHERE, sub='persona:99')]:
            self.assertEqual((response.status_code, response.json(), response.headers['cache-control']), (401, {'reconnect': True}, 'no-store'))


class PageTests(CompanyCase):
    def setUp(self):
        super().setUp(); self.ana = self.born()

    def page(self, aid, **changes): return self.call('preview/page', ORIGIN + '/a/' + aid, **changes)

    def test_it_is_self_contained_and_still(self):
        core = '<style data-nota-fuente="packages/core/styles/artifact.css">' + '.prosa{color:#123456}\n' * 400 + '</style>'
        body = core + HTML.replace('informe-prueba', 'pagina') + '<p>Un párrafo suficientemente largo para que se muestre el documento.</p><img src="https://red.test/x.png"><a href="https://red.test">Ir</a><script>alert(1)</script>'
        aid = self.ana.post('/api/artifacts', json={'title': 'Página', 'space': 'Informes', 'html': body}).json()['id']
        shown = self.page(aid)
        self.assertEqual((shown.status_code, shown.headers['content-type']), (200, 'text/html; charset=utf-8'))
        self.assertIn('#123456', shown.text); self.assertIn('Un párrafo', shown.text)
        for banned in ('<link', '<script', 'preview-styles', 'red.test'): self.assertNotIn(banned, shown.text)
        policy = shown.headers['content-security-policy']
        for part in ('sandbox;', "default-src 'none'", "style-src 'unsafe-inline'", 'img-src data:'): self.assertIn(part, policy)
        self.assertNotIn('allow-', policy); self.assertNotIn("'self'", policy)
        # La miniatura del portal sigue enlazando la hoja compartida.
        self.assertIn('/api/preview-styles/', self.ana.get(f'/api/artifacts/{aid}/preview').text)

    # Lo que Colmena rechaza al recibir una página. Se busca sobre el texto crudo, también dentro de comentarios o estilos.
    BANNED = [r'<\s*/?\s*(script|iframe|object|embed|frame|frameset|base|meta|link|form|input|animate|set|use|image|template|noscript|video|audio|math)\b', r'\son\w+\s*=', r'javascript\s*:', r'@import',
              r'(href|srcset|poster|action|formaction|background|ping|srcdoc)\s*=', r'\ssrc\s*=\s*"(?!data:image/)', r'url\(\s*["\']?(?!data:image/|#)', r'image-set\(', r'http-equiv', r'evil\.test', r'expression\(', r'<!']

    def assertStill(self, page):
        for banned in self.BANNED: self.assertIsNone(re.search(banned, page, re.I), banned)

    def test_nothing_in_the_page_can_run_or_reach_the_network(self):
        rows = {
            'script': '<script>x()</script><SCRIPT src=//evil.test/a.js></SCRIPT ><scr<script></script>ipt>x()</script>', 'svg con script': '<svg><script>x()</script><style><img src=x onerror=x()></style><a xlink:href="javascript:x()"><text>t</text></a></svg>',
            'manejadores': '<p onclick=x() ONMOUSEOVER="x()" on\nload=x()>p</p><img src="data:image/png;base64,AA==" onerror=x()><svg/onload=x()><details ontoggle=x() open>d</details><p x="1"onfocus=x()>q</p>',
            'enlaces': '<a href="javascript:x()">a</a><a href="jav&#x09;ascript:x()">b</a><form action="javascript:x()"><button formaction="javascript:x()">c</button><input autofocus onfocus=x()></form>',
            'marcos': '<iframe src="//evil.test"></iframe><iframe srcdoc="<script>x()</script>"></iframe><object data="//evil.test"></object><embed src="//evil.test"><frameset><frame src="//evil.test"></frameset>',
            'cabecera': '<base href="//evil.test/"><meta http-equiv="refresh" content="0;url=//evil.test"><link rel=stylesheet href="//evil.test/a.css"><link rel=prefetch href="//evil.test">',
            'imágenes': '<img src="https://evil.test/a.png"><img srcset="//evil.test/a 2x" src="//evil.test/a"><img src="data:text/html,<script>x()</script>"><picture><source srcset="//evil.test/a"></picture><table background="//evil.test/a"><tr><td>t</td></tr></table><svg><image href="//evil.test/a"/><use href="//evil.test/a#b"/></svg><video poster="//evil.test/a"></video>',
            'animación svg': '<svg><a><animate attributeName="href" values="javascript:x()"/><set attributeName="onclick" to="x()"/><text>t</text></a></svg><math><maction actiontype="statusline" xlink:href="javascript:x()">m</maction></math>',
            'css': '<style>@import "//evil.test/a.css";@im/**/port url(//evil.test/b.css);@\\69mport "//evil.test/c";p{background:url(//evil.test/a)}b{background:u\\72l("//evil.test/b")}i{background:\\75\\72\\6c(//evil.test/c)}u{background:image-set("//evil.test/d" 1x)}s{background:-webkit-image-set(url(//evil.test/e) 1x)}@font-face{font-family:x;src:url(//evil.test/f)}q{width:expression(x())}</style>',
            'css en atributos': '<p style="background:url(//evil.test/a)">p</p><p style="background:u\\72l(//evil.test/a)">q</p><svg><rect fill="url(//evil.test/a#b)" mask="u\\72l(//evil.test/a)" /></svg>',
            'analizador confundido': '<!--><img src=x onerror=x()>--><noscript><p title="</noscript><img src=x onerror=x()>"></noscript><textarea><img title="</textarea><img src=x onerror=x()>"></textarea><title><img src=x onerror=x()></title><xmp><img src=x onerror=x()></xmp><![CDATA[<img src=x onerror=x()>]]><style><!--</style><img src=x onerror=x()>--></style>',
        }
        long = '<p>Un párrafo suficientemente largo para que se muestre el documento.</p>'
        for name, attack in rows.items():
            with self.subTest(name):
                page = standalone('<html><body>' + attack + long + '</body></html>', 'T')
                self.assertStill(page); self.assertIn('Un párrafo suficientemente', page)
                # La última limpieza se sostiene sola, sin contar con la que ya hace la miniatura.
                alone = Still(); alone.feed(attack); alone.close(); self.assertStill(''.join(alone.parts))
        # Y por la ruta de verdad, con todo junto.
        body = HTML.replace('informe-prueba', 'ataque') + long + ''.join(rows.values())
        aid = self.ana.post('/api/artifacts', json={'title': 'Ataque <script>x()</script>', 'space': 'Informes', 'html': body}).json()['id']
        shown = self.page(aid); self.assertEqual(shown.status_code, 200); self.assertStill(shown.text)
        self.assertStill(standalone('<p>corto</p>', '<img src=x onerror=x()>'))

    def test_it_keeps_what_a_document_shows(self):
        source = '<html><body><style>html{scroll-behavior:smooth}.a::before{content:"\\201C"}.a{background:url(data:image/png;base64,AA==)}.md\\:b{color:red}</style><main class="a" style="color:red">Habla de javascript: y de onclick=x() con <b>5 &lt; 6</b> y un texto largo</main><img alt="Foto" src="data:image/png;base64,AA=="><svg viewBox="0 0 9 9"><defs><linearGradient id="g"><stop offset="0"/></linearGradient></defs><rect fill="url(#g)" width="9"/></svg></body></html>'
        page = standalone(source, 'T'); self.assertStill(page)
        for kept in ('{scroll-behavior:smooth}', 'content:"\\201C"', 'url(data:image/png;base64,AA==)', '.md\\:b{color:red}', '<main class="a" style="color:red">', '<b>5 &lt; 6</b>', '<img alt="Foto" src="data:image/png;base64,AA==">', 'viewbox="0 0 9 9"', 'fill="url(#g)"'): self.assertIn(kept, page)
        self.assertIn('Habla de javascript: y de onclick=x()', unescape(page))

    def test_nothing_is_kept_and_the_permission_is_checked_every_time(self):
        self.born('persona:8'); aid = self.publish(self.ana); self.share(self.ana, aid, 'persona:8')
        for path in ('preview', 'preview/page'):
            self.share(self.ana, aid, 'persona:8')
            first = self.call(path, ORIGIN + '/a/' + aid, sub='persona:8')
            self.assertEqual(first.status_code, 200)
            self.assertIn('no-store', first.headers['cache-control']); self.assertNotIn('etag', first.headers); self.assertNotIn('last-modified', first.headers)
            self.assertEqual(self.call(path, ORIGIN + '/a/' + aid, headers={'If-None-Match': '*'}, sub='persona:8').status_code, 200)
            self.share(self.ana, aid, visibility='private')
            after = self.call(path, ORIGIN + '/a/' + aid, sub='persona:8')
            self.assertEqual((after.status_code, after.text[:9]), (403, '{"owner":'))
        self.assertEqual([self.rows(t) for t in ('artifact_views', 'artifact_visits')], [[], []])

    def test_a_file_that_cannot_be_read_leaves_the_card_without_page(self):
        aid = self.publish(self.ana); file = self.store.files / (self.rows('versions')[-1]['sha'] + '.html'); good = file.read_bytes()
        for name, spoil in {'falta': file.unlink, 'bytes raros': lambda: file.write_bytes(b'\xff\xfe\xff')}.items():
            with self.subTest(name):
                spoil()
                with self.assertLogs('margen.colmena', 'ERROR') as seen, patch('portal.colmena.report') as reported:
                    card, page = self.call('preview', ORIGIN + '/a/' + aid), self.page(aid)
                self.assertEqual((card.status_code, card.json()['title'], 'page' in card.json()), (200, 'Plan de la empresa', False))
                self.assertEqual((page.status_code, page.json()), (404, {'detail': 'Artefacto no disponible.'}))
                self.assertEqual((len(seen.output), reported.call_count), (2, 2)); self.assertNotIn('Plan', ''.join(seen.output))
        file.write_bytes(good); self.assertEqual(self.page(aid).status_code, 200)  # el fallo no queda guardado

    def test_more_than_eight_documents_stay_in_memory(self):
        docs = [self.publish(self.ana, f'Plan {n}') for n in range(12)]
        with patch('portal.colmena.standalone', wraps=standalone) as made:
            for _ in range(2):
                for aid in docs: self.assertEqual(self.page(aid).status_code, 200)
        self.assertEqual(made.call_count, 12)

    def test_a_page_too_big_is_no_page(self):
        text = '🙂' * (colmena.PAGE_LIMIT // 4 + 1)
        aid = self.ana.post('/api/artifacts', json={'title': 'Grande', 'space': 'Informes', 'html': HTML.replace('informe-prueba', 'grande') + '<p>' + text + '</p>'}).json()['id']
        shown = self.page(aid)
        self.assertEqual((shown.status_code, shown.text[:60]), (404, '{"detail":"Artefacto no disponible."}'))
        card = self.call('preview', ORIGIN + '/a/' + aid)
        self.assertEqual(card.status_code, 200); self.assertNotIn('page', card.json())


class AccessRequestTests(CompanyCase):
    def setUp(self):
        super().setUp()
        self.ana = self.born(); self.beto = self.born('persona:8', name='Beto Gil'); self.doc = self.publish(self.ana)

    def ask(self, aid, **changes): return self.call('access-request', ORIGIN + '/a/' + aid, **{'sub': 'persona:8', **changes})

    def waiting(self, client=None): return (client or self.ana).get('/api/notifications').json()['requests']

    def test_the_owner_sees_it_until_giving_access(self):
        self.assertEqual((self.ask(self.doc).status_code, self.ask(self.doc).json()), (200, {'owner': {'name': 'Ana Ruiz', 'subject': 'persona:7'}}))
        (seen,) = self.waiting()
        self.assertEqual((seen['artifact'], seen['title'], seen['name'], seen['person'], seen['seen']), (self.doc, 'Plan de la empresa', 'Beto Gil', 'persona:8', 0))
        self.assertEqual(self.waiting(self.beto), [])
        self.beto.post('/api/notifications/read', json={'request': seen['id']}); self.assertEqual(self.waiting()[0]['seen'], 0)
        self.ana.post('/api/notifications/read', json={'request': seen['id']}); self.assertEqual(self.waiting()[0]['seen'], 1)
        # Repetido en 24 horas no vuelve a avisar; al día siguiente sí.
        self.assertEqual(self.ask(self.doc).status_code, 200); self.assertEqual(self.waiting()[0]['seen'], 1)
        with self.store.db() as db: db.execute('UPDATE access_requests SET created=created-?', (companies.DAY + 1,))
        self.ask(self.doc); self.assertEqual([r['seen'] for r in self.waiting()], [0])
        for access, sees in (('read', 0), ('review', 0), ('manage', 1)):
            key = self.ana.post('/api/tokens', json={'access': access}).json()['token']
            self.assertEqual(len(TestClient(self.app, base_url=ORIGIN).get('/api/notifications', headers={'Authorization': 'Bearer ' + key}).json()['requests']), sees)
        self.share(self.ana, self.doc, seen['person'])
        self.assertEqual(self.waiting(), [])
        self.assertEqual(self.ask(self.doc).status_code, 404)  # ya puede leerlo: no hay nada que pedir

    def test_other_companies_get_the_same_as_nothing_and_leave_no_trace(self):
        self.born('persona:9', 'vecino')
        self.assertUnknown(self.doc, sub='persona:9', ws='vecino')
        with patch.dict(os.environ, {'BOTTIFACT_COLMENA_SPACES': 'vecino'}): self.assertUnknown(self.doc, sub='persona:8')
        self.assertEqual(self.rows('access_requests'), [])

    def test_limits_by_person_and_by_owner(self):
        docs = [self.doc] + [self.publish(self.ana, f'Plan {n}') for n in range(3)]
        with patch.object(companies, 'REQUESTS_BY_PERSON', 2):
            self.assertEqual([self.ask(d).status_code for d in docs[:3]], [200, 200, 429])
            self.assertEqual(self.ask(docs[0]).status_code, 200)
        self.born('persona:10')
        with patch.object(companies, 'REQUESTS_BY_OWNER', 3):
            self.assertEqual([self.ask(d, sub='persona:10').status_code for d in docs[:2]], [200, 429])
        self.assertEqual(len(self.rows('access_requests')), 3)
        self.assertEqual((companies.REQUESTS_BY_PERSON, companies.REQUESTS_BY_OWNER), (10, 30))


class LeavingTests(CompanyCase):
    def setUp(self):
        """Una cuenta con dos identidades (una por empresa) y una sesión directa."""
        super().setUp()
        self.connect(self.owner, sub='persona:7', ws='taller')
        self.assertEqual(self.arrive(self.owner, self.begin(self.owner, space='vecino'), sub='persona:70', ws='vecino').headers['location'], LINK)
        seen = self.owner.get('/api/auth/colmena/pending').json()
        self.assertEqual(self.owner.post('/api/auth/colmena/link', json={'id': seen['id'], 'account': seen['account']['id']}).status_code, 200)
        self.here, self.there = self.come(self.fresh(), 'persona:7'), self.come(self.fresh(), 'persona:70', 'vecino')
        self.docs = {'taller': self.publish(self.here), 'vecino': self.publish(self.there)}

    def sees(self):
        cards = {ws: self.call('preview', ORIGIN + '/a/' + self.docs[ws], sub=sub, ws=ws).status_code for sub, ws in (('persona:7', 'taller'), ('persona:70', 'vecino'))}
        return [bool(self.who(c)) for c in (self.here, self.there, self.owner)], cards

    def assertOnlyTallerLeft(self):
        self.assertEqual(self.sees(), ([False, True, True], {'taller': 401, 'vecino': 200}))
        self.assertEqual(self.there.get('/api/artifacts/' + self.docs['vecino']).status_code, 200)
        self.assertEqual(self.owner.get('/api/artifacts/' + self.docs['taller']).status_code, 200)  # sigue siendo su autora
        self.assertEqual({r['space'] for r in self.rows('artifact_spaces')}, {'taller', 'vecino'})
        self.assertEqual([(r['subject'], r['space']) for r in self.rows('identity_spaces') if r['subject'] in ('persona:7', 'persona:70')], [('persona:70', 'vecino')])

    def test_logout_closes_only_that_company_and_keeps_the_documents(self):
        self.born('persona:8'); self.share(self.here, self.docs['taller'], 'persona:8')
        self.assertEqual(self.sees(), ([True, True, True], {'taller': 200, 'vecino': 200}))
        key = self.here.post('/api/tokens', json={}).json()['token']; limited = self.here.post('/api/tokens', json={'access': 'read'}).json()['token']
        connector = self.here.post('/api/creator/connectors', json={'agent': 'Codex', 'label': 'x', 'device': 'y'}).json()['token']
        own = self.owner.post('/api/tokens', json={}).json()['token']
        use = lambda t, path='/api/session': TestClient(self.app, base_url=ORIGIN).get(path, headers={'Authorization': 'Bearer ' + t}).status_code
        self.assertEqual([use(key), use(limited), use(own), use(connector, '/api/connector/pending')], [200] * 4)
        response = self.logout(sub='persona:7', ws='taller')
        self.assertEqual((response.status_code, response.headers['cache-control']), (200, 'no-store'))
        self.assertOnlyTallerLeft()
        self.assertEqual([use(key), use(limited), use(own), use(connector, '/api/connector/pending')], [401, 401, 200, 401])
        # Quien ya tenía permiso lo sigue viendo, y quien no, sigue sabiendo a quién pedírselo.
        self.assertEqual(self.call('preview', ORIGIN + '/a/' + self.docs['taller'], sub='persona:8').status_code, 200)
        self.born('persona:11')
        self.assertEqual(self.call('preview', ORIGIN + '/a/' + self.docs['taller'], sub='persona:11').json(), {'owner': {'name': 'Propietaria', 'subject': None}})

    def test_the_same_person_in_two_companies_leaves_one_or_all(self):
        both = self.come(self.fresh(), 'persona:7', 'vecino')
        self.logout(sub='persona:7', ws='taller')
        self.assertEqual([bool(self.who(c)) for c in (self.here, both)], [False, True])
        again = self.come(self.fresh(), 'persona:7')
        self.logout(sub='persona:7')
        self.assertEqual([bool(self.who(c)) for c in (again, both, self.there, self.owner)], [False, False, True, True])

    def test_a_repeated_notice_does_nothing(self):
        token = self.issuer.sign(self.issuer.claims(ws='taller', jti='uno', events={colmena.LOGOUT_EVENT: {}}))
        self.logout(token); again = self.come(self.fresh())
        self.assertEqual(self.logout(token).status_code, 200); self.assertTrue(self.who(again))
        self.logout(ws='taller', jti='dos'); self.assertIsNone(self.who(again))

    def test_only_a_signed_logout_for_this_app_closes(self):
        cases = {'otra audiencia': {'aud': 'otra'}, 'otro emisor': {'iss': 'https://otro.test/oidc'}, 'vencido': {'exp': int(time.time()) - 60}, 'sin jti': {'jti': None}, 'sin evento': {'events': None},
                 'otro evento': {'events': {'otro': {}}}, 'evento raro': {'events': {colmena.LOGOUT_EVENT: True}}, 'con nonce': {'nonce': 'n'}, 'de vista': {'uso': 'vista'}, 'de membresía': {'uso': 'membresia', 'active': False}, 'no es persona': {'sub': 'app:7'}, 'espacio raro': {'ws': ''}}
        for name, changes in cases.items():
            with self.subTest(name): self.assertEqual(self.logout(**{'ws': 'taller', **changes}).status_code, 400)
        forged = self.issuer.sign(self.issuer.claims(ws='taller', jti='x', events={colmena.LOGOUT_EVENT: {}}), key=self.issuer.stranger)
        for token in (forged, '', 'hola'): self.assertEqual(self.logout(token or ' ').status_code, 400)
        self.assertEqual(self.sees()[0], [True, True, True])
        colmena.signing_keys.cache_clear(); self.issuer.down = True
        self.assertEqual(self.logout(ws='taller').status_code, 503)  # para que Colmena lo reintente

    def test_invalid_notices_run_out_and_valid_ones_do_not_count(self):
        frozen = patch('portal.auth.time', SimpleNamespace(time=lambda now=time.time(): now)); frozen.start(); self.addCleanup(frozen.stop)
        for _ in range(35): self.assertEqual(self.logout(sub='persona:99', ws='taller').status_code, 200)
        self.assertEqual([self.logout('hola').status_code for _ in range(31)], [400] * 30 + [429])
        # Agotado el cupo ni se mira el token; Colmena lo reintenta.
        late = self.logout(sub='persona:7', ws='taller')
        self.assertEqual(late.status_code, 429); self.assertIn('retry-after', late.headers); self.assertTrue(self.who(self.here))

    def test_a_pending_connection_dies_with_the_notice(self):
        client = self.fresh(); self.enter(client, sub='persona:30')
        waiting = client.get('/api/auth/colmena/pending').json()
        self.logout(sub='persona:30', ws='taller')
        self.assertEqual(client.post('/api/auth/colmena/create', json={'id': waiting['id']}).status_code, 410)

    def test_sessions_from_colmena_last_twelve_hours_and_do_not_renew(self):
        def expires(client):
            with self.store.db(read=True) as db: return db.execute('SELECT expires FROM sessions WHERE hash=?', (digest(client.cookies.get(COOKIE)),)).fetchone()[0]
        first = expires(self.here)
        self.assertLessEqual(first - time.time(), 12 * 3600); self.assertGreater(first - time.time(), 11 * 3600)
        self.age(400); self.who(self.here); self.here.get('/api/artifacts')
        self.assertEqual(expires(self.here), first)
        self.assertGreater(expires(self.owner) - time.time(), 13 * 86400)
        client = self.fresh(); response = self.arrive(client, self.begin(client))
        self.assertIn('Max-Age=43200', next(c for c in response.headers.get_list('set-cookie') if c.startswith(COOKIE + '=')))
        with self.store.db() as db: db.execute('UPDATE sessions SET expires=? WHERE hash=?', (int(time.time()) - 1, digest(self.here.cookies.get(COOKIE))))
        self.assertIsNone(self.who(self.here))

    def test_membership_is_asked_every_five_minutes_of_use(self):
        self.assertTrue(self.who(self.here)); self.age(280); self.assertTrue(self.who(self.here)); self.assertEqual(self.issuer.asked, [])
        self.age(301)
        for _ in range(3): self.assertTrue(self.who(self.here))
        self.assertEqual(self.issuer.asked, [{'client_id': 'margen-prueba', 'sub': 'persona:7', 'ws': 'taller'}])
        self.assertTrue(self.who(self.owner)); self.assertEqual(len(self.issuer.asked), 1)  # la entrada directa no depende de Colmena

    def test_an_inactive_member_leaves_only_that_company(self):
        self.age(301); self.issuer.membership = {'active': False}
        self.assertIsNone(self.who(self.here))
        self.issuer.membership = {}
        self.assertOnlyTallerLeft()

    def test_an_answer_that_does_not_match_closes_the_session(self):
        now = int(time.time())
        for changes in ({'aud': 'otra'}, {'iss': 'https://otro.test/oidc'}, {'exp': now - 60}, {'sub': 'persona:8'}, {'ws': 'vecino'}, {'active': 'true'}, {'active': None}, {'uso': None}, {'uso': 'vista'}, {'uso': None, 'nonce': 'n'}, {'raw': 'hola'}, {'raw': ['hola']}, {'raw': 7},
                        {'raw': self.issuer.sign(self.issuer.claims(active=True), key=self.issuer.stranger)}):
            with self.subTest(changes):
                self.issuer.membership = {}
                client = self.come(self.fresh()); self.age(301); self.issuer.membership = changes
                self.assertIsNone(self.who(client))
        # Se cierra esa sesión; nadie dijo que la persona saliera de la empresa.
        self.assertIn(('persona:7', 'taller'), [(r['subject'], r['space']) for r in self.rows('identity_spaces')])

    def test_without_an_answer_it_lasts_fifteen_minutes(self):
        self.issuer.down = True
        self.age(880); self.assertTrue(self.who(self.here))
        self.age(901); self.assertIsNone(self.who(self.here)); self.assertTrue(self.who(self.owner))
        self.issuer.down = False; self.assertIsNone(self.who(self.here))

    def test_a_key_waits_for_the_answer_instead_of_being_deleted(self):
        key = self.here.post('/api/tokens', json={}).json()['token']
        use = lambda: TestClient(self.app, base_url=ORIGIN).get('/api/session', headers={'Authorization': 'Bearer ' + key}).status_code
        self.issuer.down = True; self.age(901); self.assertEqual([use(), use()], [503, 503])
        self.issuer.down = False; colmena._tried.clear(); self.assertEqual(use(), 200)
        self.age(301); self.issuer.membership = {'raw': 'hola'}; self.assertEqual([use(), use()], [503, 503])
        colmena._tried.clear(); self.issuer.membership = {'active': False}; self.assertEqual([use(), use()], [401, 401])


class MembershipTokenTests(CompanyCase):
    """Margen se identifica al preguntar quién sigue en la empresa, con el pase que Colmena entregó al entrar esa persona (BOT-1665)."""
    def passes(self): return [r['membership_token'] for r in self.rows('colmena_sessions')]

    def key(self, client):
        made = client.post('/api/tokens', json={}).json()['token']
        return lambda: TestClient(self.app, base_url=ORIGIN).get('/api/session', headers={'Authorization': 'Bearer ' + made}).status_code

    def test_each_session_asks_with_its_own(self):
        here, again, there = self.born('persona:7'), self.come(self.fresh()), self.born('persona:8', 'vecino')
        given = list(self.issuer.passes); self.assertEqual(len(given), 3)
        self.age(301)
        for client in (here, again, there): self.assertTrue(self.who(client))
        # Las dos de la misma persona siguen con el de su última entrada.
        self.assertEqual(self.issuer.proofs, ['Bearer ' + given[n] for n in (1, 1, 2)])

    def test_it_never_reaches_the_browser(self):
        client = self.fresh(); said = []
        def keep(response): said.append(response.text + repr(response.headers)); return response
        keep(self.enter(client)); waiting = keep(client.get('/api/auth/colmena/pending')).json()
        keep(client.post('/api/auth/colmena/create', json={'id': waiting['id']}))
        for path in ('/api/session', '/api/me/identities', '/api/tokens'): keep(client.get(path))
        keep(client.post('/api/tokens', json={})); keep(client.post('/api/creator/connectors', json={'agent': 'Claude', 'label': 'a', 'device': 'b'}))
        given, = self.issuer.passes
        self.assertEqual(self.passes(), [given] * 3); self.assertNotIn(given, ''.join(said))

    def test_a_rejected_one_means_entering_again(self):
        client = self.born(); self.issuer.passes.clear(); self.age(301)
        self.assertIsNone(self.who(client))
        # Se cierra la sesión; nadie dijo que la persona saliera de la empresa.
        self.assertEqual([(r['subject'], r['space']) for r in self.rows('identity_spaces')], [('persona:7', 'taller')])
        self.assertTrue(self.who(self.come(client)))

    def test_a_key_works_again_when_its_person_enters(self):
        client = self.born(); use = self.key(client)
        self.come(self.fresh(), 'persona:7', 'vecino'); self.age(301); self.assertEqual(use(), 200)  # entrar a otra empresa no le cambia el suyo
        self.issuer.passes.clear(); self.age(301); self.assertEqual([use(), use()], [503, 503])
        self.come(self.fresh()); self.assertEqual(use(), 200)

    def test_entering_while_it_asks_keeps_the_session(self):
        client = self.born(); use = self.key(client); ask, late = colmena.membership, []
        def slow(origin):
            answer = ask(origin)
            if not late: late.append(answer); self.come(self.fresh())
            return answer
        for check in (lambda: bool(self.who(client)), lambda: use() == 200):
            self.issuer.passes.clear(); late.clear(); self.age(301)
            with patch('portal.colmena.membership', slow): self.assertTrue(check())
            self.assertEqual(late, ['invalid'])

    def test_a_list_with_the_wrong_app_does_not_delete_keys(self):
        client = self.born(); use = self.key(client)
        with patch.dict(os.environ, {'BOTTIFACT_COLMENA_SPACES': 'taller=equivocada,vecino'}): self.age(301); self.assertEqual(use(), 503)
        colmena._tried.clear(); self.assertEqual(use(), 200)

    def test_connecting_again_also_renews_the_keys(self):
        self.connect(self.owner); use = self.key(self.come(self.fresh()))
        self.assertEqual(self.owner.delete('/api/me/identities/' + self.owner.get('/api/me/identities').json()['identities'][0]['id']).status_code, 200)
        self.issuer.passes.clear(); self.connect(self.owner)
        self.age(301); self.assertEqual(use(), 200); self.assertEqual(self.issuer.proofs, ['Bearer ' + p for p in self.issuer.passes])

    def test_an_error_that_is_not_a_rejection_waits(self):
        client = self.born(); self.issuer.down = True; self.age(301); self.assertTrue(self.who(client))
        self.issuer.down = False; colmena._tried.clear(); self.assertTrue(self.who(client))

    def test_without_one_it_asks_without_the_header(self):
        for gives in (False, 'con espacio', 'con\nsalto', 'x' * 1025):
            with self.subTest(gives):
                self.issuer.gives = gives; self.issuer.proofs.clear()
                client = self.born('persona:' + str(len(self.identities()) + 20)); self.age(301)
                self.assertTrue(self.who(client)); self.assertEqual((self.issuer.proofs, set(self.passes())), ([None], {None}))

    def test_an_older_colmena_does_not_erase_the_one_there_is(self):
        client = self.born(); given, = self.issuer.passes
        self.issuer.gives = False; self.come(self.fresh())
        self.age(301); self.assertTrue(self.who(client)); self.assertEqual(self.issuer.proofs, ['Bearer ' + given])

    def test_after_moving_to_another_app_people_enter_again(self):
        client = self.born(); use = self.key(client)
        with patch.dict(os.environ, {'BOTTIFACT_COLMENA_SPACES': 'taller=app-nueva,vecino'}):
            self.age(301); self.assertIsNone(self.who(client)); self.assertEqual(use(), 503)
            self.arrive(client, self.begin(client), aud='app-nueva')
            self.assertTrue(self.who(client)); self.assertEqual(use(), 200)

    def test_a_connection_begun_before_the_update_still_ends(self):
        client = self.fresh(); self.enter(client)
        with self.store.db() as db: db.execute("UPDATE auth_challenges SET extra=json_remove(extra,'$.membership_token') WHERE kind='colmena-link'")
        self.assertEqual(client.post('/api/auth/colmena/create', json={'id': client.get('/api/auth/colmena/pending').json()['id']}).status_code, 200)
        self.assertTrue(self.who(client)); self.assertEqual(self.passes(), [None])


class SharedThenLeftTests(CompanyCase):
    """Lo que le compartieron como `persona:<sub>` vale mientras siga en la empresa del documento, entre por donde entre."""
    def setUp(self):
        super().setUp()
        self.beto = self.born('persona:8', name='Beto Gil'); self.doc = self.publish(self.beto)
        self.connect(self.other)  # persona:7 en taller, con su propia entrada por correo
        self.share(self.beto, self.doc, 'persona:7')

    def reads(self, aid=None, client=None):
        """Por el enlace, en la lista de compartidos y en la búsqueda: las tres salen de consultas distintas."""
        aid, client = aid or self.doc, client or self.client('other@example.com', 'Otra')
        listed = [aid in [a['id'] for a in client.get('/api/artifacts?view=shared' + q).json()['artifacts']] for q in ('', '&q=Plan')]
        return [client.get('/api/artifacts/' + aid).status_code, *listed]

    def test_a_notice_from_colmena_ends_it_in_every_session(self):
        self.assertEqual(self.reads(), [200, True, True])
        self.logout(sub='persona:7', ws='taller')
        self.assertEqual(self.reads(), [404, False, False]); self.assertEqual(self.reads(client=self.other), [404, False, False])
        self.assertEqual(self.beto.get('/api/artifacts/' + self.doc).status_code, 200)
        # El permiso queda guardado: si vuelve a la empresa, vuelve a servir.
        self.come(self.fresh()); self.assertEqual(self.reads(), [200, True, True])

    def test_an_inactive_membership_ends_it_too(self):
        here = self.come(self.fresh()); self.assertEqual(self.reads(), [200, True, True])
        self.age(301); self.issuer.membership = {'active': False}; self.assertIsNone(self.who(here))
        self.assertEqual(self.reads(), [404, False, False])

    def test_another_company_does_not_replace_the_one_of_the_document(self):
        self.come(self.fresh(), 'persona:7', 'vecino')
        self.logout(sub='persona:7', ws='vecino'); self.assertEqual(self.reads(), [200, True, True])
        self.come(self.fresh(), 'persona:7', 'vecino')
        self.logout(sub='persona:7', ws='taller'); self.assertEqual(self.reads(), [404, False, False])

    def test_what_no_company_owns_and_grants_by_email_stay(self):
        personal = self.publish(self.owner, 'Plan propio'); self.share(self.owner, personal, 'persona:7')
        mail = self.publish(self.beto, 'Plan por correo'); self.share(self.beto, mail, 'other@example.com')
        self.logout(sub='persona:7')
        self.assertEqual([self.reads(a) for a in (personal, mail, self.doc)], [[200, True, True], [200, True, True], [404, False, False]])


class OwnAppTests(CompanyCase):
    """Cada empresa registra su propia app en Colmena: lo que se firma para una no sirve para la otra."""
    OWN = 'app-de-vecino'

    def setUp(self):
        super().setUp()
        listed = patch.dict(os.environ, {'BOTTIFACT_COLMENA_SPACES': f'taller, vecino={self.OWN}'}); listed.start(); self.addCleanup(listed.stop)

    def test_each_company_enters_with_its_own_app(self):
        for space, app in (('taller', CLIENT), ('vecino', self.OWN), ('fuera-de-la-lista', CLIENT)):
            with self.subTest(space):
                client = self.fresh(); p = self.begin(client, space=space)
                self.assertEqual(p['client_id'], app)
                self.assertEqual(self.arrive(client, p, ws=space, aud=app).headers['location'], LINK)
                self.assertEqual(self.issuer.requests[-1][1]['client_id'], app)

    def test_a_token_for_the_app_of_another_company_is_refused(self):
        for space, app in (('taller', self.OWN), ('vecino', CLIENT), ('fuera-de-la-lista', self.OWN), ('vecino', [self.OWN]), ('vecino', None)):
            with self.subTest(space=space, app=app):
                client = self.fresh()
                self.assertIn('/login?error=colmena_session', self.arrive(client, self.begin(client, space=space), ws=space, aud=app).headers['location'])
                self.assertEqual(self.call('preview', NOWHERE, ws=space, aud=app).status_code, 401)
                self.assertEqual(self.logout(ws=space, aud=app).status_code, 400)
        answer = self.call('preview', NOWHERE, ws='vecino', aud=self.OWN)
        self.assertEqual((answer.status_code, answer.json()), (401, {'reconnect': True}))  # la app sí; falta la cuenta
        self.assertEqual(self.identities(), [])
        for app in ('otra', [CLIENT], None): self.assertEqual(self.logout(aud=app).status_code, 400)

    def test_a_deeply_nested_token_is_refused_without_an_error(self):
        part = lambda raw: base64.urlsafe_b64encode(raw).rstrip(b'=').decode()
        head, deep = json.dumps({'alg': 'RS256', 'kid': 'x'}).encode(), b'{"a":' + b'[' * 5800 + b']' * 5
        for token in ('.'.join([part(head), part(deep), 'eA']), '.'.join([part(deep), part(b'{}'), 'eA'])):
            self.assertLess(len(token), 8192); self.assertEqual(self.logout(token).status_code, 400)
        # El tope de profundidad depende de la versión de Python: aquí se fuerza en los dos lugares que leen sin firma.
        for reader in ('decode', 'get_unverified_header'):
            with self.subTest(reader), patch('portal.colmena.jwt.' + reader, side_effect=RecursionError):
                self.assertEqual(self.logout().status_code, 400)

    def test_cards_and_a_named_notice_work_with_the_own_app(self):
        there = self.born('persona:8', 'vecino', aud=self.OWN)
        doc = self.publish(there, 'Plan de vecino')
        self.assertEqual(self.call('preview', ORIGIN + '/a/' + doc, sub='persona:8', ws='vecino', aud=self.OWN).status_code, 200)
        self.assertEqual(self.logout(sub='persona:8', ws='vecino', aud=self.OWN).status_code, 200)
        self.assertIsNone(self.who(there))

    def test_membership_is_asked_for_the_app_of_that_company(self):
        here, there = self.born('persona:7', aud=CLIENT), self.born('persona:7' + '0', 'vecino', aud=self.OWN)
        self.age(301); self.issuer.asked.clear()
        self.assertTrue(self.who(here)); self.assertTrue(self.who(there))
        self.assertEqual([(a['ws'], a['client_id']) for a in self.issuer.asked], [('taller', CLIENT), ('vecino', self.OWN)])
        self.age(301); self.issuer.membership = {'aud': CLIENT}
        self.assertTrue(self.who(here)); self.assertIsNone(self.who(there))

    def test_a_notice_without_company_closes_only_what_uses_that_app(self):
        here = self.born('persona:7')
        there = self.fresh(); self.arrive(there, self.begin(there, space='vecino'), ws='vecino', aud=self.OWN)
        waiting = self.fresh(); self.enter(waiting, sub='persona:30')
        self.assertEqual(self.logout(sub='persona:30', aud=self.OWN).status_code, 200)
        self.assertEqual(waiting.get('/api/auth/colmena/pending').status_code, 200)
        self.logout(sub='persona:30', aud=CLIENT); self.assertEqual(waiting.get('/api/auth/colmena/pending').status_code, 404)
        self.logout(sub='persona:7', aud=self.OWN)
        self.assertEqual([bool(self.who(c)) for c in (here, there)], [True, False])
        self.assertEqual([r['space'] for r in self.rows('identity_spaces') if r['subject'] == 'persona:7'], ['taller'])

    def test_a_badly_written_list_does_not_start(self):
        for listed in ('vecino=', '=app', 'uno,uno=app', 'Uno', 'uno=a b', 'uno=a=b'):
            with self.subTest(listed), patch.dict(os.environ, {'BOTTIFACT_COLMENA_SPACES': listed}), self.assertRaises(ValueError): companies.listed()


class MigrationTests(unittest.TestCase):
    """Nada de lo que existe cambia al subir, al bajar ni al volver a subir."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = tmp.name; self.file = Path(tmp.name) / 'bottifact.sqlite3'

    def sql(self, script):
        db = sqlite3.connect(self.file)
        try: db.executescript(script)
        finally: db.close()

    def picture(self):
        db = sqlite3.connect(self.file)
        try:
            schema = {r[0]: r[1] for r in db.execute("SELECT name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%%' AND tbl_name NOT IN (%s)" % ','.join('?' * len(NEW)), sorted(NEW))}
            tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'artifact_fts%' AND name NOT LIKE 'sqlite_%'") if r[0] not in NEW]
            return schema, {t: sorted(map(repr, db.execute(f'SELECT * FROM "{t}"'))) for t in tables}
        finally: db.close()

    def tables(self):
        db = sqlite3.connect(self.file)
        try: return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        finally: db.close()

    def seed(self):
        app = create_app(self.root, origin=ORIGIN); store = app.state.store
        def client(email):
            c = TestClient(app, base_url=ORIGIN, headers={'Origin': ORIGIN}); c.cookies.set(COOKIE, store.session(store.user(email, email.split('@')[0])['id'])); return c
        owner, links = client('owner@example.com'), {}
        for n, (visibility, space) in enumerate([('private', 'Personal'), ('invited', 'Informes'), ('unlisted', 'Personal'), ('public', 'Notas'), ('private', 'Informes')]):
            aid = owner.post('/api/artifacts', json={'title': f'Doc {n}', 'space': space, 'html': HTML.replace('informe-prueba', f'doc-{n}')}).json()['id']
            body = {'visibility': visibility, 'grants': [{'email': 'other@example.com', 'role': 'commenter'}], 'domain_grants': [{'domain': 'team.test', 'role': 'viewer'}]} if visibility == 'invited' else {'visibility': visibility}
            self.assertEqual(owner.put(f'/api/artifacts/{aid}/access', json=body).status_code, 200); links[aid] = visibility
        return links

    def opened(self, links):
        app = create_app(self.root, origin=ORIGIN); store = app.state.store
        out = {}
        for email in ('owner@example.com', 'other@example.com', 'x@team.test', None):
            c = TestClient(app, base_url=ORIGIN)
            if email: c.cookies.set(COOKIE, store.session(store.user(email, 'x')['id']))
            out[email] = [c.get('/api/artifacts/' + aid).status_code for aid in links]
        return out

    def test_up_down_up_changes_nothing_that_existed(self):
        links = self.seed()
        self.sql(DOWN.read_text())  # así era la base antes de esta versión, sin que la nueva la haya abierto con datos
        self.assertFalse(NEW & self.tables())
        before = self.picture()
        self.assertEqual([len(before[1][t]) for t in ('artifacts', 'grants', 'domain_grants')], [5, 1, 1])
        db = sqlite3.connect(self.file)
        self.assertEqual([tuple(r) for r in db.execute('SELECT visibility,space FROM artifacts ORDER BY title')], [('private', 'Personal'), ('invited', 'Informes'), ('unlisted', 'Personal'), ('public', 'Notas'), ('private', 'Informes')]); db.close()
        Store(self.root); self.assertLessEqual(NEW, self.tables()); self.assertEqual(self.picture(), before)
        Store(self.root); self.assertEqual(self.picture(), before)
        self.sql(DOWN.read_text()); self.assertFalse(NEW & self.tables()); self.assertEqual(self.picture(), before)
        Store(self.root); self.assertEqual(self.picture(), before)
        db = sqlite3.connect(self.file); self.assertEqual(db.execute('SELECT count(*) FROM artifact_spaces').fetchone()[0], 0); db.close()
        self.assertEqual(self.opened(links), {'owner@example.com': [200] * 5, 'other@example.com': [404, 200, 200, 200, 404], 'x@team.test': [404, 200, 200, 200, 404], None: [404, 404, 200, 200, 404]})

    def test_down_closes_what_the_old_version_could_not_watch(self):
        store = Store(self.root); origin = {'issuer': 'https://colmena.test/oidc', 'subject': 'persona:7', 'space': 'taller'}
        direct = store.user('owner@example.com', 'x')['id']
        with store.db() as db:
            db.execute("INSERT INTO users VALUES('nueva',NULL,'Ana',1)"); db.execute("INSERT INTO users VALUES('visita',NULL,'V',0)")
            db.execute("INSERT INTO external_identities VALUES('https://colmena.test/oidc','persona:7','nueva',1)")
            companies.seen(db, *origin.values())
            # persona:9 salió de la empresa; persona:10 está conectada y todavía no ha entrado desde ella; persona:11 salió y volvió.
            for who in ('persona:9', 'persona:11'): companies.leaves(db, origin['issuer'], who, 'taller')
            companies.seen(db, origin['issuer'], 'persona:11', 'taller'); db.execute("INSERT INTO external_identities VALUES('https://colmena.test/oidc','persona:10','nueva',1)")
            db.execute("INSERT INTO users VALUES('salio',NULL,'Eva',1)"); db.execute("INSERT INTO external_identities VALUES('https://colmena.test/oidc','persona:9','salio',1)")
            for aid, space in (('a', 'Informes'), ('b', ' Personal ')):
                db.execute('INSERT INTO artifacts(id,owner,title,space,document_id,updated) VALUES(?,?,?,?,?,1)', (aid, direct, aid, space, aid))
                db.execute('INSERT INTO artifact_spaces VALUES(?,?,?)', (aid, origin['issuer'], origin['space']))
                for who in ('persona:7', 'persona:9', 'persona:10', 'persona:11', 'eva@example.com'): db.execute("INSERT INTO grants(artifact,email,role) VALUES(?,?,'viewer')", (aid, who))
        store.session('nueva', origin); kept = store.session(direct)
        self.sql(DOWN.read_text())
        grants = sqlite3.connect(self.file).execute('SELECT artifact,email FROM grants').fetchall()
        self.assertEqual({(a, w) for a in 'ab' for w in ('persona:7', 'persona:9', 'persona:10', 'persona:11', 'eva@example.com')} - set(grants), {('a', 'persona:9'), ('b', 'persona:9')})
        state = self.picture()[1]
        self.assertEqual(len(state['sessions']), 1); self.assertIn(digest(kept), state['sessions'][0])
        verified = lambda: {r[0]: r[1] for r in sqlite3.connect(self.file).execute('SELECT id,verified FROM users')}
        self.assertEqual(verified(), {'nueva': 0, 'salio': 0, 'visita': 0, direct: 1})
        Store(self.root); self.assertEqual(verified(), {'nueva': 1, 'salio': 1, 'visita': 0, direct: 1})


if __name__ == '__main__': unittest.main()
