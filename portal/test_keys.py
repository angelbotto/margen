"""Llaves limitadas: qué pueden, todo lo que no pueden, cuándo dejan de servir y quién queda anotado."""
from contextlib import closing
import json
import logging
import os
import re
import sqlite3
import time
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.requests import HTTPConnection
from portal import keys
from portal.context import Ctx
from portal.core import digest
from portal.observability import access_log
from portal import test_app
from portal.test_app import HTML, ORIGIN

READS = {('GET', '/api/session'), ('GET', '/api/artifacts'), ('GET', '/api/artifacts/{aid}'), ('GET', '/api/artifacts/{aid}/render'),
         ('GET', '/api/artifacts/{aid}/review'), ('GET', '/api/inbox'), ('GET', '/api/notifications')}
ALLOWED = {'read': READS, 'review': READS | {('POST', '/api/artifacts/{aid}/review'), ('POST', '/api/notifications/read'), ('POST', '/api/artifacts/{aid}/seen')}}
ALLOWED['manage'] = ALLOWED['review'] | {('PUT', '/api/artifacts/{aid}/access'), ('GET', '/api/creator/audience')}


def all_routes(app):
    """Cada (método, ruta) que el portal atiende, sin lista escrita a mano."""
    found = set()

    def walk(routes):
        for r in routes:
            inner = getattr(getattr(r, 'original_router', None), 'routes', None) or getattr(r, 'routes', None)
            if getattr(r, 'methods', None): found.update((m, r.path) for m in r.methods if m != 'HEAD')
            elif inner: walk(inner)
    walk(app.routes)
    return found


