"""«Entrar con Colmena» contra un emisor falso que sí revisa PKCE: ingreso, vínculo con un clic y vista previa."""
import base64
import hashlib
import json
import os
import re
import secrets
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from portal import colmena, test_app
from portal.app import COOKIE, create_app
from portal.auth import AUTH_COOKIE, target
from portal.test_app import HTML, ORIGIN

CLIENT = 'margen-prueba'
LINK = '/auth/colmena/link'
SPACE_COOKIE = colmena.SPACE_COOKIE


class Issuer:
    """Emisor OIDC mínimo: jwks, token y membresía. `codes` guarda qué token y qué reto PKCE corresponde a cada código;
    `membership` cambia los reclamos con los que contesta si alguien sigue en su empresa.
    `passes` son los pases que entregó al entrar cada persona y `proofs`, las cabeceras con las que le preguntaron; con `gives` en
    False es un Colmena anterior, que no los entrega."""
    def __init__(self):
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.stranger = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.codes, self.requests, self.down, self.kid = {}, [], False, 'k1'
        self.membership, self.asked, self.keys_asked = {}, [], 0
        self.passes, self.proofs, self.gives = {}, [], True
        issuer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args): pass

            def answer(self, status, body):
                data = json.dumps(body).encode()
                self.send_response(status); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(data)))
                self.end_headers(); self.wfile.write(data)

            def do_GET(self):
                # Como Cloudflare delante de Colmena: el agente por defecto de urllib no pasa.
                if self.headers.get('user-agent', '').startswith('Python-urllib'): return self.answer(403, {})
                if not issuer.down and self.path.startswith('/oidc/membership?'):
                    asked = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}; issuer.asked.append(asked)
                    proof = self.headers.get('authorization'); issuer.proofs.append(proof)
                    if proof is not None and issuer.passes.get(proof.removeprefix('Bearer ')) != (asked['client_id'], asked['sub'], asked['ws']): return self.answer(401, {'error': 'invalid_token'})
                    data = (issuer.membership.get('raw') or issuer.sign(issuer.claims(**{'name': None, 'email': None, 'jti': 'j', 'aud': asked['client_id'], 'sub': asked['sub'], 'ws': asked['ws'], 'uso': 'membresia', 'active': True, **issuer.membership})))
                    return self.answer(200, data if isinstance(data, list) else {'token': data})
                if issuer.down or self.path != '/oidc/jwks': return self.answer(503 if issuer.down else 404, {})
                issuer.keys_asked += 1
                jwk = jwt.algorithms.RSAAlgorithm.to_jwk(issuer.key.public_key(), as_dict=True)
                self.answer(200, {'keys': [{**jwk, 'kid': issuer.kid, 'use': 'sig', 'alg': 'RS256'}]})

            def do_POST(self):
                form = {k: v[0] for k, v in parse_qs(self.rfile.read(int(self.headers['content-length'])).decode()).items()}
                issuer.requests.append((self.path, form))
                token, challenge = issuer.codes.pop(form.get('code'), (None, None))
                proof = base64.urlsafe_b64encode(hashlib.sha256(form.get('code_verifier', '').encode()).digest()).rstrip(b'=').decode()
                if self.path != '/oidc/token' or not token or proof != challenge: return self.answer(400, {'error': 'invalid_grant'})
                body = {'id_token': token, 'access_token': 'no-sirve', 'token_type': 'Bearer', 'expires_in': 300}
                if issuer.gives:
                    said = jwt.decode(token, options={'verify_signature': False}) if token.count('.') == 2 else {}
                    body['membership_token'] = issuer.gives if isinstance(issuer.gives, str) else 'pase-' + secrets.token_urlsafe(24)
                    issuer.passes[body['membership_token']] = (said.get('aud'), said.get('sub'), said.get('ws'))
                self.answer(200, body)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.url = f'http://127.0.0.1:{self.server.server_port}/oidc'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def sign(self, claims, key=None, algorithm='RS256', kid='k1'):
        return jwt.encode(claims, None if algorithm == 'none' else key or self.key, algorithm=algorithm, headers={'kid': kid})

    def claims(self, **changes):
        now = int(time.time())
        made = {'iss': self.url, 'aud': CLIENT, 'sub': 'persona:7', 'ws': 'taller', 'name': 'Ana Ruiz', 'email': 'ana@example.com', 'iat': now, 'exp': now + 300, **changes}
        return {k: v for k, v in made.items() if v is not None}


