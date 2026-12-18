"""Lecturas por persona: registro, privacidad del lector, permisos y consultas del top."""
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from portal.readership import ANON, COOKIE
from portal import test_app as fixtures

ORIGIN = fixtures.ORIGIN

ADMIN = {'BOTTIFACT_ADMIN_EMAILS': 'admin@example.com'}


class ReadershipTests(unittest.TestCase):
    tearDown = fixtures.PortalTests.tearDown
    client = fixtures.PortalTests.client
    access = fixtures.PortalTests.access

    def setUp(self):
        fixtures.PortalTests.setUp(self)
        self.owner.put('/api/creator/analytics', json={'enabled': True})
        self.access(visibility='public', comments='readers', grants=[])
        self.admin = self.client('admin@example.com', 'Administración')

    def rows(self):
        with self.store.db(read=True) as db:
            return [dict(r) for r in db.execute('SELECT * FROM artifact_views ORDER BY viewer')]

    def visit(self, client, path=None):
        r = client.post((path or self.path) + '/visit', json={})
        self.assertEqual(r.status_code, 200, r.text)
        return r

    def test_signed_in_reader_is_recorded_by_account_and_counted_per_day(self):
        self.visit(self.other); self.visit(self.other)
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        other = self.store.user('other@example.com', 'x')
        self.assertEqual((rows[0]['viewer'], rows[0]['views']), (other['id'], 2))
        self.assertLessEqual(rows[0]['first_seen'], rows[0]['last_seen'])
        self.assertNotIn(COOKIE, self.other.cookies)

    def test_anonymous_reader_gets_first_party_cookie_without_ip(self):
        r = self.visit(self.guest)
        header = r.headers['set-cookie']
        for flag in ('HttpOnly', 'Secure', 'SameSite=lax', 'Path=/', 'Max-Age='):
            self.assertIn(flag.lower(), header.lower())
        token = self.guest.cookies.get(COOKIE)
        self.assertTrue(token)
        self.visit(self.guest)
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]['viewer'], rows[0]['views']), (ANON + token, 2))
        self.assertNotIn('testclient', str(rows))
        self.assertNotIn('set-cookie', self.visit(self.guest).headers)
        stranger = TestClient(self.app, base_url=ORIGIN, headers={'Origin': ORIGIN})
        self.visit(stranger)
        self.assertEqual(len(self.rows()), 2)

    def test_forged_cookie_is_replaced(self):
        self.guest.cookies.set(COOKIE, 'corto')
        self.assertIn('set-cookie', self.visit(self.guest).headers)
        self.assertNotEqual(self.rows()[0]['viewer'], ANON + 'corto')

    def test_owner_agents_and_do_not_track_are_excluded(self):
        self.visit(self.owner)
        self.visit(TestClient(self.app, base_url=ORIGIN, headers={'Origin': ORIGIN, 'DNT': '1'}))
        token = self.store.token(self.store.user('other@example.com', 'x')['id'])
        agent = TestClient(self.app, base_url=ORIGIN, headers={'Authorization': 'Bearer ' + token})
        self.assertEqual(agent.post(self.path + '/visit', json={}).json(), {'recorded': False})
        self.assertEqual(self.rows(), [])

    def test_hidden_reads_count_as_anonymous_now_and_before(self):
        self.visit(self.other)
        self.assertEqual(self.other.put('/api/me/privacy', json={'hide_reads': 'yes'}).status_code, 422)
        self.assertEqual(self.other.put('/api/me/privacy', json={'hide_reads': True}).json(), {'hide_reads': True})
        self.assertTrue(self.other.get('/api/me/privacy').json()['hide_reads'])
        self.visit(self.other)
        viewers = [r['viewer'] for r in self.rows()]
        other = self.store.user('other@example.com', 'x')['id']
        self.assertIn(other, viewers)
        self.assertTrue(any(v.startswith(ANON) for v in viewers))
        data = self.owner.get(self.path + '/activity').json()
        self.assertEqual(data['readers'], [])
        self.assertEqual(data['anonymous'], {'visitors': 2, 'views': 2})
        self.assertEqual(data['visitors'], 2)
        self.assertNotIn('other@example.com', str(data))
        with patch.dict('os.environ', ADMIN):
            top = self.admin.get('/api/admin/readership?days=all').json()
            self.assertEqual(top['users'], [])
            self.assertEqual(top['totals']['anonymous_visitors'], 2)
            self.assertEqual(self.admin.get('/api/admin/readership/users/' + other).status_code, 404)
            self.assertNotIn('other@example.com', str(self.admin.get('/api/admin/readership/artifacts/' + self.a['id']).json()))
        self.other.put('/api/me/privacy', json={'hide_reads': False})
        self.assertEqual([r['email'] for r in self.owner.get(self.path + '/activity').json()['readers']], ['other@example.com'])

    def test_owner_sees_who_read_and_shared_readers_see_counts_only(self):
        self.visit(self.other); self.visit(self.other); self.visit(self.guest)
        data = self.owner.get(self.path + '/activity?days=7').json()
        self.assertEqual(data['visitors'], 2)
        self.assertEqual(data['reader_count'], 1)
        reader = data['readers'][0]
        self.assertEqual((reader['email'], reader['name'], reader['views'], reader['days']), ('other@example.com', 'Otra persona', 2, 1))
        self.assertEqual(data['anonymous'], {'visitors': 1, 'views': 1})
        self.owner.put(self.path + '/activity', json={'shared': True})
        for client in (self.other, self.guest):
            shared = client.get(self.path + '/activity').json()
            self.assertTrue(shared['visible'])
            self.assertEqual(shared['visitors'], 2)
            for key in ('readers', 'anonymous', 'reader_count'):
                self.assertNotIn(key, shared)
            self.assertNotIn('other@example.com', str(shared))

    def test_admin_panel_requires_admin(self):
        self.visit(self.other)
        for client in (self.owner, self.other):
            self.assertEqual(client.get('/api/admin/readership').status_code, 403)
            self.assertEqual(client.get('/api/admin/readership/artifacts/' + self.a['id']).status_code, 403)
        self.assertEqual(self.guest.get('/api/admin/readership').status_code, 401)
        with patch.dict('os.environ', ADMIN):
            self.assertEqual(self.admin.get('/api/admin/readership?days=90').status_code, 422)
            self.assertEqual(self.admin.get('/api/admin/readership').status_code, 200)
            self.assertEqual(self.admin.get('/api/admin/readership/artifacts/missing').status_code, 404)
            self.assertEqual(self.admin.get('/api/admin/readership/users/missing').status_code, 404)

    def test_admin_top_detail_and_periods(self):
        docs = [self.a] + [self.owner.post('/api/artifacts', json={'title': f'Doc {i}', 'html': fixtures.HTML.replace('informe-prueba', f'lectura-{i}')}).json() for i in range(11)]
        users = [self.store.user(f'reader{i}@example.com', f'Lector {i}') for i in range(12)]
        now = int(time.time())
        today = time.strftime('%Y-%m-%d', time.gmtime(now))
        old = time.strftime('%Y-%m-%d', time.gmtime(now - 20 * 86400))
        with self.store.db() as db:
            for n, d in enumerate(docs):
                for u in users[:12 - n]:
                    db.execute('INSERT INTO artifact_views VALUES(?,?,?,?,?,?)', (d['id'], u['id'], today, now - 60, now - n, 1 + n))
            db.execute('INSERT INTO artifact_views VALUES(?,?,?,?,?,?)', (docs[11]['id'], ANON + 'x' * 32, today, now, now, 3))
            for u in users[:3]:
                db.execute('INSERT INTO artifact_views VALUES(?,?,?,?,?,?)', (docs[11]['id'], u['id'], old, now - 20 * 86400, now - 20 * 86400, 50))
        with patch.dict('os.environ', ADMIN):
            week = self.admin.get('/api/admin/readership?days=7').json()
            self.assertEqual(len(week['documents']), 10)
            self.assertEqual(week['documents'][0]['id'], self.a['id'])
            self.assertEqual(week['documents'][0]['visitors'], 12)
            self.assertEqual(week['documents'][0]['owner'], 'Propietaria')
            self.assertEqual(len(week['users']), 10)
            self.assertEqual(week['users'][0]['email'], 'reader0@example.com')
            self.assertEqual(week['users'][0]['documents'], 12)
            self.assertNotIn(ANON, str(week['users']))
            self.assertEqual(week['totals']['anonymous_visitors'], 1)
            self.assertEqual(week['totals']['visitors'], 13)
            ever = self.admin.get('/api/admin/readership?days=all').json()
            self.assertGreater(ever['totals']['views'], week['totals']['views'])
            self.assertIsNone(ever['since'])
            person = self.admin.get('/api/admin/readership/users/' + users[0]['id'] + '?days=all').json()
            self.assertEqual(person['user']['email'], 'reader0@example.com')
            self.assertEqual(len(person['documents']), 12)
            last = next(d for d in person['documents'] if d['id'] == docs[11]['id'])
            self.assertEqual((last['views'], last['days']), (12 + 50, 2))
            doc = self.admin.get('/api/admin/readership/artifacts/' + docs[11]['id'] + '?days=7').json()
            self.assertEqual(doc['visitors'], 2)
            self.assertEqual(doc['anonymous'], {'visitors': 1, 'views': 3})
            self.assertEqual([r['email'] for r in doc['readers']], ['reader0@example.com'])

    def test_alias_merge_adds_reads(self):
        from portal.readership import merge
        a, b = (self.store.user(e, 'x')['id'] for e in ('one@example.com', 'two@example.com'))
        with self.store.db() as db:
            for uid, views in ((a, 2), (b, 3)):
                db.execute('INSERT INTO artifact_views VALUES(?,?,?,?,?,?)', (self.a['id'], uid, '2026-12-01', 10, 20 + views, views))
            merge(db, a, b)
        self.assertEqual([(r['viewer'], r['views'], r['last_seen']) for r in self.rows()], [(a, 5, 23)])