class LimitedKeyTests(unittest.TestCase):
    setUpPortal, client, access, event = (getattr(test_app.PortalTests, n) for n in ('setUp', 'client', 'access', 'event'))

    def setUp(self):
        self.setUpPortal()
        made = self.owner.post('/api/tokens', json={'label': 'Herdr', 'access': 'review'})
        self.assertEqual(made.status_code, 200, made.text)
        self.made = made.json(); self.herdr = self.bearer(self.made['token'])
        self.reader = self.bearer(self.owner.post('/api/tokens', json={'label': 'Herdr · Mac mini', 'access': 'read'}).json()['token'])
        self.full = self.bearer(self.owner.post('/api/tokens', json={'label': 'Claude'}).json()['token'])

    def manager(self): return self.bearer(self.owner.post('/api/tokens', json={'label': 'Cuadros', 'access': 'manage'}).json()['token'])

    def tearDown(self): self.tmp.cleanup()

    def bearer(self, token): return TestClient(self.app, base_url=ORIGIN, headers={'Authorization': 'Bearer ' + token})

    def dump(self):
        with closing(sqlite3.connect(self.store.root / 'bottifact.sqlite3')) as db: return list(db.iterdump())

    def events(self): return self.owner.get(self.path + '/review').json()['snapshot']['events']

    def test_every_other_route_is_forbidden_and_changes_nothing(self):
        routes = all_routes(self.app); self.assertGreater(len(routes), 100); self.assertLessEqual(ALLOWED['manage'], routes); manager = self.manager()
        before = self.dump()
        for access, key in [('review', self.herdr), ('read', self.reader), ('manage', manager)]:
            for method, path in sorted(routes - ALLOWED[access]):
                real = re.sub(r'\{[^}]+\}', 'x', path.replace('{aid}', self.a['id']))
                with self.subTest(access=access, method=method, path=path):
                    r = key.request(method, real, json={'title': 'No', 'html': HTML, 'visibility': 'public', 'access': 'review'}, follow_redirects=False)
                    self.assertEqual((r.status_code, r.json()['detail']), (403, 'Esta llave no tiene permiso para eso.'))
        self.assertEqual(self.dump(), before)

    def test_forbidden_by_name(self):
        """Las que más importan, una por una y con un pedido que con una llave completa sí funciona."""
        p = self.path
        cases = {'publicar uno nuevo': ('POST', '/api/artifacts', {'title': 'No', 'html': HTML.replace('informe-prueba', 'otro')}),
                 'publicar una versión': ('POST', p + '/versions', {'title': 'No', 'html': HTML + '<p>No</p>'}),
                 'cambiar el título': ('PATCH', p, {'title': 'No', 'space': 'Personal'}),
                 'cambiar quién lo ve': ('PUT', p + '/access', {'visibility': 'public', 'grants': [], 'comments': 'readers', 'guests': True}),
                 'archivarlo': ('PATCH', p + '/organization', {'archived': True})}
        for name, (method, path, body) in cases.items():
            with self.subTest(name):
                before = self.dump(); self.assertEqual(self.herdr.request(method, path, json=body).status_code, 403); self.assertEqual(self.dump(), before)
                self.assertEqual(self.full.request(method, path, json=body).status_code, 200)
        for name, (method, path) in {'crear llaves': ('POST', '/api/tokens'), 'ver llaves': ('GET', '/api/tokens'), 'quitar llaves': ('DELETE', '/api/tokens/' + digest(self.made['token'])),
                                     'un conector': ('POST', '/api/creator/connectors'), 'administración': ('GET', '/api/admin/people')}.items():
            with self.subTest(name): self.assertEqual(self.herdr.request(method, path, json={'label': 'x', 'access': 'review'}).status_code, 403)

    def test_the_manage_key_only_adds_access(self):
        """Las mismas prohibiciones que `review`, por nombre; cambiar quién lo ve se prueba en test_audience.py."""
        key, p = self.manager(), self.path
        for name, (method, path) in {'publicar uno nuevo': ('POST', '/api/artifacts'), 'publicar una versión': ('POST', p + '/versions'), 'liberar una versión': ('POST', p + '/release'),
                                     'cambiar el título': ('PATCH', p), 'archivarlo': ('PATCH', p + '/organization'), 'editarlo': ('GET', p + '/editor'), 'crear llaves': ('POST', '/api/tokens'),
                                     'ver llaves': ('GET', '/api/tokens'), 'quitar llaves': ('DELETE', '/api/tokens/' + digest(self.made['token'])), 'un conector': ('POST', '/api/creator/connectors'),
                                     'administración': ('GET', '/api/admin/people'), 'lecturas de todos': ('GET', '/api/admin/readership'), 'su privacidad': ('PUT', '/api/me/privacy'),
                                     'apagar la medición': ('PUT', '/api/creator/analytics'), 'abrir una vista': ('PUT', '/api/context/views/x/access'), 'otra forma de cambiar el acceso': ('PATCH', p + '/access'),
                                     'leer el acceso': ('GET', p + '/access')}.items():
            with self.subTest(name):
                before = self.dump(); self.assertEqual(key.request(method, path, json={'label': 'x', 'access': 'manage', 'title': 'No', 'space': 'No', 'html': HTML, 'visibility': 'public'}).status_code, 403); self.assertEqual(self.dump(), before)

    def test_path_tricks_do_not_open_the_gate(self):
        for method, path in [('GET', '/api/artifacts/'), ('GET', '//api/session'), ('GET', self.path + '/review/../source'), ('GET', self.path + '%2Fsource'),
                             ('HEAD', '/api/session'), ('OPTIONS', self.path + '/review'), ('GET', self.path + '/review%0a'), ('PUT', self.path + '/review'), ('GET', '/static/style.css')]:
            with self.subTest(method=method, path=path): self.assertIn(self.herdr.request(method, path, follow_redirects=False).status_code, (403, 404, 405))
        # Una sesión web en la misma petición no le presta sus permisos a la llave.
        mixed = self.client('owner@example.com', 'Propietaria'); mixed.headers['Authorization'] = 'Bearer ' + self.made['token']
        self.assertEqual(mixed.put(self.path + '/access', json={'visibility': 'public'}).status_code, 403)
        self.assertEqual(mixed.get('/api/tokens').status_code, 403)

    def test_what_it_can_do(self):
        u = self.herdr.get('/api/session').json()
        self.assertEqual((u['user']['access'], u['user']['expires'], u['user']['admin']), ('review', self.made['expires'], False))
        self.assertLess(abs(u['server_time'] - time.time() * 1000), 5000)
        self.assertEqual([a['id'] for a in self.herdr.get('/api/artifacts?view=mine').json()['artifacts']], [self.a['id']])
        for path in ['', '/render', '/review']: self.assertEqual(self.herdr.get(self.path + path).status_code, 200)
        self.assertEqual(self.herdr.post(self.path + '/review', json=self.event()).status_code, 200)
        self.assertEqual(self.herdr.post(self.path + '/review', json=self.event(id='reply-1', kind='reply', thread='test-event-1')).status_code, 200)
        self.assertEqual(self.herdr.post(self.path + '/review', json=self.event(id='resolve-1', kind='resolve', thread='test-event-1', resolved=True)).status_code, 200)
        for path in ['/api/inbox', '/api/notifications']: self.assertEqual(self.herdr.get(path).status_code, 200)
        self.assertEqual(self.herdr.post(self.path + '/seen', json={}).status_code, 200)
        self.assertEqual(self.herdr.post('/api/notifications/read', json={}).status_code, self.full.post('/api/notifications/read', json={}).status_code)

    def test_comment_kinds_and_private_notes(self):
        self.owner.post(self.path + '/review', json=self.event())
        self.owner.post(self.path + '/review', json=self.event(id='note-1', entry_type='note'))
        for body in [self.event(id='e1', kind='edit', thread='test-event-1'), self.event(id='d1', kind='delete', thread='test-event-1'),
                     self.event(id='a1', kind='assign', thread='test-event-1', assignee='x'), self.event(id='n2', entry_type='note'),
                     self.event(id='n3', kind='reply', thread='note-1'), self.event(id='n4', kind='resolve', thread='note-1', resolved=True)]:
            with self.subTest(body['id']): self.assertEqual(self.herdr.post(self.path + '/review', json=body).status_code, 403)
        self.assertEqual(len(self.events()), 2)
        self.assertEqual([e['id'] for e in self.herdr.get(self.path + '/review').json()['snapshot']['events']], ['test-event-1'])
        self.assertEqual([i['thread']['thread'] for i in self.herdr.get('/api/inbox').json()['items']], ['test-event-1'])
        for path in ['', '/render']: self.assertNotIn('note-1', self.herdr.get(self.path + path).text)
        self.assertEqual(len(self.owner.get('/api/inbox').json()['items']), 2); self.assertEqual(len(self.full.get('/api/inbox').json()['items']), 2)

    def test_it_does_not_inherit_administration(self):
        private = self.other.post('/api/artifacts', json={'title': 'Ajeno', 'html': HTML.replace('informe-prueba', 'ajeno')}).json()
        with patch.dict(os.environ, {'BOTTIFACT_ADMIN_EMAILS': 'owner@example.com'}):
            self.assertEqual(self.owner.get('/api/artifacts/' + private['id']).status_code, 200)
            self.assertEqual(self.full.get('/api/artifacts/' + private['id']).status_code, 200)
            for path in ['', '/review', '/render']: self.assertEqual(self.herdr.get('/api/artifacts/' + private['id'] + path).status_code, 404)
            self.assertNotIn(private['id'], self.herdr.get('/api/artifacts?view=all').text)
            self.assertNotIn(private['id'], self.herdr.get('/api/inbox').text)
            self.assertFalse(self.herdr.get('/api/session').json()['user']['admin'])

    def test_expiry_and_revocation(self):
        with patch('portal.keys.time.time', return_value=self.made['expires'] - 1): self.assertEqual(self.herdr.get('/api/session').status_code, 200)
        with patch('portal.keys.time.time', return_value=self.made['expires']):
            r = self.herdr.get('/api/session'); self.assertEqual((r.status_code, r.json()['detail']), (401, 'La llave venció.'))
            self.assertEqual(self.herdr.post(self.path + '/review', json=self.event()).status_code, 401)
            self.assertEqual(self.herdr.get('/login').status_code, 401)
        listed = self.owner.get('/api/tokens').json()['tokens']
        mine = next(t for t in listed if t['label'] == 'Herdr'); self.assertEqual((mine['access'], mine['expires']), ('review', self.made['expires']))
        self.other.delete('/api/tokens/' + mine['hash']); self.assertEqual(self.herdr.get('/api/session').status_code, 200)
        self.assertEqual(self.owner.delete('/api/tokens/' + mine['hash']).status_code, 200)
        self.assertEqual(self.herdr.get('/api/session').status_code, 401)
        self.assertEqual(self.full.get('/api/session').status_code, 200)

    def test_creation_needs_the_web_session_and_valid_limits(self):
        for body in [{'access': 'todo'}, {'access': None}, {'access': ['review']}, {'access': {'a': 1}}, {'access': 1}, {'access': 'review', 'days': 0}, {'access': 'review', 'days': 366}, {'access': 'review', 'days': '90'}, {'access': 'review', 'days': True}]:
            with self.subTest(body=body): self.assertEqual(self.owner.post('/api/tokens', json={'label': 'x', **body}).status_code, 422)
        self.assertEqual(self.full.post('/api/tokens', json={'label': 'x', 'access': 'review'}).status_code, 403)
        self.assertEqual(self.owner.post('/api/tokens', headers={'Origin': 'https://evil.test'}, json={'access': 'review'}).status_code, 403)
        for _ in range(47): self.assertEqual(self.store.token(self.herdr.get('/api/session').json()['user']['id'])[:3], 'bf_')
        self.assertEqual(self.owner.post('/api/tokens', json={'label': 'x', 'access': 'review'}).status_code, 409)
        self.assertEqual(self.owner.post('/api/tokens', json={'label': 'x'}).status_code, 409)

    def test_unknown_access_in_the_database_opens_nothing(self):
        with self.store.db() as db: db.execute("UPDATE limited_keys SET access='futuro'")
        self.assertEqual(self.reader.get('/api/session').status_code, 403)
        self.assertEqual(self.herdr.get('/api/session').status_code, 403)

    def test_every_comment_records_its_key(self):
        self.access()
        writers = {'web': self.owner, 'herdr': self.herdr, 'agent': self.full, 'other': self.other}
        for name, who in writers.items(): self.assertEqual(who.post(self.path + '/review', json=self.event(id=name)).status_code, 200)
        saved = {e['id']: e for e in self.events()}
        self.assertTrue(all('key' in e for e in saved.values()))
        self.assertIsNone(saved['web']['key']); self.assertIsNone(saved['other']['key'])
        for name, who in [('herdr', self.herdr), ('agent', self.full), ('web', self.owner)]: self.assertEqual(saved[name]['key'], who.get('/api/session').json()['user']['key'])
        self.assertNotEqual(saved['herdr']['key'], saved['agent']['key'])
        self.assertEqual((saved['herdr'].get('agent'), saved['herdr']['via']), (None, 'Herdr')); self.assertEqual((saved['agent']['agent'], saved['agent'].get('via')), ('Claude', None))
        # El identificador no sirve para entrar ni para revocar.
        self.assertNotIn(saved['herdr']['key'], digest(self.made['token'])); self.assertEqual(self.bearer(saved['herdr']['key']).get('/api/session').status_code, 401)

    def test_the_writer_cannot_choose_the_key(self):
        for who in (self.owner, self.full, self.herdr):
            for value in (None, 'x', self.herdr.get('/api/session').json()['user']['key']):
                self.assertEqual(who.post(self.path + '/review', json=self.event(id='forged', key=value)).status_code, 422)
        r = self.full.post(self.path + '/review', json=self.event(id='forged-2', via='Herdr', agent='', actor='x', verified=False)); self.assertEqual(r.status_code, 200)
        e = self.events()[0]; self.assertEqual((e['key'], e['agent'], e.get('via')), (self.full.get('/api/session').json()['user']['key'], 'Claude', None))

    def test_comments_from_before_stay_without_key(self):
        """Lo ya escrito no se reescribe: «sin dato» no es lo mismo que «entró por la web»."""
        self.owner.post(self.path + '/review', json=self.event())
        with self.store.db() as db:
            row = db.execute('SELECT id,event FROM events').fetchone(); e = json.loads(row['event']); del e['key']
            db.execute('UPDATE events SET event=? WHERE id=?', (json.dumps(e), row['id']))
        self.assertNotIn('key', self.events()[0])

    def test_admin_still_sees_every_connection(self):
        with patch.dict(os.environ, {'BOTTIFACT_ADMIN_EMAILS': 'owner@example.com'}):
            r = self.owner.get('/api/admin/agents').json()
            self.assertEqual((r['counts']['tokens'], sorted(c['label'] for c in r['connections'])), (3, ['Claude', 'Herdr', 'Herdr · Mac mini']))
            uid = self.owner.get('/api/session').json()['user']['id']
            self.assertEqual(self.owner.get('/api/admin/people/' + uid).json()['token_count'], 3)
            self.assertEqual(self.owner.get('/api/admin/people?kind=agents').json()['total'], 1)

    def test_private_notes_belong_to_their_author(self):
        self.access()
        self.assertEqual(self.owner.post(self.path + '/review', json=self.event(id='mine', entry_type='note')).status_code, 200)
        self.assertEqual(self.other.post(self.path + '/review', json=self.event(id='theirs', entry_type='note')).status_code, 200)
        before = self.dump()
        for n, (who, thread, expected) in enumerate([(self.herdr, 'mine', 403), (self.herdr, 'theirs', 404), (self.reader, 'mine', 403), (self.full, 'theirs', 404), (self.owner, 'theirs', 404), (self.other, 'mine', 404)]):
            for m, pad in enumerate(['%s', ' %s', '%s ', '\t%s', '%s\n', '\u00a0%s', '\u2003%s\u3000']):
                for kind, more in [('reply', {}), ('resolve', {'resolved': True}), ('delete', {}), ('edit', {}), ('assign', {'assignee': 'x'})]:
                    with self.subTest(n=n, pad=pad, kind=kind):
                        r = who.post(self.path + '/review', json=self.event(id=f'{kind}-{n}-{m}', kind=kind, thread=pad % thread, **more), headers={'CF-Connecting-IP': f'{n}.{m}'})
                        self.assertEqual(r.status_code, expected, r.text)
        self.assertEqual(self.dump(), before)
        self.owner.post(self.path + '/review', json=self.event()); self.assertEqual(self.herdr.post(self.path + '/review', json=self.event(id='ok', kind='reply', thread=' test-event-1 ')).status_code, 200)
        self.assertEqual(self.events()[-1]['thread'], 'test-event-1')

    def test_the_read_key_reads_and_never_writes(self):
        self.owner.post(self.path + '/review', json=self.event())
        for path in ['/api/session', '/api/artifacts', self.path, self.path + '/render', self.path + '/review', '/api/inbox', '/api/notifications']: self.assertEqual(self.reader.get(path).status_code, 200, path)
        self.assertEqual(self.reader.get('/api/session').json()['user']['access'], 'read')
        before = self.dump()
        for body in [self.event(id='r1'), self.event(id='r2', kind='reply', thread='test-event-1'), self.event(id='r3', kind='resolve', thread='test-event-1', resolved=True)]: self.assertEqual(self.reader.post(self.path + '/review', json=body).status_code, 403)
        for path in ['/api/notifications/read', self.path + '/seen']: self.assertEqual(self.reader.post(path, json={}).status_code, 403)
        self.assertEqual(self.dump(), before)

    def test_who_checks_the_key_without_the_middleware(self):
        ctx = Ctx.__new__(Ctx); ctx.store = self.store

        def ask(key, kind, path, method=None):
            scope = {'type': kind, 'path': path, 'headers': [(b'authorization', key.headers['authorization'].encode())], 'query_string': b'', **({'method': method} if method else {})}
            return ctx.who(HTTPConnection(scope))
        self.assertEqual(ask(self.herdr, 'http', '/api/session', 'GET')['access'], 'review')
        for key in (self.herdr, self.reader):
            for args in [('http', '/api/tokens', 'GET'), ('http', self.path, 'PATCH'), ('websocket', '/api/session'), ('websocket', '/ws')]:
                with self.subTest(args=args), self.assertRaises(HTTPException) as e: ask(key, *args)
                self.assertEqual(e.exception.status_code, 403)
        self.assertTrue(ask(self.full, 'websocket', '/ws')['agent'])

    def test_expired_keys_do_not_use_up_the_limit(self):
        uid = self.owner.get('/api/session').json()['user']['id']
        for _ in range(47): self.store.token(uid)
        self.assertEqual(self.owner.post('/api/tokens', json={'access': 'read'}).status_code, 409)
        with self.store.db() as db: db.execute('UPDATE limited_keys SET expires=1')
        for body in [{'access': 'read'}, {}]: self.assertEqual(self.owner.post('/api/tokens', json=body).status_code, 200)
        self.assertEqual(self.owner.post('/api/tokens', json={'access': 'read'}).status_code, 409)

    def test_limited_keys_do_not_receive_collaborators(self):
        self.access(); self.other.post(self.path + '/review', json=self.event())
        with self.store.db() as db: db.execute('INSERT INTO domain_grants VALUES(?,?,?)', (self.a['id'], 'example.org', 'viewer'))
        for path in ('', '/review'): self.assertIn('other@example.com', self.full.get(self.path + path).text)
        self.assertIn('example.org', self.full.get(self.path).text)
        for key in (self.herdr, self.reader):
            for path in [self.path, self.path + '/review', '/api/artifacts', '/api/inbox', '/api/notifications']:
                r = key.get(path); self.assertEqual(r.status_code, 200)
                for private in ('other@example.com', 'example.org'): self.assertNotIn(private, r.text, path)

    def test_refusals_leave_a_trace_without_the_key(self):
        handler = logging.NullHandler(); lines = []; handler.emit = lambda r: lines.append(json.loads(r.getMessage())); handler.handle = handler.emit
        level = access_log.level; access_log.addHandler(handler); access_log.setLevel(logging.INFO)
        try:
            self.herdr.put(self.path + '/access', json={}); self.reader.post(self.path + '/review', json=self.event())
            with patch('portal.keys.time.time', return_value=self.made['expires']): self.herdr.get('/api/session')
        finally: access_log.removeHandler(handler); access_log.setLevel(level)
        self.assertEqual([(x['method'], x['denied'], x['status']) for x in lines], [('PUT', '/api/artifacts/{aid}/access', 403), ('POST', '/api/artifacts/{aid}/review', 403), ('GET', '/api/session', 401)])
        self.assertEqual(lines[0]['key'], self.herdr.get('/api/session').json()['user']['key'])
        for secret in (self.made['token'], digest(self.made['token']), self.a['id']): self.assertNotIn(secret, str(lines))


if __name__ == '__main__': unittest.main()
