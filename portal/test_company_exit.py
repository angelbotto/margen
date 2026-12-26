"""Quien sale de una empresa pierde lo compartido como `persona:`, aunque el aviso no llegue o llegue mientras entra (BOT-1761)."""
import base64
import os
import threading
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from portal import colmena, companies, worker
from portal.core import Store, permissions
from portal.domain_access import personal_shelf
from portal.test_app import HTML, ORIGIN
from portal.test_colmena import CLIENT
from portal.test_companies import CompanyCase, SharedThenLeftTests

GONE, SEES = [404, False, False], [200, True, True]


class DirectCase(CompanyCase):
    """`mail` entra sólo con su correo; su cuenta está conectada con persona:7 en taller, y ahí Beto le compartió un documento."""
    reads = SharedThenLeftTests.reads

    def setUp(self):
        super().setUp()
        self.beto = self.born('persona:8', name='Beto Gil'); self.doc = self.publish(self.beto)
        self.connect(self.other); self.share(self.beto, self.doc, 'persona:7')
        self.mail = self.client('other@example.com', 'Otra')

    def with_key(self, body=None):
        key = self.mail.post('/api/tokens', json=body or {}).json()['token']
        return TestClient(self.app, base_url=ORIGIN, headers={'Authorization': 'Bearer ' + key})


