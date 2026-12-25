"""Avisos a un canal: sólo el espacio elegido, sin el comentario, sin repetir y sin dejar ver la dirección."""
import io
import json
import logging
import os
import socket
import ssl
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from portal import channel_hooks, test_app
from portal.app import create_app
from portal.test_app import HTML, ORIGIN

SECRET = 'S3creto-del-canal_0123456789wxyz'
URL = 'https://colmena.example/api/hooks/canal-1/' + SECRET
OK = ('ok', '')


def address(value): return [(socket.AF_INET6 if ':' in value else socket.AF_INET, socket.SOCK_STREAM, 6, '', (value, 443))]


PUBLIC = address('93.184.216.34')


class HookCase(unittest.TestCase):
    client, event, access = (getattr(test_app.PortalTests, n) for n in ('client', 'event', 'access'))
    setUpPortal = test_app.PortalTests.setUp

    def setUp(self):
        for p in (patch.dict(os.environ, {'BOTTIFACT_COLMENA_ISSUER': 'https://colmena.example/oidc', 'BOTTIFACT_COLMENA_CLIENT': 'margen-prueba'}),
                  patch('portal.channel_hooks.socket.getaddrinfo', return_value=PUBLIC)):
            p.start(); self.addCleanup(p.stop)
        self.setUpPortal(); self.addCleanup(self.tmp.cleanup)
        self.sent = []

    def hook(self, space='Personal', url=URL, client=None):
        response = (client or self.owner).post('/api/me/channel-hooks', json={'space': space, 'url': url})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()['hook']

    def publish(self, title, space='Personal', client=None, **more):
        response = (client or self.owner).post('/api/artifacts', json={'title': title, 'space': space, 'html': HTML.replace('informe-prueba', 'doc-' + str(len(title))), **more})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def deliver(self, *answers):
        answers = list(answers)

        def send(url, text, key):
            self.sent.append((url, text, key))
            return answers.pop(0) if answers else OK
        channel_hooks.deliver(self.store, ORIGIN, send)
        return [text for _, text, _ in self.sent]

    def later(self, seconds):
        with self.store.db() as db: db.execute('UPDATE channel_deliveries SET next_at=next_at-?', (seconds,))

    def state(self): return self.owner.get('/api/me/channel-hooks').json()['hooks'][0]

    def queue(self):
        with self.store.db(read=True) as db: return [r['state'] for r in db.execute('SELECT state FROM channel_deliveries ORDER BY rowid')]