class ColmenaCase(unittest.TestCase):
    client, event, access = (getattr(test_app.PortalTests, n) for n in ('client', 'event', 'access'))
    setUpPortal = test_app.PortalTests.setUp

    @classmethod
    def setUpClass(cls):
        cls.issuer = Issuer()
        cls.addClassCleanup(cls.issuer.server.server_close)
        cls.addClassCleanup(cls.issuer.server.shutdown)

    def setUp(self):
        env = patch.dict(os.environ, {'BOTTIFACT_COLMENA_ISSUER': self.issuer.url, 'BOTTIFACT_COLMENA_CLIENT': CLIENT, 'BOTTIFACT_COLMENA_SPACES': 'taller, vecino'})
        env.start(); self.addCleanup(env.stop)
        colmena.signing_keys.cache_clear()
        self.issuer.down = False; self.issuer.requests.clear(); self.issuer.membership = {}; self.issuer.asked.clear(); colmena._tried.clear()
        self.issuer.passes.clear(); self.issuer.proofs.clear(); self.issuer.gives = True
        self.setUpPortal(); self.addCleanup(self.tmp.cleanup)
        self.browser = TestClient(self.app, base_url=ORIGIN, headers={'Origin': ORIGIN})

    def begin(self, client, next='/', space='taller'):
        response = client.get('/auth/colmena', params={'espacio': space, 'next': next}, follow_redirects=False)
        self.assertEqual(response.status_code, 303, response.text)
        self.assertEqual(response.headers['location'].split('?')[0], self.issuer.url + '/authorize')
        return {k: v[0] for k, v in parse_qs(urlsplit(response.headers['location']).query).items()}

    def arrive(self, client, params, token=None, code='codigo', **changes):
        self.issuer.codes[code] = (token or self.issuer.sign(self.issuer.claims(**{'nonce': params['nonce'], **changes})), params['code_challenge'])
        return client.get('/auth/colmena/callback', params={'code': code, 'state': params['state']}, follow_redirects=False)

    def enter(self, client, next='/', **changes): return self.arrive(client, self.begin(client, next), **changes)

    def who(self, client): return client.get('/api/session').json()['user']

    def identities(self):
        with self.store.db(read=True) as db: return [dict(r) for r in db.execute('SELECT * FROM external_identities')]

    def place(self, aid, space='taller', shelf='Informes'):
        """Lo deja como si se hubiera publicado desde esa empresa."""
        with self.store.db() as db:
            db.execute('INSERT OR REPLACE INTO artifact_spaces VALUES(?,?,?)', (aid, self.issuer.url, space))
            db.execute('UPDATE artifacts SET space=? WHERE id=?', (shelf, aid))

    def connect(self, client, **changes):
        """Todo el camino: llega de Colmena, ve la página y hace clic."""
        self.assertEqual(self.enter(client, **changes).headers['location'], LINK)
        seen = client.get('/api/auth/colmena/pending').json()
        done = client.post('/api/auth/colmena/link', json={'id': seen['id'], 'account': seen['account']['id']})
        self.assertEqual(done.status_code, 200, done.text)
        return done


