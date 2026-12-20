import json
import tempfile
import unittest
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken
from garmin_session import session, encrypt_token, validate_token
from sync_health import error_status

BASE = {"di_token": "test-access", "di_refresh_token": "test-refresh", "di_client_id": "test-client"}

class FakeGarmin:
    def __init__(self):
        self.client = self
        self.token = None
    def login(self, raw):
        self.token = json.loads(raw)
    def dumps(self):
        return json.dumps(self.token)

class SessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "session.enc"
        self.key = Fernet.generate_key()
        self.path.write_bytes(encrypt_token(json.dumps(BASE), self.key))
        self.initial = self.path.read_bytes()

    def token(self):
        return validate_token(Fernet(self.key).decrypt(self.path.read_bytes()))

    def test_unchanged_session(self):
        with session(self.path, self.key, FakeGarmin) as g:
            self.assertEqual(g.token, BASE)
        self.assertEqual(self.path.read_bytes(), self.initial)

    def test_rotation(self):
        with session(self.path, self.key, FakeGarmin) as g:
            g.token["di_refresh_token"] = "rotated-test-token"
        self.assertEqual(self.token()["di_refresh_token"], "rotated-test-token")
        self.assertNotIn(b"rotated-test-token", self.path.read_bytes())

    def test_rotation_survives_api_error(self):
        with self.assertRaises(RuntimeError):
            with session(self.path, self.key, FakeGarmin) as g:
                g.token["di_refresh_token"] = "rotated"
                raise RuntimeError("simulated API failure")
        self.assertEqual(self.token()["di_refresh_token"], "rotated")

    def test_rotation_survives_login_error(self):
        class LoginError(FakeGarmin):
            def login(self, raw):
                super().login(raw)
                self.token["di_token"] = "rotated-access"
                raise RuntimeError("profile request failed")
        with self.assertRaises(RuntimeError):
            with session(self.path, self.key, LoginError):
                self.fail("login failed")
        self.assertEqual(self.token()["di_token"], "rotated-access")

    def test_cleared_session_does_not_replace(self):
        with session(self.path, self.key, FakeGarmin) as g:
            g.token = {}
        self.assertEqual(self.path.read_bytes(), self.initial)

    def test_invalid_key_never_calls_garmin(self):
        with self.assertRaises(InvalidToken):
            with session(self.path, Fernet.generate_key(), lambda: self.fail("network")):
                self.fail("should not enter")

    def test_legacy_token_rejected(self):
        with self.assertRaises(ValueError):
            encrypt_token('{"oauth1_token":"old"}', self.key)

    def test_modern_errors(self):
        class GarminConnectTooManyRequestsError(Exception):
            pass
        class GarminConnectAuthenticationError(Exception):
            pass
        self.assertEqual(error_status(GarminConnectTooManyRequestsError()), "http_429")
        self.assertEqual(error_status(GarminConnectAuthenticationError()), "http_401")

if __name__ == "__main__":
    unittest.main()