class QueueTests(HookCase):
    def test_only_the_chosen_space_of_its_owner(self):
        self.publish('Del cliente', 'Cliente A'); self.publish('Ajeno', 'Cliente A', self.other); self.publish('Otro cliente', 'Cliente B')
        self.hook('Cliente A')
        self.assertEqual(self.deliver(), [])  # lo anterior al aviso no se cuenta
        mine = self.publish('Plan A', 'Cliente A')
        self.publish('Plan B', 'Cliente B'); self.publish('Plan personal'); self.publish('Plan de otra', 'Cliente A', self.other)
        self.assertEqual(self.deliver(), ['Versión nueva publicada: «Plan A»\n' + ORIGIN + '/a/' + mine['id']])
        # Cambió de espacio entre encolar y enviar: ya no pertenece a ese canal.
        again = self.owner.post('/api/artifacts/' + mine['id'] + '/versions', json={'title': 'Plan A', 'space': 'Cliente A', 'html': HTML.replace('informe-prueba', 'doc-6') + '<p>2</p>'})
        self.assertEqual(again.status_code, 200, again.text); self.assertEqual(self.queue(), ['sent', 'pending'])
        self.owner.patch('/api/artifacts/' + mine['id'], json={'title': 'Plan A', 'space': 'Cliente B'})
        self.assertEqual(len(self.deliver()), 1); self.assertEqual(self.queue(), ['sent'])

    def test_drafts_repeats_and_old_versions_do_not_announce(self):
        self.hook()
        self.publish('Borrador', mode='draft')
        self.assertEqual(self.deliver(), [])
        first = self.a['version']
        change = {'title': 'Informe privado', 'html': HTML + '<p>Dos</p>'}
        second = self.owner.post(self.path + '/versions', json={**change, 'mode': 'draft'}).json()['version']
        self.assertEqual(self.deliver(), [])
        for _ in range(2): self.assertEqual(self.owner.post(self.path + '/release', json={'version': second, 'expected_current': first}).status_code, 200)
        self.assertEqual(len(self.deliver()), 1)
        self.owner.post(self.path + '/versions', json=change)  # el mismo contenido no es otra versión
        self.assertEqual(self.owner.post(self.path + '/release', json={'version': first, 'expected_current': second}).status_code, 200)
        self.assertEqual(len(self.deliver()), 1)

    def test_comments_of_others_without_their_text(self):
        self.access(); self.hook()
        say = lambda client, **kw: self.assertEqual(client.post(self.path + '/review', json=self.event(**kw)).status_code, 200)
        say(self.owner, id='propio')
        say(self.other, id='ajeno', text='Dato confidencial')
        say(self.other, id='nota', text='Nota secreta', entry_type='note')
        say(self.other, id='respuesta-nota', kind='reply', thread='nota', text='Más secreto')
        say(self.other, id='respuesta', kind='reply', thread='propio', text='Otra cosa confidencial')
        say(self.other, id='edicion', kind='edit', thread='ajeno', text='Editado')
        self.assertEqual(self.deliver(), [f'Comentario nuevo en «Informe privado»\n{ORIGIN}/a/{self.a["id"]}?thread=ajeno', f'Respuesta nueva en «Informe privado»\n{ORIGIN}/a/{self.a["id"]}?thread=propio'])

    def test_comments_on_a_draft_stay_quiet(self):
        self.access(grants=[{'email': 'other@example.com', 'role': 'editor'}]); self.hook()
        draft = self.owner.post(self.path + '/versions', json={'title': 'Informe privado', 'html': HTML + '<p>Dos</p>', 'mode': 'draft'}).json()['version']
        self.assertEqual(self.other.post(self.path + '/review', json=self.event(version=draft)).status_code, 200)
        self.assertEqual(self.deliver(), [])

    def test_title_cannot_open_links_or_mentions(self):
        self.hook(); self.publish('Plan <!channel>\n<https://evil.test|clic>')
        self.assertEqual(self.deliver()[0].split('\n')[0], 'Versión nueva publicada: «Plan ‹!channel› ‹https://evil.test|clic›»')

    def test_retry_waits_and_does_not_repeat(self):
        self.hook(); self.publish('Uno'); self.publish('Cuatro')
        down = ('retry', 'Colmena respondió con un error (503).')
        self.deliver(down)
        self.assertEqual(len(self.sent), 1, 'con el servidor caído, el segundo también espera')
        self.assertEqual(self.state()['error'], down[1])
        self.deliver(); self.assertEqual(len(self.sent), 1)
        self.later(60); self.deliver(); self.deliver()
        self.assertEqual([t.split('\n')[0][-5:] for _, t, _ in self.sent], ['«Uno»', '«Uno»', 'atro»'])
        self.assertEqual(self.sent[0][2], self.sent[1][2])
        self.assertEqual((self.queue(), self.state()['error']), (['sent', 'sent'], '')); self.assertIsNotNone(self.state()['last_sent'])

    def test_it_gives_up_after_six_tries(self):
        self.hook(); self.publish('Uno')
        for _ in range(8): self.deliver(('retry', 'x')); self.later(30000)
        self.assertEqual((len(self.sent), self.queue()), (6, ['failed']))

    def test_a_broken_channel_does_not_hold_the_others(self):
        self.publish('Base', 'B')
        self.hook(); self.hook('B', URL.replace('canal-1', 'canal-2'))
        self.publish('Uno'); self.publish('Bueno', 'B')
        self.deliver(('retry', 'x'))
        self.assertEqual([u.split('/')[-2] for u, _, _ in self.sent], ['canal-1', 'canal-2'])

    def test_a_restart_in_the_middle_never_sends_twice(self):
        self.hook(); self.publish('Uno'); self.publish('Cuatro')

        def dies(url, text, key):
            self.sent.append(text); raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt): channel_hooks.deliver(self.store, ORIGIN, dies)
        self.assertEqual(self.queue(), ['sending', 'pending'])
        channel_hooks.recover(self.store); self.assertIn('reinicio', self.state()['error'])
        channel_hooks.deliver(self.store, ORIGIN, lambda *a: self.sent.append(a[1]) or OK); channel_hooks.recover(self.store); channel_hooks.deliver(self.store, ORIGIN, lambda *a: self.sent.append(a[1]) or OK)
        self.assertEqual(len(self.sent), 2); self.assertEqual(self.queue(), ['failed', 'sent'])

    def test_an_unconfirmed_delivery_is_not_repeated(self):
        self.hook(); self.publish('Uno')
        self.deliver(('unknown', 'Colmena no confirmó.')); self.later(30000); self.deliver()
        self.assertEqual((len(self.sent), self.queue(), self.state()['error']), (1, ['failed'], 'Colmena no confirmó.'))

    def test_gone_pauses_until_the_person_resumes(self):
        made = self.hook(); self.publish('Uno'); self.publish('Cuatro')
        self.deliver(('gone', 'Colmena ya no reconoce esta dirección.'))
        self.assertEqual((self.state()['paused'], self.state()['error'], len(self.sent)), ('gone', 'Colmena ya no reconoce esta dirección.', 1))
        self.publish('Seis..'); self.later(30000); self.deliver(); self.assertEqual(len(self.sent), 1)
        path = '/api/me/channel-hooks/' + made['id']
        self.assertEqual(self.owner.patch(path, json={'paused': False}).json()['hook']['paused'], '')
        self.publish('Ocho....'); self.assertEqual(len(self.deliver()), 2)
        self.publish('Diez......'); self.owner.patch(path, json={'paused': True}); self.owner.patch(path, json={'paused': False})
        self.assertEqual(len(self.deliver()), 2, 'lo que esperaba al pausar no sale después')

    def test_a_queue_error_does_not_stop_publishing(self):
        self.hook()
        with self.store.db() as db: db.execute('DROP TABLE channel_deliveries')
        with patch('portal.channel_hooks.report') as report: self.publish('Uno')
        report.assert_called_once()

    def test_old_results_are_cleaned(self):
        self.hook(); self.publish('Uno'); self.deliver()
        with self.store.db() as db: db.execute('UPDATE channel_deliveries SET created=1')
        self.deliver(); self.assertEqual(self.queue(), [])

    def test_merging_accounts_moves_the_hook(self):
        self.publish('Suyo', 'Personal', self.other); self.hook(client=self.other)
        with patch.dict(os.environ, {'BOTTIFACT_OWNER_ALIASES': 'owner@example.com,other@example.com'}): create_app(self.tmp.name, origin=ORIGIN)
        self.assertEqual(self.state()['tail'], 'wxyz'); self.publish('Uno'); self.assertEqual(len(self.deliver()), 1)