class EntryTests(ColmenaCase):
    def test_request_follows_the_contract(self):
        p = self.begin(self.browser, '/a/' + 'a' * 32)
        self.assertEqual({k: p[k] for k in ('response_type', 'client_id', 'redirect_uri', 'scope', 'code_challenge_method', 'espacio')},
                         {'response_type': 'code', 'client_id': CLIENT, 'redirect_uri': ORIGIN + '/auth/colmena/callback', 'scope': 'openid email profile', 'code_challenge_method': 'S256', 'espacio': 'taller'})
        self.arrive(self.browser, p)
        path, form = self.issuer.requests[-1]
        self.assertEqual((path, set(form)), ('/oidc/token', {'grant_type', 'code', 'redirect_uri', 'client_id', 'code_verifier'}))
        for bad in ('', 'Taller', 'a/b', 'a' * 64, 'taller\n'):
            self.assertEqual(self.browser.get('/auth/colmena', params={'espacio': bad}, follow_redirects=False).status_code, 422)

    def test_same_email_never_enters_and_nothing_links_without_the_click(self):
        owner = self.store.user('owner@example.com', 'Propietaria')
        response = self.enter(self.browser, email='owner@example.com', name='Propietaria', email_verified=True)
        self.assertEqual(response.headers['location'], LINK)
        self.assertIsNone(self.who(self.browser)); self.assertNotIn(COOKIE, self.browser.cookies)
        self.assertIsNone(self.browser.get('/api/auth/colmena/pending').json()['account'])
        self.assertEqual(self.browser.post('/api/auth/colmena/link', json={'id': 'x', 'account': owner['id']}).status_code, 401)
        # Con sesión abierta tampoco: abrir el enlace, ver la página y recargarla no conecta nada.
        self.assertEqual(self.enter(self.owner, email='owner@example.com').headers['location'], LINK)
        self.owner.get(LINK); self.owner.get('/api/auth/colmena/pending')
        self.assertEqual(self.identities(), [])

    def test_link_after_the_click_then_enter_from_another_browser(self):
        destination = '/a/' + self.a['id'] + '?thread=n1'
        done = self.connect(self.owner, next=destination)
        self.assertEqual(done.json()['next'], destination)
        self.assertEqual([(r['issuer'], r['subject']) for r in self.identities()], [(self.issuer.url, 'persona:7')])
        response = self.enter(self.browser, destination, email='otro@example.com')
        self.assertEqual(response.headers['location'], destination)
        self.assertEqual(self.who(self.browser)['email'], 'owner@example.com')
        self.assertEqual(self.browser.cookies.get(SPACE_COOKIE), 'taller')
        self.assertNotIn(AUTH_COOKIE, self.browser.cookies)
        # Otra persona del mismo espacio, con el mismo correo, no es la misma identidad.
        third = TestClient(self.app, base_url=ORIGIN, headers={'Origin': ORIGIN})
        self.assertEqual(self.enter(third, sub='persona:8', email='owner@example.com').headers['location'], LINK)
        self.assertIsNone(self.who(third))

    def test_sign_in_with_a_code_in_between_keeps_the_pending_link(self):
        self.assertEqual(target(LINK + '?x=1'), LINK); self.assertEqual(target('/auth/colmena/done?x=1'), '/auth/colmena/done')
        self.enter(self.browser)
        env = {'BOTTIFACT_EMAIL_URL': 'https://email.test', 'BOTTIFACT_EMAIL_KEY': 'test', 'BOTTIFACT_EMAIL_FROM': 'x@example.com', 'BOTTIFACT_AUTH_SECRET': 'test-secret'}
        with patch.dict(os.environ, env), patch('portal.auth.send_code', return_value={'id': 'm'}) as send:
            cid = self.browser.post('/api/auth/email', json={'email': 'other@example.com', 'next': LINK}).json()['challenge']
            done = self.browser.post('/api/auth/email/verify', json={'challenge': cid, 'code': send.call_args.args[1]})
        self.assertEqual(done.json()['next'], LINK)
        seen = self.browser.get('/api/auth/colmena/pending').json()
        self.assertEqual((seen['name'], seen['email'], seen['espacio'], seen['account']['email']), ('Ana Ruiz', 'ana@example.com', 'taller', 'other@example.com'))
        self.assertEqual(self.identities(), [])
        self.assertEqual(self.browser.post('/api/auth/colmena/link', json={'id': seen['id'], 'account': seen['account']['id']}).status_code, 200)
        self.assertEqual(len(self.identities()), 1)

    def test_pending_link_expires_is_single_use_and_belongs_to_its_browser(self):
        self.enter(self.owner)
        seen = self.owner.get('/api/auth/colmena/pending').json(); body = {'id': seen['id'], 'account': seen['account']['id']}
        other = self.other.get('/api/session').json()['user']['id']
        self.assertEqual(self.other.get('/api/auth/colmena/pending').status_code, 404)
        self.assertEqual(self.other.post('/api/auth/colmena/link', json={**body, 'account': other}).status_code, 410)
        self.assertEqual(self.owner.post('/api/auth/colmena/link', json=body, headers={'Origin': 'https://evil.test'}).status_code, 403)
        self.assertEqual(self.owner.post('/api/auth/colmena/link', json={**body, 'account': other}).status_code, 409)
        self.assertEqual(self.owner.post('/api/auth/colmena/link', json={**body, 'id': 'f' * 64}).status_code, 410)
        token = self.owner.post('/api/tokens', json={}).json()['token']
        self.assertEqual(self.owner.post('/api/auth/colmena/link', json=body, headers={'Authorization': 'Bearer ' + token}).status_code, 403)
        with self.store.db() as db: db.execute("UPDATE auth_challenges SET expires=? WHERE kind='colmena-link'", (int(time.time()),))
        self.assertEqual(self.owner.post('/api/auth/colmena/link', json=body).status_code, 410)
        self.assertEqual(self.identities(), [])
        self.enter(self.owner)
        cookie = self.owner.cookies.get(colmena.LINK_COOKIE)
        seen = self.owner.get('/api/auth/colmena/pending').json(); body = {'id': seen['id'], 'account': seen['account']['id']}
        self.assertEqual(self.owner.post('/api/auth/colmena/link', json=body).status_code, 200)
        self.owner.cookies.set(colmena.LINK_COOKIE, cookie)
        self.assertEqual(self.owner.post('/api/auth/colmena/link', json=body).status_code, 410)

    def test_an_identity_cannot_move_to_a_second_account(self):
        self.enter(self.other); seen = self.other.get('/api/auth/colmena/pending').json()
        self.connect(self.owner)
        self.assertEqual(self.other.post('/api/auth/colmena/link', json={'id': seen['id'], 'account': seen['account']['id']}).status_code, 409)
        self.assertEqual(len(self.identities()), 1)

    def test_unlinking_closes_the_door_but_not_the_open_sessions(self):
        self.connect(self.owner); self.enter(self.browser)
        rows = self.owner.get('/api/me/identities').json()['identities']
        self.assertEqual([(r['server'], r['person']) for r in rows], [('127.0.0.1', '7')])
        self.assertEqual(self.other.get('/api/me/identities').json()['identities'], [])
        path = '/api/me/identities/' + rows[0]['id']
        self.assertEqual(self.other.delete(path).status_code, 404)
        self.assertEqual(self.owner.delete(path).status_code, 200)
        self.assertEqual(self.who(self.browser)['email'], 'owner@example.com')
        fresh = TestClient(self.app, base_url=ORIGIN)
        self.assertEqual(self.enter(fresh).headers['location'], LINK); self.assertIsNone(self.who(fresh))

    def test_bad_tokens_are_rejected(self):
        self.connect(self.owner)
        public = self.issuer.key.public_key()
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        pem = public.public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)

        def hs256(claims):
            part = lambda v: base64.urlsafe_b64encode(json.dumps(v).encode() if isinstance(v, dict) else v).rstrip(b'=')
            import hmac
            head = part({'alg': 'HS256', 'typ': 'JWT', 'kid': 'k1'}) + b'.' + part(claims)
            return (head + b'.' + part(hmac.digest(pem, head, 'sha256'))).decode()
        cases = {'otra audiencia': {'aud': 'otro'}, 'audiencia en lista': {'aud': [CLIENT, 'otro']}, 'otro emisor': {'iss': 'https://otro.example/oidc'}, 'emisor con barra': {'iss': self.issuer.url + '/'},
                 'vencido': {'exp': int(time.time()) - 60}, 'sin vencimiento': {'exp': None}, 'sin nonce': {'nonce': None}, 'otro nonce': {'nonce': 'otro'}, 'nonce raro': {'nonce': 7},
                 'de vista previa': {'uso': 'vista'}, 'uso vacío': {'uso': ''}, 'de membresía': {'uso': 'membresia', 'active': True}, 'no es persona': {'sub': 'app:7'}, 'persona vacía': {'sub': 'persona:'}, 'otro espacio': {'ws': 'ajeno'}, 'sin espacio': {'ws': None}}
        made = {name: (lambda p, c=c: self.issuer.sign(self.issuer.claims(**{'nonce': p['nonce'], **c}))) for name, c in cases.items()}
        made |= {'alg none': lambda p: self.issuer.sign(self.issuer.claims(nonce=p['nonce']), algorithm='none'),
                 'HS256 con la llave pública': lambda p: hs256(self.issuer.claims(nonce=p['nonce'])),
                 'firmado por otro': lambda p: self.issuer.sign(self.issuer.claims(nonce=p['nonce']), key=self.issuer.stranger),
                 'llave desconocida': lambda p: self.issuer.sign(self.issuer.claims(nonce=p['nonce']), kid='k2'), 'no es un token': lambda p: 'hola'}
        for name, make in made.items():
            with self.subTest(name):
                client = TestClient(self.app, base_url=ORIGIN)
                with self.store.db() as db: db.execute('DELETE FROM auth_limits')
                params = self.begin(client, '/a/' + 'b' * 32)
                location = self.arrive(client, params, token=make(params)).headers['location']
                self.assertEqual(parse_qs(urlsplit(location).query), {'error': ['colmena_session'], 'next': ['/a/' + 'b' * 32]})
                self.assertIsNone(self.who(client)); self.assertEqual(client.get('/api/auth/colmena/pending').status_code, 404)

    def test_state_is_bound_to_the_browser_and_codes_work_once(self):
        self.connect(self.owner)
        params = self.begin(self.browser)
        stranger = TestClient(self.app, base_url=ORIGIN)
        self.assertIn('error=', self.arrive(stranger, params).headers['location']); self.assertIsNone(self.who(stranger))
        self.assertEqual(self.arrive(self.browser, params).headers['location'], '/')
        self.assertIn('error=', self.arrive(self.browser, params).headers['location'])  # el estado ya se usó
        again = self.begin(self.browser)
        self.issuer.codes.clear()
        repeated = self.browser.get('/auth/colmena/callback', params={'code': 'codigo', 'state': again['state']}, follow_redirects=False)
        self.assertIn('error=', repeated.headers['location'])
        late = self.begin(stranger)
        with self.store.db() as db: db.execute("UPDATE auth_challenges SET expires=1 WHERE kind='colmena'")
        self.assertIn('error=', self.arrive(stranger, late).headers['location'])
        denied = self.begin(stranger)
        self.assertIn('error=', stranger.get('/auth/colmena/callback', params={'error': 'access_denied', 'state': denied['state']}, follow_redirects=False).headers['location'])
        self.assertIsNone(self.who(stranger))

    def test_merging_accounts_moves_the_identity(self):
        self.connect(self.other)
        with patch.dict(os.environ, {'BOTTIFACT_OWNER_ALIASES': 'owner@example.com,other@example.com'}):
            app = create_app(self.tmp.name, origin=ORIGIN)
            owner = app.state.store.user('owner@example.com', 'x')['id']
            self.assertEqual([r['user_id'] for r in self.identities()], [owner])
            client = TestClient(app, base_url=ORIGIN)
            self.enter(client); self.assertEqual(self.who(client)['email'], 'owner@example.com')


