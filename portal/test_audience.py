"""La llave que cambia quién ve: hasta dónde llega, qué queda registrado y qué dice la lectura única."""
import json
import os
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from portal import test_app, test_keys
from portal.test_app import HTML, ORIGIN

PRIVATE = {'visibility': 'private', 'grants': [], 'domain_grants': []}


class ManageKeyTests(unittest.TestCase):
    client, access, event = (getattr(test_app.PortalTests, n) for n in ('client', 'access', 'event'))
    bearer, dump, tearDown = (getattr(test_keys.LimitedKeyTests, n) for n in ('bearer', 'dump', 'tearDown'))

    def setUp(self):
        test_app.PortalTests.setUp(self)
        self.key = self.make('Cuadros'); self.second = self.make('Otro equipo')
        self.full = self.bearer(self.owner.post('/api/tokens', json={'label': 'Claude'}).json()['token'])

    def make(self, label):
        r = self.owner.post('/api/tokens', json={'label': label, 'access': 'manage'}); self.assertEqual(r.status_code, 200, r.text)
        return self.bearer(r.json()['token'])

    def now(self): return self.owner.get(self.path).json()

    def put(self, who, path=None, **body):
        path = path or self.path
        return who.put(path + '/access', json={**PRIVATE, 'expected_access': self.owner.get(path).json()['access_revision'], **body})

    def refused(self, status, **body):
        before = self.dump(); r = self.put(self.key, **body)
        self.assertEqual(r.status_code, status, r.text); self.assertEqual(self.dump(), before)

    def changes(self): return self.key.get('/api/creator/audience').json()['changes']

    def test_never_opens_it_to_anyone(self):
        for current in ('private', 'invited', 'unlisted', 'public'):
            self.access(visibility=current, grants=[])
            for wanted in ('public', 'unlisted', 'PUBLIC', 'public ', '', None, ['public'], {'a': 1}, True):
                with self.subTest(current=current, wanted=wanted): self.refused(403, visibility=wanted)

    def test_the_request_must_say_everything(self):
        whole = {**PRIVATE, 'expected_access': self.now()['access_revision']}
        before = self.dump()
        bodies = [{k: v for k, v in whole.items() if k != missing} for missing in ('grants', 'domain_grants', 'expected_access')]
        bodies += [{**whole, 'comments': 'readers'}, {**whole, 'guests': True}, {**whole, 'owner': 'x'}, {**whole, 'expected_access': None}, {**whole, 'visibility': 'invited', 'grants': None}, {**whole, 'visibility': 'invited', 'domain_grants': None}]
        for body in bodies:
            with self.subTest(body=sorted(body)): self.assertEqual(self.key.put(self.path + '/access', json=body).status_code, 422)
        self.assertEqual(self.key.put(self.path + '/access', json={**whole, 'expected_access': 'vieja'}).status_code, 409)
        self.assertEqual(self.dump(), before)

    def test_invites_people_but_not_editors_nor_domains(self):
        self.refused(403, visibility='invited', grants=[{'email': 'other@example.com', 'role': 'editor'}])
        self.refused(403, visibility='invited', domain_grants=[{'domain': 'gmail.com', 'role': 'viewer'}])
        r = self.put(self.key, visibility='invited', grants=[{'email': 'other@example.com', 'role': 'commenter'}, {'email': 'ana@example.com', 'role': 'viewer'}])
        self.assertEqual(r.status_code, 200, r.text); self.assertEqual(self.other.get(self.path).status_code, 200)
        self.refused(403, visibility='invited', grants=[{'email': 'other@example.com', 'role': 'editor'}])

    def test_keeps_or_reduces_what_the_owner_gave(self):
        self.access(grants=[{'email': 'other@example.com', 'role': 'editor'}], domain_grants=[{'domain': 'example.org', 'role': 'commenter'}, {'domain': 'example.net', 'role': 'viewer'}], comments='readers', guests=True)
        keep = {'visibility': 'invited', 'grants': [{'email': 'other@example.com', 'role': 'editor'}]}
        self.refused(403, **keep, domain_grants=[{'domain': 'example.net', 'role': 'commenter'}])
        self.assertEqual(self.put(self.key, **keep, domain_grants=[{'domain': 'example.org', 'role': 'viewer'}]).status_code, 200)
        a = self.now(); self.assertEqual((a['grants'], a['domain_grants']), (keep['grants'], [{'domain': 'example.org', 'role': 'viewer'}]))
        self.assertEqual((a['comments'], bool(a['guests'])), ('readers', True))

    def test_undo_restores_only_its_own_last_change(self):
        self.access(grants=[{'email': 'other@example.com', 'role': 'editor'}], domain_grants=[{'domain': 'example.org', 'role': 'viewer'}])
        back = {'visibility': 'invited', 'grants': [{'email': 'other@example.com', 'role': 'editor'}], 'domain_grants': [{'domain': 'example.org', 'role': 'viewer'}]}
        self.assertEqual(self.put(self.key).status_code, 200); self.assertEqual(self.other.get(self.path).status_code, 404)
        self.assertEqual(self.put(self.second, **back).status_code, 403)
        self.assertEqual(self.put(self.key, **back).status_code, 200); self.assertEqual(self.other.get(self.path).status_code, 200)
        self.assertEqual(self.put(self.key).status_code, 200)
        self.access(visibility='private', grants=[], comments='readers')  # la dueña lo tocó después
        self.refused(403, **back)
        self.access(visibility='public', grants=[]); self.assertEqual(self.put(self.key).status_code, 200)
        self.refused(403, visibility='public')

    def test_records_who_changed_what(self):
        self.access(); self.put(self.key); self.put(self.key)  # el segundo no cambia nada y no tapa al primero
        self.full.put(self.path + '/access', json={'visibility': 'unlisted', 'grants': []})
        key = self.key.get('/api/session').json()['user']['key']; rows = self.changes()
        self.assertEqual([(c['label'], c['before']['visibility'], c['after']['visibility']) for c in rows], [('Claude', 'private', 'unlisted'), ('Cuadros', 'invited', 'private'), (None, 'private', 'invited')])
        self.assertEqual((rows[1]['key'], rows[1]['actor'], rows[1]['artifact']), (key, 'Propietaria', self.a['id'])); self.assertIsNone(rows[2]['key'])
        self.assertEqual(rows[1]['before']['grants'], [{'email': 'other@example.com', 'role': 'commenter'}])

    def test_only_the_owners_documents_even_for_an_administrator(self):
        theirs = self.other.post('/api/artifacts', json={'title': 'Ajeno', 'html': HTML.replace('informe-prueba', 'ajeno')}).json(); path = '/api/artifacts/' + theirs['id']
        body = {'visibility': 'invited', 'grants': [{'email': 'owner@example.com', 'role': 'editor'}], 'comments': 'reviewers', 'guests': False}
        self.assertEqual(self.other.put(path + '/access', json=body).status_code, 200)
        revision = self.other.get(path).json()['access_revision']
        with patch.dict(os.environ, {'BOTTIFACT_ADMIN_EMAILS': 'owner@example.com'}):
            before = self.dump()
            self.assertEqual(self.key.put(path + '/access', json={**PRIVATE, 'expected_access': revision}).status_code, 404)
            self.assertNotIn(theirs['id'], self.key.get('/api/creator/audience?days=all').text)
            self.assertEqual(self.key.get(path).json()['grants'], []); self.assertEqual(self.dump(), before)

    def test_sees_the_people_and_other_keys_still_do_not(self):
        self.access(domain_grants=[{'domain': 'example.org', 'role': 'viewer'}]); a = self.key.get(self.path).json()
        self.assertEqual((a['grants'][0]['email'], a['domain_grants'][0]['domain']), ('other@example.com', 'example.org'))
        for access in ('read', 'review'):
            k = self.bearer(self.owner.post('/api/tokens', json={'label': access, 'access': access}).json()['token'])
            self.assertEqual((k.get(self.path).json()['grants'], k.get('/api/creator/audience').status_code), ([], 403))


