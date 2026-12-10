"""The portable sharing command preserves personal grants and explicit scope."""

import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import publish


class ShareTests(unittest.TestCase):
    def run_share(self, *args, supported=True, overrides=None, conflict=False):
        current = {
            "permissions": {"manage": True},
            "visibility": "private",
            "comments": "reviewers",
            "guests": False,
            "grants": [{"email": "person@example.com", "role": "editor"}],
            "domain_grants": [{"domain": "existing.example", "role": "viewer"}],
            "access_revision": "access-revision-1",
        }
        current.update(overrides or {})
        if not supported:
            current.pop("domain_grants")
        calls = []
        self.calls = calls

        def request(base, token, path, data=None, method=None):
            if path == "/api/session":
                return {"user": {"id": "owner", "email": "owner@example.com", "verified": True}}
            if data is not None:
                self.assertEqual(path, '/api/artifacts/' + 'a' * 32 + '/access')
                self.assertEqual(method, 'PUT')
                calls.append(copy.deepcopy(data))
                if conflict:
                    raise SystemExit('409: permissions changed')
                current.update(data)
                if current["visibility"] == "private":
                    current.update(grants=[], domain_grants=[])
                return {"ok": True}
            return copy.deepcopy(current)

        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / "portal.json"
            config.write_text(
                json.dumps(
                    {"server": "https://portal.example", "token": "fixture-only", "account": {"id": "owner", "email": "owner@example.com"}}
                )
            )
            config.chmod(0o600)
            argv = [
                "publish.py",
                "--config",
                str(config),
                "share",
                "--artifact-id",
                "a" * 32,
                *args,
            ]
            with patch("sys.argv", argv), patch.object(
                publish, "request", side_effect=request
            ), patch("sys.stdout", new_callable=io.StringIO) as output:
                publish.main()
                self.saved = json.loads(output.getvalue())
        return calls

    def test_additive_share_normalizes_and_preserves_personal_grants(self):
        [body] = self.run_share("--domain", "@TIKIN.IS", "--role", "commenter")
        self.assertEqual(body["visibility"], "invited")
        self.assertEqual(
            body["grants"], [{"email": "person@example.com", "role": "editor"}]
        )
        self.assertEqual(
            body["domain_grants"],
            [
                {"domain": "existing.example", "role": "viewer"},
                {"domain": "tikin.is", "role": "commenter"},
            ],
        )

    def test_removal_and_invalid_requests(self):
        [body] = self.run_share("--remove-domain", "existing.example")
        self.assertEqual(body["domain_grants"], [])
        for args in [
            ("--domain", "*.example.com"),
            ("--domain", "tikin.is", "--visibility", "private"),
            ("--domain", "tikin.is", "--remove-domain", "tikin.is"),
        ]:
            with self.subTest(args=args), self.assertRaises(SystemExit):
                self.run_share(*args)
        with self.assertRaises(SystemExit):
            self.run_share("--domain", "tikin.is", supported=False)

    def test_public_and_unlisted_preserve_other_access_settings(self):
        for visibility in ('public', 'unlisted'):
            with self.subTest(visibility=visibility):
                [body] = self.run_share('--visibility', visibility)
                self.assertEqual(body['visibility'], visibility)
                self.assertEqual(body['grants'], [{'email': 'person@example.com', 'role': 'editor'}])
                self.assertEqual(body['domain_grants'], [{'domain': 'existing.example', 'role': 'viewer'}])
                self.assertEqual(body['comments'], 'reviewers')
                self.assertFalse(body['guests'])
                self.assertEqual(body['expected_access'], 'access-revision-1')
                for key in ('visibility', 'grants', 'domain_grants', 'comments', 'guests'):
                    self.assertEqual(self.saved[key], body[key])

    def test_individual_editor_and_revocation(self):
        [body] = self.run_share('--email', ' New@Example.com ', '--role', 'editor')
        self.assertEqual(body['visibility'], 'invited')
        self.assertEqual(body['grants'], [
            {'email': 'new@example.com', 'role': 'editor'},
            {'email': 'person@example.com', 'role': 'editor'},
        ])
        [body] = self.run_share('--remove-email', 'PERSON@example.com', overrides={'visibility': 'invited'})
        self.assertEqual(body['grants'], [])
        self.assertEqual(len(body['domain_grants']), 1)

    def test_existing_role_is_updated_without_duplicate(self):
        [body] = self.run_share('--email', 'PERSON@example.com', '--role', 'viewer')
        self.assertEqual(body['grants'], [{'email': 'person@example.com', 'role': 'viewer'}])

    def test_repeated_people_and_domains(self):
        [body] = self.run_share('--email', 'one@example.com', '--email', 'two@example.com', '--domain', 'team.example', '--role', 'viewer')
        self.assertEqual(len(body['grants']), 3)
        self.assertEqual(len(body['domain_grants']), 2)

    def test_additions_preserve_public_unless_explicitly_restricted(self):
        for visibility in ('public', 'unlisted'):
            for option, value in (('--email', 'new@example.com'), ('--domain', 'new.example')):
                with self.subTest(visibility=visibility, option=option):
                    [body] = self.run_share(option, value, overrides={'visibility': visibility})
                    self.assertEqual(body['visibility'], visibility)
                    [body] = self.run_share(option, value, '--visibility', 'invited', overrides={'visibility': visibility})
                    self.assertEqual(body['visibility'], 'invited')

    def test_private_clears_all_grants(self):
        [body] = self.run_share('--visibility', 'private', overrides={'visibility': 'public'})
        self.assertEqual(body['grants'], [])
        self.assertEqual(body['domain_grants'], [])
        self.assertEqual(self.saved['grants'], [])

    def test_comment_changes_preserve_visibility_and_audience(self):
        [body] = self.run_share('--comments', 'readers', '--guests', 'yes', overrides={'visibility': 'invited'})
        self.assertEqual(body['visibility'], 'invited')
        self.assertEqual(body['comments'], 'readers')
        self.assertTrue(body['guests'])
        self.assertEqual(len(body['grants']), 1)
        self.assertEqual(len(body['domain_grants']), 1)
        [body] = self.run_share('--guests', 'no', overrides={'guests': True, 'comments': 'readers', 'visibility': 'public'})
        self.assertFalse(body['guests'])
        self.assertEqual(body['comments'], 'readers')
        self.assertEqual(body['visibility'], 'public')

    def test_invalid_people_and_domain_editor_never_write(self):
        for args in [
            ('--email', 'not-an-email'),
            ('--remove-email', 'one@example.com\nInjected'),
            ('--email', 'one@example.com', '--remove-email', 'ONE@example.com'),
            ('--email', 'one@example.com', '--visibility', 'private'),
            ('--domain', 'example.com', '--role', 'editor'),
            ('--email', 'one@example.com', '--domain', 'example.com', '--role', 'editor'),
            ('--role', 'editor'),
        ]:
            with self.subTest(args=args), self.assertRaises(SystemExit):
                self.run_share(*args)
            self.assertEqual(self.calls, [])

    def test_manager_required_and_conflicts_are_not_retried(self):
        with self.assertRaisesRegex(SystemExit, 'Only the owner'):
            self.run_share('--visibility', 'public', overrides={'permissions': {'manage': False}})
        self.assertEqual(self.calls, [])
        with self.assertRaisesRegex(SystemExit, '409'):
            self.run_share('--visibility', 'public', conflict=True)
        self.assertEqual(len(self.calls), 1)

    def test_audience_limits_fail_before_write(self):
        people = [{'email': f'person{i}@example.com', 'role': 'viewer'} for i in range(100)]
        domains = [{'domain': f'domain{i}.example', 'role': 'viewer'} for i in range(25)]
        for args, overrides in [
            (('--email', 'extra@example.com'), {'grants': people}),
            (('--domain', 'extra.example'), {'domain_grants': domains}),
        ]:
            with self.subTest(args=args), self.assertRaisesRegex(SystemExit, 'Maximum'):
                self.run_share(*args, overrides=overrides)
            self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