class OffTests(unittest.TestCase):
    setUp, tearDown, client = (getattr(test_app.PortalTests, n) for n in ('setUp', 'tearDown', 'client'))

    def test_without_both_variables_nothing_exists(self):
        for env in ({}, {'BOTTIFACT_COLMENA_ISSUER': 'https://colmena.example/oidc'}, {'BOTTIFACT_COLMENA_CLIENT': 'x'}):
            with self.subTest(env), patch.dict(os.environ, env):
                self.assertFalse(self.owner.get('/api/auth/options').json()['colmena'])
                for method, path in [('GET', '/auth/colmena?espacio=taller'), ('GET', '/auth/colmena/callback'), ('GET', LINK), ('GET', '/auth/colmena/done'), ('GET', '/api/auth/colmena/pending'), ('POST', '/api/auth/colmena/link'),
                                     ('POST', '/api/auth/colmena/create'), ('POST', colmena.LOGOUT), ('GET', '/api/colmena/preview/page'), ('POST', '/api/colmena/access-request'),
                                     ('GET', '/api/me/identities'), ('DELETE', '/api/me/identities/x'), ('GET', '/api/colmena/preview'), ('GET', '/api/me/channel-hooks'), ('POST', '/api/me/channel-hooks'),
                                     ('POST', '/api/me/channel-hooks/x/test'), ('PATCH', '/api/me/channel-hooks/x'), ('DELETE', '/api/me/channel-hooks/x')]:
                    self.assertEqual(self.owner.request(method, path, json={} if method != 'GET' else None, follow_redirects=False).status_code, 404, path)

    def test_a_remote_issuer_needs_https(self):
        with patch.dict(os.environ, {'BOTTIFACT_COLMENA_ISSUER': 'http://colmena.example/oidc', 'BOTTIFACT_COLMENA_CLIENT': 'x'}), self.assertRaises(ValueError):
            create_app(self.tmp.name, origin=ORIGIN)


