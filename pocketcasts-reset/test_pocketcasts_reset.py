"""Unit tests for pocketcasts_reset. No network calls — the API is mocked."""

import unittest
from unittest import mock

import pocketcasts_reset as pcr


class LoginTests(unittest.TestCase):
    def test_returns_token_field(self):
        with mock.patch.object(pcr, "_post", return_value={"token": "abc"}) as post:
            self.assertEqual(pcr.login("e@x.com", "pw"), "abc")
        post.assert_called_once_with(
            pcr.LOGIN_URL, {"email": "e@x.com", "password": "pw", "scope": "webplayer"}
        )

    def test_falls_back_to_access_token(self):
        with mock.patch.object(pcr, "_post", return_value={"accessToken": "xyz"}):
            self.assertEqual(pcr.login("e@x.com", "pw"), "xyz")

    def test_raises_without_token(self):
        with mock.patch.object(pcr, "_post", return_value={}):
            with self.assertRaises(pcr.PocketCastsError):
                pcr.login("e@x.com", "pw")


class ListPodcastsTests(unittest.TestCase):
    def test_returns_podcast_list(self):
        podcasts = [{"uuid": "1", "title": "A"}, {"uuid": "2", "title": "B"}]
        with mock.patch.object(pcr, "_post", return_value={"podcasts": podcasts}):
            self.assertEqual(pcr.list_podcasts("tok"), podcasts)

    def test_raises_on_missing_field(self):
        with mock.patch.object(pcr, "_post", return_value={"unexpected": 1}):
            with self.assertRaises(pcr.PocketCastsError):
                pcr.list_podcasts("tok")


class ConfirmTests(unittest.TestCase):
    def test_accepts_exact_count(self):
        with mock.patch("builtins.input", return_value="3"):
            self.assertTrue(pcr.confirm(3))

    def test_rejects_wrong_count(self):
        with mock.patch("builtins.input", return_value="yes"):
            self.assertFalse(pcr.confirm(3))


class CredentialTests(unittest.TestCase):
    def test_prefers_env_vars(self):
        args = mock.Mock(email=None)
        env = {"POCKETCASTS_EMAIL": "e@x.com", "POCKETCASTS_PASSWORD": "pw"}
        with mock.patch.dict(pcr.os.environ, env, clear=True):
            self.assertEqual(pcr.get_credentials(args), ("e@x.com", "pw"))

    def test_cli_email_overrides_env(self):
        args = mock.Mock(email="cli@x.com")
        env = {"POCKETCASTS_PASSWORD": "pw"}
        with mock.patch.dict(pcr.os.environ, env, clear=True):
            self.assertEqual(pcr.get_credentials(args), ("cli@x.com", "pw"))


class RunTests(unittest.TestCase):
    def _args(self, **kw):
        defaults = {"email": None, "dry_run": False, "yes": True, "delay": 0}
        defaults.update(kw)
        return mock.Mock(**defaults)

    def test_dry_run_changes_nothing(self):
        podcasts = [{"uuid": "1", "title": "A"}]
        with (
            mock.patch.object(pcr, "get_credentials", return_value=("e", "p")),
            mock.patch.object(pcr, "login", return_value="tok"),
            mock.patch.object(pcr, "list_podcasts", return_value=podcasts),
            mock.patch.object(pcr, "unsubscribe") as unsub,
        ):
            code = pcr.run(self._args(dry_run=True))
        self.assertEqual(code, 0)
        unsub.assert_not_called()

    def test_real_run_unsubscribes_each(self):
        podcasts = [{"uuid": "1", "title": "A"}, {"uuid": "2", "title": "B"}]
        with (
            mock.patch.object(pcr, "get_credentials", return_value=("e", "p")),
            mock.patch.object(pcr, "login", return_value="tok"),
            mock.patch.object(pcr, "list_podcasts", return_value=podcasts),
            mock.patch.object(pcr, "unsubscribe") as unsub,
        ):
            code = pcr.run(self._args())
        self.assertEqual(code, 0)
        self.assertEqual(unsub.call_count, 2)
        unsub.assert_any_call("tok", "1")
        unsub.assert_any_call("tok", "2")

    def test_empty_account_is_noop(self):
        with (
            mock.patch.object(pcr, "get_credentials", return_value=("e", "p")),
            mock.patch.object(pcr, "login", return_value="tok"),
            mock.patch.object(pcr, "list_podcasts", return_value=[]),
            mock.patch.object(pcr, "unsubscribe") as unsub,
        ):
            code = pcr.run(self._args())
        self.assertEqual(code, 0)
        unsub.assert_not_called()

    def test_reports_failures_with_nonzero_exit(self):
        podcasts = [{"uuid": "1", "title": "A"}, {"uuid": "2", "title": "B"}]

        def flaky(_token, uuid):
            if uuid == "2":
                raise pcr.PocketCastsError("boom")

        with (
            mock.patch.object(pcr, "get_credentials", return_value=("e", "p")),
            mock.patch.object(pcr, "login", return_value="tok"),
            mock.patch.object(pcr, "list_podcasts", return_value=podcasts),
            mock.patch.object(pcr, "unsubscribe", side_effect=flaky),
        ):
            code = pcr.run(self._args())
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