class MembershipOfADirectSessionTests(DirectCase):
    def test_an_inactive_member_loses_it_without_any_notice(self):
        key, limited = self.with_key(), self.with_key({'access': 'read'})
        for client in (self.mail, key, limited):
            with self.subTest(client):
                self.issuer.membership = {}; self.come(self.fresh()); self.assertEqual(self.reads(client=client), SEES)
                self.age(301); self.issuer.membership = {'active': False}
                self.assertEqual(self.reads(client=client), GONE)
                self.assertNotIn('persona:7', [r['subject'] for t in ('identity_spaces', 'identity_checks') for r in self.rows(t)])
        self.issuer.membership = {}
        self.assertTrue(self.who(self.mail)); self.assertEqual(self.beto.get('/api/artifacts/' + self.doc).status_code, 200)

    def test_what_does_not_come_from_the_company_stays(self):
        personal = self.publish(self.owner, 'Plan propio'); self.share(self.owner, personal, 'persona:7')
        mail = self.publish(self.beto, 'Plan por correo'); self.share(self.beto, mail, 'other@example.com')
        domain = self.publish(self.beto, 'Plan por dominio'); self.share(self.beto, domain, domain_grants=[{'domain': 'example.com', 'role': 'viewer'}])
        self.age(301); self.issuer.membership = {'active': False}
        self.assertEqual([self.reads(a) for a in (self.doc, personal, mail, domain)], [GONE, SEES, SEES, SEES])

    def test_it_is_asked_every_five_minutes_of_use_with_the_credential_of_the_last_entry(self):
        given = list(self.issuer.passes)[-1]
        self.age(280); self.assertEqual(self.reads(), SEES); self.assertEqual(self.issuer.asked, [])
        self.age(301); self.issuer.proofs.clear()
        for _ in range(3): self.assertEqual(self.reads(), SEES)
        self.assertEqual((self.issuer.asked, self.issuer.proofs), ([{'client_id': CLIENT, 'sub': 'persona:7', 'ws': 'taller'}], ['Bearer ' + given]))

    def test_nobody_is_asked_about_when_nothing_depends_on_it(self):
        self.share(self.beto, self.doc); self.age(301)
        self.assertTrue(self.who(self.mail)); self.assertTrue(self.who(self.owner)); self.assertEqual(self.issuer.asked, [])

    def test_without_an_answer_it_lasts_fifteen_minutes_and_comes_back(self):
        self.issuer.down = True
        self.age(880); self.assertEqual(self.reads(), SEES)
        self.age(901); self.assertEqual(self.reads(), GONE); self.assertTrue(self.who(self.mail))
        self.issuer.down = False; self.assertEqual(self.reads(), GONE)  # se reintenta cada treinta segundos, no en cada pedido
        colmena._tried.clear(); self.assertEqual(self.reads(), SEES)

    def test_a_rejected_credential_ends_it_until_they_enter_again(self):
        self.issuer.passes.clear(); self.age(301); self.assertEqual(self.reads(), GONE)
        self.assertIn(('persona:7', 'taller'), [(r['subject'], r['space']) for r in self.rows('identity_spaces')])
        self.come(self.fresh()); self.assertEqual(self.reads(), SEES)

    def test_entering_while_it_asks_keeps_it(self):
        ask = colmena.membership
        def slow(origin): answer = ask(origin); self.come(self.fresh()); return answer
        self.issuer.passes.clear(); self.age(301)
        with patch('portal.colmena.membership', slow): self.assertEqual(self.reads(), SEES)

    def test_an_answer_that_arrives_after_the_notice_does_not_bring_it_back(self):
        here, ask = self.come(self.fresh()), colmena.membership
        def slow(origin): answer = ask(origin); self.assertIs(answer, True); self.logout(sub='persona:7', ws='taller'); return answer
        for client in (self.mail, here):
            with self.subTest(client), patch('portal.colmena.membership', slow):
                self.age(301); client.get('/api/session'); self.assertEqual(self.reads(), GONE)
                self.come(self.fresh())

    def test_a_no_that_arrives_after_they_entered_again_does_not_close_the_new_entry(self):
        for direct in (True, False):
            here, ask, entered = self.come(self.fresh()), colmena.membership, []
            def slow(origin):
                self.issuer.membership = {'active': False}; answer = ask(origin); self.assertIs(answer, False)
                self.issuer.membership = {}
                if not entered: entered.append(self.come(self.fresh()))
                return answer
            with self.subTest(direct=direct), patch('portal.colmena.membership', slow):
                self.age(301); (self.mail if direct else here).get('/api/session')
                self.assertEqual(self.uid(entered[0]), self.uid(self.mail))
                with self.store.db(read=True) as db: self.assertTrue(companies.subject_of(db, self.uid(self.mail), self.issuer.url, 'taller'))
            self.assertEqual(self.reads(), SEES)
        # Sin otro ingreso de por medio, la salida sí cuenta.
        self.age(301); self.issuer.membership = {'active': False}; self.assertEqual([self.reads(), self.who(here)], [GONE, None])

    def test_two_requests_at_once_ask_only_once(self):
        ask, asked, waiting, release = colmena.membership, [], threading.Event(), threading.Event()
        def slow(origin): asked.append(origin['subject']); waiting.set(); self.assertTrue(release.wait(10)); return ask(origin)
        due, both = companies.due, threading.Barrier(2)
        first = threading.local()
        def together(*a):
            found = due(*a)
            if not getattr(first, 'done', False): first.done = True; both.wait(10)
            return found
        uid = self.uid(self.mail); self.age(301); errors = []
        def one():
            try: colmena.refresh(self.store, uid)
            except Exception as error: errors.append(error)
        # Sin el reintento de treinta segundos: lo que evita la segunda pregunta es volver a leer con el turno tomado.
        with patch('portal.colmena.membership', slow), patch('portal.companies.due', together), patch('portal.colmena.RETRY', -1):
            threads = [threading.Thread(target=one) for _ in range(2)]
            for t in threads: t.start()
            self.assertTrue(waiting.wait(10)); release.set()
            for t in threads: t.join(10)
        self.assertEqual((errors, asked), ([], ['persona:7'])); self.assertEqual(self.reads(), SEES)

    def test_a_document_in_personal_is_not_a_reason_to_ask(self):
        with self.store.db() as db: db.execute("UPDATE artifacts SET space='Personal' WHERE id=?", (self.doc,))
        self.age(301); self.assertEqual(self.reads(), SEES); self.assertEqual(self.issuer.asked, [])

    def test_only_their_own_identities_are_read(self):
        with self.store.db(read=True) as db:
            seen = []; db.set_trace_callback(seen.append); companies.due(db, 'x', self.issuer.url, 0); db.set_trace_callback(None)
            plan = [r['detail'] for r in db.execute('EXPLAIN QUERY PLAN ' + seen[-1])]
        self.assertIn('external_identity_user', plan[0])

    def test_one_that_was_never_checked_is_asked_first(self):
        """Así quedan las conexiones de antes de esta versión que no tienen ninguna sesión de Colmena."""
        with self.store.db() as db: db.execute('DELETE FROM identity_checks')
        Store(self.tmp.name); colmena._tried.clear()
        self.assertEqual([(r['checked'], r['membership_token']) for r in self.rows('identity_checks') if r['subject'] == 'persona:7'], [(0, None)])
        self.issuer.down = True; self.assertEqual(self.reads(), GONE)
        self.issuer.down = False; colmena._tried.clear(); self.assertEqual(self.reads(), SEES)

    def test_one_with_a_session_starts_from_what_it_knew(self):
        given = list(self.issuer.passes)[0]; self.age(200)
        with self.store.db() as db: db.execute('DELETE FROM identity_checks')
        Store(self.tmp.name)
        row = next(r for r in self.rows('identity_checks') if r['subject'] == 'persona:8')
        self.assertEqual(row['membership_token'], given); self.assertAlmostEqual(row['checked'], time.time() - 200, delta=5)