class AccountTests(HookCase):
    def test_the_address_is_never_shown_again(self):
        output = io.StringIO(); handler = logging.StreamHandler(output); root = logging.getLogger(); level = root.level
        root.addHandler(handler); root.setLevel(logging.DEBUG)
        self.addCleanup(root.removeHandler, handler); self.addCleanup(root.setLevel, level)
        with redirect_stdout(output), redirect_stderr(output):
            made = self.hook(); path = '/api/me/channel-hooks/' + made['id']
            self.assertEqual((made['host'], made['tail']), ('colmena.example', 'wxyz'))
            answers = [json.dumps(made), self.owner.get('/api/me/channel-hooks').text, self.owner.post('/api/me/channel-hooks', json={'space': 'Personal', 'url': URL}).text,
                       self.owner.post('/api/me/channel-hooks', json={'space': 'Personal', 'url': URL + '/mal'}).text, self.owner.post('/api/me/channel-hooks', json={'space': 'No existe', 'url': URL}).text]
            with patch('portal.channel_hooks.socket.create_connection', side_effect=OSError(URL)):
                answers.append(self.owner.post(path + '/test', json={}).text)
                self.publish('Uno'); channel_hooks.deliver(self.store, ORIGIN)
            answers += [self.owner.get('/api/me/channel-hooks').text, self.owner.get('/api/session').text]
            self.assertEqual(self.queue(), ['pending'])
        for text in [*answers, output.getvalue()]:
            self.assertNotIn(SECRET, text); self.assertNotIn('canal-1', text)

    def test_only_its_owner_in_the_browser_can_touch_it(self):
        made = self.hook(); path = '/api/me/channel-hooks/' + made['id']
        self.assertEqual(self.other.get('/api/me/channel-hooks').json()['hooks'], [])
        for client, expected in ((self.other, 404), (self.guest, 401)):
            for method, target, body in (('POST', path + '/test', {}), ('PATCH', path, {'paused': True}), ('DELETE', path, {})):
                self.assertEqual(client.request(method, target, json=body).status_code, expected)
        token = self.owner.post('/api/tokens', json={}).json()['token']
        self.assertEqual(self.owner.get('/api/me/channel-hooks', headers={'Authorization': 'Bearer ' + token}).status_code, 403)
        self.assertEqual(self.owner.delete(path, headers={'Origin': 'https://evil.test'}).status_code, 403)
        self.publish('Uno'); self.assertEqual(self.owner.delete(path).status_code, 200)
        self.assertEqual((self.deliver(), self.queue()), ([], []))

    def test_addresses_that_are_refused(self):
        for url in ('http://colmena.example/api/hooks/a/' + SECRET, 'https://colmena.example:8443/api/hooks/a/' + SECRET, 'https://x@colmena.example/api/hooks/a/' + SECRET, 'https://colmena.example/otra/' + SECRET,
                    'https://colmena.example/api/hooks/a/corto', URL + '?x=1', URL + '#x', 'https://[::1]/api/hooks/a/' + SECRET, 'file:///api/hooks/a/' + SECRET, '', None, 7, ['x']):
            with self.subTest(url): self.assertEqual(self.owner.post('/api/me/channel-hooks', json={'space': 'Personal', 'url': url}).status_code, 422)
        for ip in ('127.0.0.1', '10.0.0.5', '192.168.1.9', '172.16.0.1', '169.254.169.254', '100.100.1.1', '0.0.0.0', '224.0.0.1', '::1', 'fd00::1', 'fe80::1', '::ffff:10.0.0.5', '2002:7f00:1::', '64:ff9b::a00:5'):
            with self.subTest(ip), patch('portal.channel_hooks.socket.getaddrinfo', return_value=PUBLIC + address(ip)), self.assertRaises(channel_hooks.NotPublic):
                channel_hooks.public_addresses('colmena.example')
        for problem in ({'return_value': address('10.0.0.5')}, {'side_effect': socket.gaierror}, {'side_effect': UnicodeError}):  # el último: https://a..b
            with patch('portal.channel_hooks.socket.getaddrinfo', **problem): self.assertEqual(self.owner.post('/api/me/channel-hooks', json={'space': 'Personal', 'url': URL}).status_code, 422)
        self.assertEqual(self.owner.get('/api/me/channel-hooks').json()['hooks'], [])

    def test_the_name_is_checked_again_when_sending(self):
        self.hook(); self.publish('Uno')
        with patch('portal.channel_hooks.socket.getaddrinfo', return_value=address('10.0.0.5')), patch('portal.channel_hooks.socket.create_connection') as connect:
            channel_hooks.deliver(self.store, ORIGIN)
        connect.assert_not_called(); self.assertIn('red interna', self.state()['error']); self.assertEqual(self.queue(), ['failed'])

    def test_try_it_and_its_limits(self):
        made = self.hook(); path = '/api/me/channel-hooks/' + made['id'] + '/test'
        with patch('portal.channel_hooks.post', return_value=OK) as post:
            self.assertTrue(self.owner.post(path, json={}).json()['ok'])
            self.assertEqual(post.call_args.args[1], 'Prueba de Margen: aquí llegarán los avisos del espacio «Personal».')
            post.return_value = ('gone', 'Ya no existe.')
            result = self.owner.post(path, json={}).json(); self.assertEqual((result['ok'], result['hook']['paused']), (False, 'gone'))
            for _ in range(8): self.owner.post(path, json={})
            self.assertEqual(self.owner.post(path, json={}).status_code, 429)
        for i in range(19): self.hook(url=URL.replace('canal-1', f'c{i}'))
        self.assertEqual(self.owner.post('/api/me/channel-hooks', json={'space': 'Personal', 'url': URL.replace('canal-1', 'c99')}).status_code, 409)


