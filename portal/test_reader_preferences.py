"""Preferencias de lectura por cuenta: persistencia, validación, CSRF y alias."""
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from portal.app import COOKIE, create_app

ORIGIN = 'https://portal.test'
ACT = {'X-Margen-Reader-Action': '1'}


class ReaderPreferencesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = patch.dict('os.environ', {'BOTTIFACT_ADMIN_EMAILS': 'admin@example.com', 'BOTTIFACT_OWNER_ALIASES': ''})
        env.start()
        self.addCleanup(env.stop)
        self.app = create_app(self.tmp.name, origin=ORIGIN)
        self.store = self.app.state.store
        self.reader = self.client('reader@example.com')

    def client(self, email, app=None):
        user = self.store.user(email, email.split('@')[0])
        client = TestClient(app or self.app, base_url=ORIGIN, headers={'Origin': ORIGIN})
        client.cookies.set(COOKIE, self.store.session(user['id']))
        return client

    def put(self, client, value, headers=ACT):
        return client.put('/api/me/preferences', json={'preferences': value}, headers=headers)

    def test_only_saved_keys_persist_per_account_across_restarts(self):
        self.assertEqual(self.reader.get('/api/me/preferences').json(), {'preferences': {}})
        value = {'size': 'l', 'leading': 'loose', 'contrast': 'high', 'sound': False, 'favorites': ['sea']}
        self.assertEqual(self.put(self.reader, value).json()['preferences'], value)
        restarted = create_app(self.tmp.name, origin=ORIGIN)
        again = TestClient(restarted, base_url=ORIGIN, headers={'Origin': ORIGIN})
        again.cookies.set(COOKIE, self.reader.cookies.get(COOKIE))
        self.assertEqual(again.get('/api/me/preferences').json()['preferences'], value)
        self.assertEqual(self.client('other@example.com').get('/api/me/preferences').json()['preferences'], {})
        # PUT replaces the whole object: a key the reader reset disappears.
        self.put(self.reader, {'size': 'xl'})
        self.assertEqual(self.reader.get('/api/me/preferences').json()['preferences'], {'size': 'xl'})

    def test_rejects_unknown_keys_and_invalid_values(self):
        for value in ({'size': 'huge'}, {'measure': 3}, {'theme': '<x>'}, {'volume': 2}, {'sound': 'yes'},
                      {'favorites': ['ok'] * 41}, {'owner': 'x'}, {'contrast': True}):
            self.assertEqual(self.put(self.reader, value).status_code, 422, value)
        self.assertEqual(self.reader.put('/api/me/preferences', json={'size': 'l'}, headers=ACT).status_code, 422)
        self.assertEqual(self.reader.get('/api/me/preferences').json()['preferences'], {})

    def test_requires_verified_browser_session_origin_and_header(self):
        anonymous = TestClient(self.app, base_url=ORIGIN, headers={'Origin': ORIGIN})
        self.assertEqual(anonymous.get('/api/me/preferences').status_code, 401)
        self.assertEqual(self.put(anonymous, {'size': 'l'}).status_code, 401)
        self.assertEqual(self.put(self.reader, {'size': 'l'}, headers={}).status_code, 403)
        forged = TestClient(self.app, base_url=ORIGIN, headers={'Origin': 'null'})
        forged.cookies.set(COOKIE, self.reader.cookies.get(COOKIE))
        self.assertEqual(self.put(forged, {'size': 'l'}).status_code, 403)
        token = self.reader.post('/api/tokens', json={'label': 'Agente'}).json()['token']
        agent = TestClient(self.app, base_url=ORIGIN)
        self.assertEqual(self.put(agent, {'size': 'l'}, headers={**ACT, 'Authorization': 'Bearer ' + token}).status_code, 403)
        self.assertEqual(self.reader.get('/api/me/preferences').json()['preferences'], {})

    def test_alias_merge_keeps_the_canonical_preferences(self):
        old = self.client('old@example.com')
        self.put(old, {'size': 's'})
        with patch.dict('os.environ', {'BOTTIFACT_OWNER_ALIASES': 'new@example.com,old@example.com'}):
            self.store.merge_admin_aliases()
        with self.store.db(read=True) as db:
            rows = [tuple(r) for r in db.execute('SELECT u.email,p.json FROM reader_preferences p JOIN users u ON u.id=p.owner')]
        self.assertEqual(rows, [('new@example.com', '{"size":"s"}')])


if __name__ == '__main__':
    unittest.main()