class SomeoneWhoIsNotThereTests(DirectCase):
    """Que un colega lleve rato sin abrir Margen no es haber salido de la empresa."""
    def talk(self):
        """`mail` comenta en el documento y Beto le responde."""
        path = f'/api/artifacts/{self.doc}'
        with self.store.db() as db: db.execute("UPDATE grants SET role='commenter' WHERE artifact=?", (self.doc,))
        version = self.beto.get(path).json()['current_version']
        self.assertEqual(self.mail.post(path + '/review', json=self.event(id='uno', version=version, thread='uno')).status_code, 200)
        self.assertEqual(self.beto.post(path + '/review', json=self.event(id='dos', version=version, thread='uno', kind='reply', text='Listo')).status_code, 200)

    def test_it_can_still_be_mentioned_until_it_leaves(self):
        self.talk(); people = lambda: [p['email'] for p in self.beto.get(f'/api/artifacts/{self.doc}/review').json()['people']]
        self.age(5000); self.assertIn('other@example.com', people())
        self.logout(sub='persona:7', ws='taller'); self.assertNotIn('other@example.com', people())

    def test_a_request_already_answered_does_not_come_back(self):
        self.share(self.beto, self.doc); self.assertEqual(self.call('access-request', ORIGIN + '/a/' + self.doc).status_code, 200)
        asked = lambda: [r['artifact'] for r in self.beto.get('/api/notifications').json()['requests']]
        self.assertEqual(asked(), [self.doc]); self.share(self.beto, self.doc, 'persona:7'); self.assertEqual(asked(), [])
        self.age(5000); self.come(self.fresh(), 'persona:8')
        with self.store.db() as db: db.execute("UPDATE identity_checks SET checked=0 WHERE subject='persona:7'")
        self.assertEqual(asked(), [])

    def test_a_digest_that_may_have_been_sent_waits_for_colmena(self):
        self.talk(); sent = []
        with self.store.db() as db: db.execute("INSERT OR REPLACE INTO notification_settings(user,frequency,last_sent) VALUES(?,'daily',0)", (self.uid(self.mail),))
        def lost(*a): sent.append(a); raise OSError('sin respuesta')
        worker.digests(self.store, ORIGIN, permissions, lost); self.age(5000); self.issuer.down = True
        worker.digests(self.store, ORIGIN, permissions, lambda *a: sent.append(a)); self.assertEqual(len(sent), 1)
        self.issuer.down = False; colmena._tried.clear()
        worker.digests(self.store, ORIGIN, permissions, lambda *a: sent.append(a))
        self.assertEqual(len(sent), 2); self.assertEqual(sent[0], sent[1])  # el mismo lote con la misma llave: el proveedor no lo repite

    def test_a_digest_waiting_is_dropped_when_they_left(self):
        self.talk()
        with self.store.db() as db: db.execute("INSERT OR REPLACE INTO notification_settings(user,frequency,last_sent) VALUES(?,'daily',0)", (self.uid(self.mail),))
        def lost(*a): raise OSError('sin respuesta')
        worker.digests(self.store, ORIGIN, permissions, lost); self.logout(sub='persona:7', ws='taller'); sent = []
        worker.digests(self.store, ORIGIN, permissions, lambda *a: sent.append(a))
        self.assertEqual((sent, [r['sent'] for r in self.rows('delivery_batches')]), ([], [-1]))

    def test_its_card_opens_without_asking(self):
        self.age(5000); self.assertEqual(self.call('preview', ORIGIN + '/a/' + self.doc).status_code, 200); self.assertEqual(self.issuer.asked, [])

    def test_it_still_gets_the_notice_and_leaving_ends_the_mail(self):
        path = f'/api/artifacts/{self.doc}'
        with self.store.db() as db: db.execute("UPDATE grants SET role='commenter' WHERE artifact=?", (self.doc,))
        version = self.beto.get(path).json()['current_version']
        self.assertEqual(self.mail.post(path + '/review', json=self.event(id='uno', version=version, thread='uno')).status_code, 200)
        self.age(5000)
        answer = self.event(id='dos', version=version, thread='uno', kind='reply', text='Listo')
        self.assertEqual(self.beto.post(path + '/review', json=answer).status_code, 200)
        self.assertEqual([r['event'] for r in self.rows('notifications') if r['user'] == self.uid(self.mail)], ['dos'])
        with self.store.db() as db: db.execute("INSERT OR REPLACE INTO notification_settings(user,frequency,last_sent) VALUES(?,'daily',0)", (self.uid(self.mail),))
        self.age(5000); sent = []
        self.issuer.membership = {'active': False}
        worker.digests(self.store, ORIGIN, permissions, lambda *a: sent.append(a)); self.assertEqual(sent, [])
        self.issuer.membership = {}; self.come(self.fresh()); self.age(5000)
        worker.digests(self.store, ORIGIN, permissions, lambda *a: sent.append(a)); self.assertEqual([s[0] for s in sent], ['other@example.com'])

    def test_their_like_still_counts(self):
        self.assertEqual(self.mail.put(f'/api/artifacts/{self.doc}/reader-actions', json={'liked': True}, headers={'x-margen-reader-action': '1'}).status_code, 200)
        self.age(5000); self.assertEqual(self.beto.get(f'/api/artifacts/{self.doc}/reader-actions').json()['likes'], 1)


