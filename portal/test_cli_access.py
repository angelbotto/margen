"""Exercise sharing through the portable CLI and the real bearer-auth API."""

import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from portal import test_app as fixtures
from scripts import publish


class CLIAccessTests(unittest.TestCase):
    setUp = fixtures.PortalTests.setUp
    tearDown = fixtures.PortalTests.tearDown
    client = fixtures.PortalTests.client

    def agent(self, browser):
        user = browser.get('/api/session').json()['user']
        token = browser.post('/api/tokens', json={'label': 'CLI fixture'}).json()['token']
        client = TestClient(self.app, base_url=fixtures.ORIGIN,
                            headers={'Authorization': 'Bearer ' + token})
        return client, user, token

    def share(self, *args, browser=None, before_write=None):
        client, user, token = self.agent(browser or self.owner)
        config = Path(self.tmp.name) / 'cli-config.json'
        config.write_text(json.dumps({'server': fixtures.ORIGIN, 'token': token,
                                      'account': {'id': user['id'], 'email': user['email']}}))
        config.chmod(0o600)

        def transport(base, bearer, path, data=None, method=None):
            if method == 'PUT' and before_write:
                before_write()
            response = client.request(method or 'GET', path, json=data)
            if response.status_code >= 400:
                raise SystemExit(str(response.status_code) + ': ' + str(response.json()['detail']))
            return response.json()

        argv = ['publish.py', '--config', str(config), 'share', '--artifact-id', self.a['id'], *args]
        with patch('sys.argv', argv), patch.object(publish, 'request', side_effect=transport), \
                patch('sys.stdout', new_callable=io.StringIO) as output:
            publish.main()
        return json.loads(output.getvalue())

    def test_cli_public_unlisted_private_preserve_identity_and_grants(self):
        original = self.owner.get(self.path).json()
        self.share('--email', 'other@example.com', '--role', 'editor')
        self.share('--domain', 'team.example', '--role', 'commenter')
        for visibility in ('public', 'unlisted'):
            saved = self.share('--visibility', visibility)
            self.assertEqual(saved['visibility'], visibility)
            self.assertEqual(saved['grants'], [{'email': 'other@example.com', 'role': 'editor'}])
            self.assertEqual(saved['domain_grants'], [{'domain': 'team.example', 'role': 'commenter'}])
            self.assertEqual(self.guest.get(self.path + '/render').status_code, 200)
            current = self.owner.get(self.path).json()
            self.assertEqual(current['document_id'], original['document_id'])
            self.assertEqual(current['versions'], original['versions'])
            self.assertEqual(current['current_version'], original['current_version'])
            listing = self.other.get('/api/artifacts?view=public').json()['artifacts']
            self.assertEqual(any(a['id'] == self.a['id'] for a in listing), visibility == 'public')
        saved = self.share('--visibility', 'private')
        self.assertEqual(saved['grants'], [])
        self.assertEqual(saved['domain_grants'], [])
        self.assertEqual(self.guest.get(self.path).status_code, 404)
        self.assertEqual(self.other.get(self.path).status_code, 404)

    def test_cli_editor_cannot_change_access_and_api_cannot_bypass_check(self):
        self.share('--email', 'other@example.com', '--role', 'editor')
        with self.assertRaisesRegex(SystemExit, 'Only the owner'):
            self.share('--visibility', 'public', browser=self.other)
        editor, _, _ = self.agent(self.other)
        self.assertEqual(editor.put(self.path + '/access', json={'visibility': 'public'}).status_code, 404)
        self.share('--remove-email', 'other@example.com')
        self.assertEqual(editor.put(self.path + '/access', json={'visibility': 'public'}).status_code, 404)

    def test_cli_conflict_does_not_restore_revoked_audience(self):
        self.share('--email', 'other@example.com', '--role', 'viewer')

        def revoke():
            response = self.owner.put(self.path + '/access', json={'visibility': 'private'})
            self.assertEqual(response.status_code, 200)

        with self.assertRaisesRegex(SystemExit, '409'):
            self.share('--visibility', 'public', before_write=revoke)
        saved = self.owner.get(self.path).json()
        self.assertEqual(saved['visibility'], 'private')
        self.assertEqual(saved['grants'], [])

    def test_bearer_public_creation_and_revocation(self):
        agent, _, _ = self.agent(self.owner)
        response = agent.post('/api/artifacts', json={'title': 'Public agent fixture',
                              'html': fixtures.HTML.replace('informe-prueba', 'agent-public'),
                              'visibility': 'public'})
        self.assertEqual(response.status_code, 200)
        path = '/api/artifacts/' + response.json()['id']
        self.assertEqual(self.guest.get(path + '/render').status_code, 200)
        default = agent.post('/api/artifacts', json={'title': 'Private by default',
                             'html': fixtures.HTML.replace('informe-prueba', 'agent-private')})
        self.assertEqual(default.json()['visibility'], 'private')
        key = self.owner.get('/api/tokens').json()['tokens'][0]['hash']
        self.owner.delete('/api/tokens/' + key)
        self.assertEqual(agent.put(path + '/access', json={'visibility': 'private'}).status_code, 401)

    def test_cookie_csrf_and_unverified_or_unknown_tokens_stay_rejected(self):
        self.assertEqual(self.owner.put(self.path + '/access', headers={'Origin': 'https://evil.test'},
                                       json={'visibility': 'public'}).status_code, 403)
        agent, user, _ = self.agent(self.other)
        with self.store.db() as db:
            db.execute('UPDATE users SET verified=0 WHERE id=?', (user['id'],))
        self.assertEqual(agent.put(self.path + '/access', json={'visibility': 'public'}).status_code, 401)
        self.assertEqual(self.guest.put(self.path + '/access',
                         headers={'Authorization': 'Bearer unknown-connector-fixture'},
                         json={'visibility': 'public'}).status_code, 401)

    def test_assignment_connector_cannot_manage_access_or_create_public_artifacts(self):
        response = self.owner.post('/api/creator/connectors', json={
            'label': 'Scoped test connector', 'agent': 'Codex', 'device': 'fixture'})
        self.assertEqual(response.status_code, 200)
        connector = TestClient(self.app, base_url=fixtures.ORIGIN,
                              headers={'Authorization': 'Bearer ' + response.json()['token']})
        self.assertEqual(connector.put(self.path + '/access', json={'visibility': 'public'}).status_code, 401)
        self.assertEqual(connector.post('/api/artifacts', json={
            'title': 'Not allowed', 'html': fixtures.HTML, 'visibility': 'public'}).status_code, 401)

    def test_admin_token_management_is_audited_and_drafts_remain_private(self):
        with patch.dict('os.environ', {'BOTTIFACT_ADMIN_EMAILS': 'other@example.com'}):
            saved = self.share('--visibility', 'public', browser=self.other)
        self.assertEqual(saved['visibility'], 'public')
        actor = self.other.get('/api/session').json()['user']['id']
        with self.store.db() as db:
            audit = db.execute('SELECT actor,action FROM audit WHERE artifact=? ORDER BY rowid DESC',
                               (self.a['id'],)).fetchone()
        self.assertEqual((audit['actor'], audit['action']), (actor, 'access:public'))
        draft = self.owner.post(self.path + '/versions', json={
            'title': 'Private draft', 'html': fixtures.HTML + '<p>Draft only</p>', 'mode': 'draft'}).json()
        self.assertEqual(self.guest.get(self.path + '/render?version=' + draft['version']).status_code, 404)
        self.assertNotIn('Draft only', self.guest.get(self.path + '/render').text)


if __name__ == '__main__':
    unittest.main()