class AudienceTests(unittest.TestCase):
    client, access = test_app.PortalTests.client, test_app.PortalTests.access
    bearer, make, tearDown = test_keys.LimitedKeyTests.bearer, ManageKeyTests.make, test_app.PortalTests.tearDown

    def setUp(self):
        test_app.PortalTests.setUp(self); self.owner.put('/api/creator/analytics', json={'enabled': True})
        self.key = self.make('Cuadros'); self.access(visibility='unlisted', grants=[])

    def ask(self, days='30'):
        r = self.key.get('/api/creator/audience?days=' + days); self.assertEqual(r.status_code, 200, r.text); return r.json()

    def visit(self, who): self.assertTrue(who.post(self.path + '/visit', json={}).json()['recorded'])

    def test_totals_names_and_visitors(self):
        self.visit(self.other); self.visit(self.other); self.visit(TestClient(self.app, base_url=ORIGIN, headers={'Origin': ORIGIN}))
        self.owner.post(self.path + '/visit', json={})
        for days in ('7', '30', 'all'):
            a = self.ask(days)['artifacts'][self.a['id']]
            self.assertEqual((a['opens'], a['visitors'], a['anonymous'], a['reader_count']), (3, 2, 1, 1))
            self.assertEqual([(r['name'], r['email'], r['views']) for r in a['readers']], [('Otra persona', 'other@example.com', 2)])
            self.assertEqual(a['before'], None if days == 'all' else {'opens': 0, 'visitors': 0})

    def test_hidden_readers_have_no_name(self):
        self.visit(self.other); self.other.put('/api/me/privacy', json={'hide_reads': True}); self.visit(self.other)
        r = self.key.get('/api/creator/audience?days=all'); a = r.json()['artifacts'][self.a['id']]
        self.assertEqual((a['readers'], a['reader_count'], a['anonymous'], a['opens']), ([], 0, 2, 2))
        for private in ('other@example.com', 'Otra persona', self.store.user('other@example.com', 'x')['id'], 'v:'): self.assertNotIn(private, r.text)

    def test_periods_do_not_overlap(self):
        other = self.store.user('other@example.com', 'x')['id']; day = lambda ago: time.strftime('%Y-%m-%d', time.gmtime(time.time() - ago * 86400))
        with self.store.db() as db:
            for ago in (0, 6, 7, 13, 14, 29, 30, 59, 60):
                db.execute('INSERT INTO artifact_visits VALUES(?,?,1)', (self.a['id'], day(ago)))
                db.execute('INSERT INTO artifact_views VALUES(?,?,?,?,?,1)', (self.a['id'], other, day(ago), 1, 1))
        for days, now, before in (('7', 2, 2), ('30', 6, 2), ('all', 9, None)):
            r = self.ask(days); a = r['artifacts'][self.a['id']]
            self.assertEqual((a['opens'], a['readers'][0]['views'], a['before'] and a['before']['opens'], a['last_open_day']), (now, now, before, day(0)))
        self.assertEqual((r['names_since'], r['opens_since'], r['enabled']), (day(60), day(60), True))

    def test_only_known_periods(self):
        for days in ('1', '90', '', '30 ', 'todo'): self.assertEqual(self.key.get('/api/creator/audience', params={'days': days}).status_code, 422)
        self.assertEqual(self.guest.get('/api/creator/audience').status_code, 401)

    def test_unread_documents_are_listed_and_the_revision_is_usable(self):
        self.access(domain_grants=[{'domain': 'example.org', 'role': 'viewer'}]); a = self.ask()['artifacts'][self.a['id']]
        self.assertEqual((a['opens'], a['last_open_day'], a['readers']), (0, None, []))
        self.assertEqual(a['access']['revision'], self.owner.get(self.path).json()['access_revision'])
        self.assertEqual((a['access']['grants'], a['access']['domains']), ([{'email': 'other@example.com', 'role': 'commenter'}], [{'domain': 'example.org', 'role': 'viewer'}]))
        self.assertEqual(self.key.put(self.path + '/access', json={**PRIVATE, 'expected_access': a['access']['revision']}).status_code, 200)

    def test_seven_hundred_documents_in_one_quick_read(self):
        with self.store.db() as db:
            owner = db.execute('SELECT owner FROM artifacts').fetchone()[0]; other = self.store.user('other@example.com', 'x')['id']; today = time.strftime('%Y-%m-%d', time.gmtime())
            for i in range(700):
                aid = f'{i:032x}'
                db.execute("INSERT INTO artifacts(id,owner,title,space,document_id,updated) VALUES(?,?,?,'Personal',?,1)", (aid, owner, 'D', 'd%d' % i))
                db.execute('INSERT INTO artifact_views VALUES(?,?,?,1,1,1)', (aid, other, today)); db.execute("INSERT INTO grants VALUES(?,'ana@example.com','viewer')", (aid,))
        t = time.perf_counter(); r = self.ask(); self.assertEqual(len(r['artifacts']), 701); self.assertLess(time.perf_counter() - t, 1.5)


if __name__ == '__main__': unittest.main()