class NoticeDuringEntryTests(DirectCase):
    def during(self, name, **claims):
        """Colmena avisa la salida justo después de contestar `name`, antes de que Margen haga algo con la respuesta."""
        real = getattr(colmena.auth, name)
        def slow(*a, **k): answer = real(*a, **k); self.assertEqual(self.logout(**claims).status_code, 200); return answer
        return patch('portal.colmena.auth.' + name, slow)

    def test_a_notice_between_the_token_and_the_account_wins(self):
        for claims in ({'ws': 'taller'}, {}):
            with self.subTest(claims):
                self.come(self.fresh()); self.assertEqual(self.reads(), SEES)
                client = self.fresh(); params = self.begin(client)
                with self.during('remote_json', sub='persona:7', **claims): response = self.arrive(client, params)
                self.assertIn('/login?error=colmena_session', response.headers['location']); self.assertIsNone(self.who(client))
                self.assertEqual(self.reads(), GONE)
                self.assertNotIn('persona:7', [r['subject'] for t in ('identity_spaces', 'identity_checks', 'colmena_sessions') for r in self.rows(t)])
                # Un 401 de /membership después tampoco deja nada abierto.
                self.issuer.passes.clear(); self.age(301); self.assertEqual(self.reads(), GONE)

    def test_someone_without_an_account_does_not_get_a_pending_connection(self):
        for claims in ({'ws': 'taller'}, {}):
            with self.subTest(claims):
                client = self.fresh(); params = self.begin(client)
                with self.during('remote_json', sub='persona:30', **claims): response = self.arrive(client, params, sub='persona:30')
                self.assertIn('/login?error=colmena_session', response.headers['location'])
                self.assertEqual(client.get('/api/auth/colmena/pending').status_code, 404)

    def test_a_notice_between_the_account_and_the_session_wins(self):
        session = Store.session
        def slow(store, uid, origin=None):
            if origin: self.logout(sub=origin['subject'], ws='taller')
            return session(store, uid, origin)
        client, new = self.fresh(), self.fresh(); params = self.begin(client)
        self.enter(new, sub='persona:30'); waiting = new.get('/api/auth/colmena/pending').json()
        with patch.object(Store, 'session', slow):
            self.assertIn('/login?error=colmena_session', self.arrive(client, params).headers['location'])
            self.assertEqual(new.post('/api/auth/colmena/create', json={'id': waiting['id']}).status_code, 410)
        self.assertEqual([self.who(client), self.who(new)], [None, None]); self.assertEqual(self.reads(), GONE)
        self.assertEqual(self.uid(self.come(self.fresh(), 'persona:30')), next(i['user_id'] for i in self.identities() if i['subject'] == 'persona:30'))

    def test_a_key_made_while_leaving_does_not_survive(self):
        count = lambda: [len(self.rows(t)) for t in ('tokens', 'limited_keys', 'creator_connectors')]
        before = count()
        for path, body in (('/api/tokens', {}), ('/api/tokens', {'access': 'read'}), ('/api/creator/connectors', {'agent': 'Codex', 'label': 'x', 'device': 'y'})):
            with self.subTest(path=path, body=body):
                here, tag = self.come(self.fresh()), companies.tag
                def slow(db, hashed, origin): companies.revoke(db, origin['issuer'], origin['subject'], origin['space']); return tag(db, hashed, origin)
                with patch('portal.companies.tag', slow): self.assertEqual(here.post(path, json=body).status_code, 410)
                self.assertEqual(count(), before)

    def test_a_session_whose_connection_was_removed_still_makes_keys(self):
        here = self.come(self.fresh())
        row = next(i for i in here.get('/api/me/identities').json()['identities'] if i['person'] == '7')
        self.assertEqual(here.delete('/api/me/identities/' + row['id']).status_code, 200)
        made = [here.post(path, json=body) for path, body in (('/api/tokens', {}), ('/api/tokens', {'access': 'read'}), ('/api/creator/connectors', {'agent': 'Codex', 'label': 'x', 'device': 'y'}))]
        self.assertEqual([r.status_code for r in made], [200, 200, 200])
        # Nacieron en esa empresa: salir de ella las cierra igual.
        key = TestClient(self.app, base_url=ORIGIN, headers={'Authorization': 'Bearer ' + made[0].json()['token']}); self.assertTrue(self.who(key))
        self.logout(sub='persona:7', ws='taller'); self.assertEqual((key.get('/api/session').status_code, self.who(here)), (401, None))

    def test_leaving_another_company_or_before_starting_does_not_stop_it(self):
        self.come(self.fresh(), 'persona:7', 'vecino')
        for claims in ({'sub': 'persona:7', 'ws': 'vecino'}, {'sub': 'persona:8', 'ws': 'taller'}):
            client = self.fresh(); params = self.begin(client)
            with self.during('remote_json', **claims): self.assertEqual(self.arrive(client, params).headers['location'], '/')
        self.logout(sub='persona:7'); self.assertEqual(self.reads(), GONE)
        self.come(self.fresh()); self.assertEqual(self.reads(), SEES)

    def test_with_its_own_app_only_that_company_is_left(self):
        with patch.dict(os.environ, {'BOTTIFACT_COLMENA_SPACES': 'taller,vecino=app-de-vecino'}):
            client = self.fresh(); params = self.begin(client)
            with self.during('remote_json', sub='persona:7', aud='app-de-vecino'): self.assertEqual(self.arrive(client, params).headers['location'], '/')

    def test_one_begun_before_the_update_still_ends(self):
        client = self.fresh(); params = self.begin(client)
        with self.store.db() as db: db.execute("UPDATE auth_challenges SET extra=json_remove(extra,'$.mark')")
        self.assertEqual(self.arrive(client, params).headers['location'], '/')

    def test_a_connection_left_waiting_counts_from_the_answer_of_colmena(self):
        client = self.fresh(); self.enter(client, sub='persona:30'); at = int(time.time()) - 400
        with self.store.db() as db: db.execute("UPDATE auth_challenges SET extra=json_set(extra,'$.checked',?) WHERE kind='colmena-link'", (at,))
        self.assertEqual(client.post('/api/auth/colmena/create', json={'id': client.get('/api/auth/colmena/pending').json()['id']}).status_code, 200)
        self.assertEqual([r['checked'] for t in ('identity_checks', 'colmena_sessions') for r in self.rows(t) if r['subject'] == 'persona:30'], [at, at])