class PreviewTests(ColmenaCase):
    def setUp(self):
        super().setUp()
        self.connect(self.other)
        self.url = ORIGIN + '/a/' + self.a['id']
        self.place(self.a['id'])

    def ask(self, url=None, token=None, client=None, **changes):
        token = token or self.issuer.sign(self.issuer.claims(**{'uso': 'vista', 'name': None, 'email': None, **changes}))
        return (client or TestClient(self.app, base_url=ORIGIN)).get('/api/colmena/preview', params={'url': url or self.url}, headers={'Authorization': 'Bearer ' + token})

    def test_card_for_who_can_read_and_the_same_404_for_what_cannot_be_named(self):
        with self.store.db() as db: before = db.execute('SELECT count(*) FROM sessions').fetchone()[0]
        hidden = self.ask(ORIGIN + '/a/' + 'f' * 32)
        denied = self.ask()
        self.assertEqual((denied.status_code, denied.json()), (403, {'owner': {'name': 'Propietaria', 'subject': None}}))
        self.access()
        self.assertEqual(self.owner.post(self.path + '/review', json=self.event()).status_code, 200)
        self.assertEqual(self.other.post(self.path + '/review', json=self.event(id='nota-propia', entry_type='note')).status_code, 200)
        self.owner.post(self.path + '/versions', json={'title': 'Informe privado', 'space': 'Informes', 'html': HTML + '<p>Dos</p>'})
        self.owner.post(self.path + '/versions', json={'title': 'Borrador', 'html': HTML + '<p>Tres</p>', 'mode': 'draft'})
        shown = self.ask()
        self.assertEqual(shown.status_code, 200, shown.text)
        body = shown.json()
        self.assertRegex(body.pop('updated'), r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
        self.assertEqual(body, {'title': 'Informe privado', 'description': 'Cifra de ejemplo Dos', 'version': 2, 'open_comments': 1, 'page': True})
        self.assertEqual(shown.headers['cache-control'], 'no-store'); self.assertNotIn('set-cookie', shown.headers)
        cases = {'otro sitio': self.ask('https://evil.test/a/' + self.a['id']),
                 'otra ruta': self.ask(ORIGIN + '/api/artifacts/' + self.a['id']), 'url rota': self.ask('http://['), 'sin url': self.ask(' ')}
        for name, response in cases.items():
            with self.subTest(name):
                self.assertEqual((response.status_code, response.json(), response.headers['cache-control']), (404, hidden.json(), 'no-store'))
        with self.store.db(read=True) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM sessions').fetchone()[0], before)
            self.assertEqual([db.execute('SELECT count(*) FROM ' + t).fetchone()[0] for t in ('artifact_views', 'artifact_visits')], [0, 0])

    def test_a_public_artifact_still_needs_the_link_and_a_draft_has_no_card(self):
        self.access(visibility='public', grants=[])
        self.assertEqual(self.ask().status_code, 200)
        self.assertEqual((self.ask(sub='persona:99').status_code, self.ask(sub='persona:99').json()), (401, {'reconnect': True}))
        draft = self.other.post('/api/artifacts', json={'title': 'Sin publicar', 'html': HTML.replace('informe-prueba', 'otro'), 'mode': 'draft'}).json()
        self.place(draft['id'])
        self.assertEqual(self.ask(ORIGIN + '/a/' + draft['id']).status_code, 404)

    def test_cookies_do_not_count_and_removing_the_link_hides_the_card(self):
        self.assertEqual(self.ask(client=self.owner).status_code, 403)  # la sesión es de la dueña; el token, no
        self.assertEqual(self.owner.get('/api/colmena/preview', params={'url': self.url}).status_code, 401)
        self.access(); self.assertEqual(self.ask().status_code, 200)
        self.other.delete('/api/me/identities/' + self.other.get('/api/me/identities').json()['identities'][0]['id'])
        self.assertEqual(self.ask().status_code, 401)

    def test_only_preview_tokens_open_it(self):
        self.access()
        for name, changes in {'de entrar': {'uso': None, 'nonce': 'n', 'ws': 'taller'}, 'otro uso': {'uso': 'otro'}, 'de membresía': {'uso': 'membresia', 'active': True}, 'sin espacio': {'ws': None}, 'espacio raro': {'ws': ['taller']}, 'vencido': {'exp': int(time.time()) - 60}, 'otra audiencia': {'aud': 'x'},
                              'otro emisor': {'iss': 'https://otro.example/oidc'}, 'no es persona': {'sub': '7'}}.items():
            with self.subTest(name): self.assertEqual((self.ask(**changes).status_code), 401)
        for token in ('hola', self.issuer.sign(self.issuer.claims(uso='vista'), algorithm='none'), self.owner.post('/api/tokens', json={}).json()['token']):
            self.assertEqual(self.ask(token=token).status_code, 401)

    def test_limits_go_by_person_and_by_failed_address(self):
        self.access()
        # Reloj quieto: en una máquina ocupada estos pedidos tardan más que la ventana de un minuto.
        frozen = patch('portal.auth.time', SimpleNamespace(time=lambda now=time.time(): now)); frozen.start(); self.addCleanup(frozen.stop)
        for _ in range(120): self.assertEqual(self.ask().status_code, 200)
        self.assertEqual(self.ask().status_code, 429)
        self.assertEqual(self.ask(sub='persona:99').status_code, 401)  # la misma dirección sigue sirviendo a los demás
        for _ in range(30): self.assertEqual(self.ask(token='hola').status_code, 401)
        self.assertEqual(self.ask(token='hola').status_code, 429)

    def minute(self): colmena.signing_keys(self.issuer.url)._last_successful_fetch -= 60

    def test_an_unknown_key_downloads_the_keys_once_a_minute(self):
        self.access(); self.assertEqual(self.ask().status_code, 200)
        before = self.issuer.keys_asked
        strange = lambda n: self.issuer.sign(self.issuer.claims(uso='vista'), kid=f'raro-{n}')
        self.assertEqual([self.ask(token=strange(n)).status_code for n in range(10)], [401] * 10)
        self.assertEqual(self.issuer.keys_asked - before, 0)  # se acaban de bajar
        self.assertEqual(self.ask().status_code, 200)  # las conocidas siguen sirviendo
        self.minute()
        self.ask(token=strange(10)); self.ask(token=strange(11))
        self.assertEqual(self.issuer.keys_asked - before, 1)

    def test_a_new_key_is_picked_up_after_a_minute(self):
        self.access(); self.assertEqual(self.ask().status_code, 200)
        old = self.issuer.key; self.addCleanup(lambda: (setattr(self.issuer, 'key', old), setattr(self.issuer, 'kid', 'k1')))
        self.issuer.key, self.issuer.kid = self.issuer.stranger, 'k2'; self.minute()
        self.assertEqual(self.ask(token=self.issuer.sign(self.issuer.claims(uso='vista'), kid='k2')).status_code, 200)

    def test_a_retired_key_stops_working_when_the_keys_are_downloaded_again(self):
        self.access(); self.assertEqual(self.ask().status_code, 200)
        old_token = self.issuer.sign(self.issuer.claims(uso='vista'))
        self.assertEqual(self.ask(token=old_token).status_code, 200)
        old = self.issuer.key; self.addCleanup(lambda: (setattr(self.issuer, 'key', old), setattr(self.issuer, 'kid', 'k1')))
        self.issuer.key, self.issuer.kid = self.issuer.stranger, 'k2'
        colmena.signing_keys(self.issuer.url).jwk_set_cache.put(None); self.minute()  # venció el JWKS guardado
        self.assertEqual(self.ask(token=old_token).status_code, 401)

    def test_an_unreachable_issuer_is_not_an_invalid_token(self):
        colmena.signing_keys.cache_clear(); self.issuer.down = True
        for _ in range(31): self.assertEqual(self.ask().status_code, 503)


if __name__ == '__main__': unittest.main()
