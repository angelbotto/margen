"""Administración: permisos, resumen con «Necesita atención», documentos, personas, agentes, sistema y actividad."""
import json
import time
import unittest
from unittest.mock import patch

from portal import test_app as fixtures
from portal import test_developers

ADMIN = {'BOTTIFACT_ADMIN_EMAILS': 'admin@example.com'}
ENDPOINTS = ['/api/admin/summary', '/api/admin/documents', '/api/admin/people', '/api/admin/agents',
             '/api/admin/system', '/api/admin/activity']


class AdminTests(unittest.TestCase):
    tearDown = fixtures.PortalTests.tearDown
    client = fixtures.PortalTests.client
    access = fixtures.PortalTests.access

    def setUp(self):
        fixtures.PortalTests.setUp(self)
        self.admin = self.client('admin@example.com', 'Administración')

    def get(self, path):
        with patch.dict('os.environ', ADMIN):
            response = self.admin.get(path)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def status(self, key, ok=True, age=0):
        with self.store.db() as db:
            db.execute('INSERT INTO operation_status VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',
                       (key, json.dumps({'ok': ok, 'at': int(time.time()) - age, 'detail': 'x'})))

    def test_only_admins(self):
        uid = self.store.user('other@example.com', 'x')['id']
        with patch.dict('os.environ', ADMIN):
            for path in ENDPOINTS + ['/api/admin/people/' + uid]:
                self.assertEqual(self.owner.get(path).status_code, 403, path)
                self.assertEqual(self.other.get(path).status_code, 403, path)
                self.assertEqual(self.guest.get(path).status_code, 401, path)
            for path in ('/api/admin/summary?days=90', '/api/admin/documents?sort=x', '/api/admin/documents?access=x',
                         '/api/admin/documents?offset=-1', '/api/admin/people?kind=x', '/api/admin/activity?kind=x'):
                self.assertEqual(self.admin.get(path).status_code, 422, path)
            self.assertEqual(self.admin.get('/api/admin/people/missing').status_code, 404)

    def test_summary_attention_series_and_top(self):
        for key in ('backup', 'restore', 'worker'):
            self.status(key)
        self.status('external', age=4 * 86400)
        now = int(time.time())
        today = time.strftime('%Y-%m-%d', time.gmtime(now))
        yesterday = time.strftime('%Y-%m-%d', time.gmtime(now - 86400))
        other = self.store.user('other@example.com', 'x')['id']
        with self.store.db() as db:
            db.execute('INSERT INTO artifact_views VALUES(?,?,?,?,?,?)', (self.a['id'], other, yesterday, now - 86400, now - 86400, 2))
            db.execute('INSERT INTO artifact_views VALUES(?,?,?,?,?,?)', (self.a['id'], 'v:' + 'x' * 30, today, now, now, 1))
            db.execute('INSERT INTO artifact_visits VALUES(?,?,?)', (self.a['id'], today, 5))
        data = self.get('/api/admin/summary?days=7')
        self.assertEqual([(a['kind'], a.get('operation'), a.get('state')) for a in data['attention']], [('operation', 'external', 'stale')])
        self.assertTrue(data['operations']['backup']['fresh'])
        self.assertFalse(data['operations']['external']['fresh'])
        self.assertEqual(len(data['series']), 7)
        self.assertEqual(data['series'][-1], {'day': today, 'visitors': 1, 'views': 1, 'opens': 5})
        self.assertEqual(data['series'][-2]['visitors'], 1)
        self.assertEqual((data['readers']['visitors'], data['readers']['views']), (2, 3))
        self.assertEqual(data['top'][0]['id'], self.a['id'])
        self.assertEqual(data['counts']['artifacts'], 1)
        self.assertEqual(data['people']['verified'], 3)
        ever = self.get('/api/admin/summary?days=all')
        self.assertEqual(ever['series'][0]['day'], yesterday)
        self.assertNotIn('file_bytes', ever)

    def test_summary_lists_pending_contributions_and_missing_operations(self):
        dev = test_developers.DevelopersTests()
        dev.owner, dev.assertEqual = self.owner, self.assertEqual
        dev.submit(dev.package(), 'review')
        data = self.get('/api/admin/summary')
        kinds = {a['kind'] for a in data['attention']}
        self.assertEqual(kinds, {'operation', 'submissions'})
        self.assertEqual(len([a for a in data['attention'] if a['kind'] == 'operation']), 4)
        pending = next(a for a in data['attention'] if a['kind'] == 'submissions')
        self.assertEqual((pending['count'], pending['authors']), (1, ['Propietaria']))
        agents = self.get('/api/admin/agents')
        self.assertEqual(agents['counts']['pending'], 1)
        self.assertEqual(agents['pending'][0]['author'], 'Propietaria')
        self.assertEqual(agents['pending'][0]['revision'], 1)

    def test_documents_filters_sorting_and_pages(self):
        for i in range(55):
            self.owner.post('/api/artifacts', json={'title': f'Nota {i:02d}', 'html': fixtures.HTML.replace('informe-prueba', f'n-{i}')})
        self.access(visibility='public', comments='readers', grants=[])
        first = self.get('/api/admin/documents')
        self.assertEqual((first['total'], len(first['items']), first['limit']), (56, 50, 50))
        self.assertEqual(first['counts']['artifacts'], 56)
        self.assertEqual(first['visibility']['public'], 1)
        self.assertEqual(first['items'][0]['versions'], 1)
        self.assertEqual(first['items'][0]['owner'], 'Propietaria')
        second = self.get('/api/admin/documents?offset=50')
        self.assertEqual(len(second['items']), 6)
        self.assertNotIn('counts', second)
        self.assertEqual([d['id'] for d in self.get('/api/admin/documents?access=public')['items']], [self.a['id']])
        self.assertEqual(self.get('/api/admin/documents?q=nota%2005')['total'], 1)
        self.assertEqual(self.get('/api/admin/documents?q=propietaria')['total'], 56)
        self.assertEqual(self.get('/api/admin/documents?q=100%25')['total'], 0)
        titles = [d['title'] for d in self.get('/api/admin/documents?sort=title')['items']]
        self.assertEqual(titles, sorted(titles, key=str.lower))

    def test_people_counts_privacy_and_detail(self):
        other = self.store.user('other@example.com', 'x')
        self.store.token(other['id'])
        now = int(time.time())
        with self.store.db() as db:
            db.execute('INSERT INTO artifact_views VALUES(?,?,?,?,?,?)', (self.a['id'], other['id'], time.strftime('%Y-%m-%d'), now, now, 2))
        data = self.get('/api/admin/people')
        self.assertEqual(data['counts'], {'verified': 3, 'guests': 0, 'admins': 1, 'hidden': 0, 'with_agents': 1})
        row = next(p for p in data['items'] if p['email'] == 'other@example.com')
        self.assertEqual((row['documents'], row['tokens'], row['admin']), (1, 1, False))
        self.assertTrue(next(p for p in data['items'] if p['email'] == 'admin@example.com')['admin'])
        self.assertEqual([p['email'] for p in self.get('/api/admin/people?kind=agents')['items']], ['other@example.com'])
        self.assertEqual(self.get('/api/admin/people?q=OTRA')['total'], 1)
        detail = self.get('/api/admin/people/' + other['id'])
        self.assertEqual((detail['token_count'], detail['reads']['documents'], detail['reads']['recent'][0]['id']), (1, 1, self.a['id']))
        self.assertNotIn('hash', str(detail['tokens']))
        self.other.put('/api/me/privacy', json={'hide_reads': True})
        hidden = self.get('/api/admin/people?kind=hidden')
        self.assertEqual(hidden['counts']['hidden'], 1)
        self.assertEqual((hidden['items'][0]['documents'], hidden['items'][0]['last_seen']), (None, None))
        self.assertIsNone(self.get('/api/admin/people/' + other['id'])['reads'])
        self.assertEqual(self.get('/api/admin/readership')['hidden_accounts'], 1)

    def test_agents_system_and_activity(self):
        other = self.store.user('other@example.com', 'x')
        self.store.token(other['id'], 'Portátil · Claude')
        agents = self.get('/api/admin/agents')
        self.assertEqual(agents['counts']['tokens'], 1)
        self.assertEqual(agents['connections'][0]['user']['email'], 'other@example.com')
        self.assertNotIn('hash', json.dumps(agents))
        system = self.get('/api/admin/system')
        self.assertGreater(system['storage']['file_bytes'], 0)
        self.assertEqual(system['storage']['versions'], 1)
        self.owner.put(self.path + '/access', json={'visibility': 'public', 'comments': 'readers', 'grants': []})
        everything = self.get('/api/admin/activity')['items']
        self.assertEqual({e['action'] for e in everything}, {'publish', 'access:public'})
        access = self.get('/api/admin/activity?kind=access')['items']
        self.assertEqual([(e['action'], e['name'], e['title']) for e in access], [('access:public', 'Propietaria', 'Informe privado')])
        self.assertNotIn('@', json.dumps(everything))


if __name__ == '__main__':
    unittest.main()