class NoticeRateTests(DirectCase):
    def test_valid_notices_never_run_out(self):
        frozen = patch('portal.middleware.time.time', return_value=time.time()); frozen.start(); self.addCleanup(frozen.stop)
        server = TestClient(self.app, base_url=ORIGIN, headers={'cf-connecting-ip': '203.0.113.9'})
        self.assertEqual({self.logout(client=server, sub=f'persona:{n}', ws='taller').status_code for n in range(100, 220)}, {200})
        self.assertEqual(self.logout(client=server, sub='persona:7', ws='taller').status_code, 200); self.assertEqual(self.reads(), GONE)
        # Las demás escrituras de esa dirección conservan su tope, sin que los avisos lo gasten.
        tries = [server.post('/api/tokens', json={}, headers={'Origin': ORIGIN}).status_code for _ in range(91)]
        self.assertEqual((set(tries[:90]), tries[90]), ({401}, 429))
        self.assertEqual(self.logout(client=server, sub='persona:8', ws='taller').status_code, 200)

    def test_a_notice_is_small(self):
        self.assertEqual(self.logout('x' * colmena.LOGOUT_BODY).status_code, 413)
        chunks = lambda: iter([b'logout_token='] + [b'x' * 4096] * 5)
        self.assertEqual(TestClient(self.app, base_url=ORIGIN).post(colmena.LOGOUT, content=chunks()).status_code, 413)