class Plain:
    """Hace de TLS sin cifrar: aquí se prueba la petición; la verificación del certificado es la de `ssl`."""
    def wrap_socket(self, raw, server_hostname, do_handshake_on_connect):
        self.name = server_hostname

        class Socket(socket.socket):
            def do_handshake(self): pass
        return Socket(fileno=raw.detach())


class NetworkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.got = []; cls.status = 200

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args): pass

            def do_POST(self):
                cls.got.append((self.path, dict(self.headers), json.loads(self.rfile.read(int(self.headers['content-length'])))))
                if cls.status == 'drip':
                    try:
                        while True: self.wfile.write(b'H'); self.wfile.flush(); time.sleep(.05)
                    except OSError: return
                if cls.status == 'hang up': return self.connection.close()
                self.send_response(cls.status)
                if cls.status == 302: self.send_header('Location', 'https://colmena.example/interno')
                self.send_header('Content-Length', '2'); self.end_headers(); self.wfile.write(b'ok')
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler); server.handle_error = lambda *a: None
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.server_close); cls.addClassCleanup(server.shutdown); cls.port = server.server_port

    def setUp(self):
        connect = socket.create_connection; self.dialed = []; self.context = Plain()

        def dial(target, timeout=None): self.dialed.append(target); return connect((target[0], self.port), timeout)
        for p in (patch('portal.channel_hooks.public_addresses', return_value=['127.0.0.1']), patch('portal.channel_hooks.http.client.HTTPSConnection.__init__', self.plain_init),
                  patch('portal.channel_hooks.socket.create_connection', side_effect=dial)):
            p.start(); self.addCleanup(p.stop)
        self.got.clear()

    @property
    def plain_init(self):
        import http.client
        context = self.context

        def init(connection, host, port, timeout, context_=None, **kw):
            http.client.HTTPConnection.__init__(connection, host, port, timeout=timeout); connection._context = context
        return init

    def post(self, status):
        type(self).status = status
        return channel_hooks.post(URL, 'Hola «ñ»', 'clave')

    def test_the_request_and_each_answer(self):
        self.assertEqual(self.post(200), OK)
        path, headers, body = self.got[0]
        self.assertEqual((path, body, headers['Host'], headers['Idempotency-Key'], headers['Content-Type']), ('/api/hooks/canal-1/' + SECRET, {'text': 'Hola «ñ»'}, 'colmena.example', 'clave', 'application/json'))
        self.assertEqual((self.dialed, self.context.name), ([('127.0.0.1', 443)], 'colmena.example'), 'va a la dirección revisada y exige el certificado del nombre')
        for status, expected in {404: 'gone', 410: 'gone', 429: 'retry', 500: 'retry', 503: 'retry', 302: 'refused', 400: 'refused', 'hang up': 'unknown'}.items():
            with self.subTest(status): self.assertEqual(self.post(status)[0], expected)
        self.assertEqual(len(self.got), 9, 'una sola petición por envío: ni redirecciones ni reintentos escondidos')

    def test_tls_checks_the_certificate_and_its_name(self):
        context = channel_hooks.tls()
        self.assertEqual((context.verify_mode, context.check_hostname), (ssl.CERT_REQUIRED, True))

    def test_a_server_that_never_finishes_is_cut(self):
        started = time.monotonic()
        with patch('portal.channel_hooks.DEADLINE', .5): self.assertEqual(self.post('drip')[0], 'unknown')
        self.assertLess(time.monotonic() - started, 5)

    def test_error_reports_do_not_carry_the_address(self):
        import sentry_sdk
        from portal import observability
        sent = []

        class Transport(sentry_sdk.transport.Transport):
            def capture_envelope(self, envelope): sent.append(envelope.serialize().decode())
        real = sentry_sdk.init
        with patch.dict(os.environ, {'MARGEN_SENTRY_DSN': 'https://k@errors.example/1'}), patch('sentry_sdk.init', side_effect=lambda **kw: real(**kw, transport=Transport)):
            observability.init('prueba')
            try:
                self.post(503); observability.report(ValueError('algo falló')); sentry_sdk.flush()
            finally: real()
        self.assertIn('ValueError', ''.join(sent)); self.assertNotIn(SECRET, ''.join(sent)); self.assertNotIn('sentry-trace', {k.lower() for k in self.got[0][1]})


if __name__ == '__main__': unittest.main()