class RequestFromTwoCompaniesTests(CompanyCase):
    def setUp(self):
        super().setUp()
        self.ana = self.born(); self.doc = self.publish(self.ana)
        # Una cuenta sin correo con una identidad en cada empresa; la de la otra empresa es la primera.
        self.beto = self.born('persona:80', 'vecino', name='Beto Gil')
        self.connect(self.beto, sub='persona:8', ws='taller')
        with self.store.db() as db: db.execute("UPDATE external_identities SET created=created-100 WHERE subject='persona:80'")

    def people(self): return [r['person'] for r in self.ana.get('/api/notifications').json()['requests']]

    def test_it_names_the_one_of_the_company_of_the_document(self):
        self.assertEqual(self.call('access-request', ORIGIN + '/a/' + self.doc, sub='persona:8').status_code, 200)
        self.assertEqual(self.people(), ['persona:8'])
        self.share(self.ana, self.doc, 'persona:8')
        self.assertEqual((self.beto.get('/api/artifacts/' + self.doc).status_code, self.people()), (200, []))

    def test_whoever_left_that_company_is_not_offered_with_another(self):
        self.call('access-request', ORIGIN + '/a/' + self.doc, sub='persona:8'); self.logout(sub='persona:8', ws='taller')
        self.assertEqual(self.people(), [])
        with self.store.db() as db: db.execute("UPDATE artifacts SET space='Personal' WHERE id=?", (self.doc,))
        self.assertEqual(self.people(), ['persona:80'])  # en Personal sirve cualquiera de las suyas


class PersonalShelfTests(DirectCase):
    def shelf(self, aid, name):
        with self.store.db() as db: db.execute('UPDATE artifacts SET space=? WHERE id=?', (name, aid))

    def test_a_document_in_personal_does_not_depend_on_the_company(self):
        made = self.beto.post('/api/artifacts', json={'title': 'Plan suelto', 'html': HTML.replace('informe-prueba', 'suelto')})
        self.assertEqual(made.status_code, 200, made.text); loose = made.json()['id']; self.share(self.beto, loose, 'persona:7')
        self.assertEqual([r['space'] for r in self.rows('artifacts') if r['id'] == loose], ['Personal'])
        for name in ('Personal', '  PERSONAL ', 'perſonal'):
            with self.subTest(name):
                self.shelf(self.doc, name); self.come(self.fresh()); self.assertEqual([self.reads(a) for a in (loose, self.doc)], [SEES, SEES])
                self.logout(sub='persona:7', ws='taller'); self.assertEqual([self.reads(a) for a in (loose, self.doc)], [SEES, SEES])
        # De vuelta en un estante de la empresa, vuelve a depender de ella.
        self.shelf(self.doc, 'Informes'); self.assertEqual(self.reads(), GONE)
        self.come(self.fresh()); self.assertEqual(self.reads(), SEES)

    def test_a_revision_that_names_no_shelf_does_not_move_it_there(self):
        self.logout(sub='persona:7', ws='taller'); self.assertEqual(self.reads(), GONE)
        doc = lambda: next(r for r in self.rows('artifacts') if r['id'] == self.doc)
        html = HTML.replace('informe-prueba', doc()['document_id']); version = doc()['current_version']
        for path, body in ((f'/api/artifacts/{self.doc}/versions', {'title': 'Plan', 'html': html + '<!-- 2 -->', 'mode': 'published'}),
                           ('/api/uploads', {'name': 'plan.html', 'data': base64.b64encode((html + '<!-- 3 -->').encode()).decode(), 'artifact': self.doc, 'mode': 'published'})):
            with self.subTest(path):
                response = self.beto.post(path, json={**body, 'expected_current': version}); self.assertEqual(response.status_code, 200, response.text)
                self.assertNotEqual(doc()['current_version'], version); version = doc()['current_version']
                self.assertEqual(doc()['space'], 'Informes'); self.assertEqual(self.reads(), GONE)
        # Un publicador ya instalado manda Personal sin que nadie lo elija; publicado de una vez o como borrador que se libera después.
        send = lambda n, **more: self.beto.post(f'/api/artifacts/{self.doc}/versions', json={'title': 'Plan', 'html': html + f'<!-- {n} -->', **more})
        self.assertEqual(send(5, space='Personal', mode='published').status_code, 200); self.assertEqual((doc()['space'], self.reads()), ('Informes', GONE))
        draft = send(6, space='Personal', mode='draft').json()['version']
        with self.store.db() as db: db.execute("UPDATE version_meta SET space='Personal' WHERE version=?", (draft,))  # un borrador de antes
        self.assertEqual(self.beto.post(f'/api/artifacts/{self.doc}/release', json={'version': draft, 'expected_current': doc()['current_version']}).status_code, 200)
        self.assertEqual((doc()['current_version'], doc()['space'], self.reads()), (draft, 'Informes', GONE))
        # Quien la envía sí puede llevarlo a otro estante, y su dueño a Personal.
        moved = self.beto.post(f'/api/artifacts/{self.doc}/versions', json={'title': 'Plan', 'space': 'Ventas', 'html': html + '<!-- 4 -->', 'mode': 'published'})
        self.assertEqual((moved.status_code, doc()['space']), (200, 'Ventas'))
        self.assertEqual(self.beto.patch(f'/api/artifacts/{self.doc}', json={'title': 'Plan', 'space': 'Personal'}).status_code, 200)
        self.assertEqual((doc()['space'], self.reads()), ('Personal', SEES))

    def test_both_places_use_the_same_definition(self):
        with self.store.db(read=True) as db:
            for name in ('Personal', ' personal\n', 'PERSONAL', 'perſonal', 'Personales', 'Informes', '', None):
                self.assertEqual(bool(db.execute('SELECT personal_shelf(?)', (name,)).fetchone()[0]), personal_shelf(name))


del SharedThenLeftTests

if __name__ == '__main__': unittest.main()
