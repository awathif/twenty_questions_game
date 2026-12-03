import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from api import create_app
from twenty.settings import load_player_settings


class SetupApiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.settings_path = Path(self.temp_dir.name) / "settings.json"
        self.env_patch = patch.dict(os.environ, {
            "TWENTY_SETTINGS_PATH": str(self.settings_path),
            "OPENAI_API_KEY": "", "OPENAI_MODEL": "",
            "EMAIL_ADDRESS": "", "EMAIL_APP_PASSWORD": "",
        }, clear=False)
        self.env_patch.start()
        self.app = create_app(Path(self.temp_dir.name) / "game.sqlite3", session_secret="setup-test-secret")
        self.client = TestClient(self.app, base_url="http://127.0.0.1:3010", client=("127.0.0.1", 43123))

    def tearDown(self):
        self.client.close()
        self.env_patch.stop()
        self.temp_dir.cleanup()

    def test_status_never_returns_the_secret_key(self):
        response = self.client.get("/api/setup/status")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertFalse(response.json()["configured"])
        self.assertNotIn("api_key", response.json())

    def test_save_persists_key_and_email_is_optional(self):
        placeholder = "unit-test-placeholder-not-a-secret"
        response = self.client.post("/api/setup/save", json={
            "api_key": placeholder,
            "model": "gpt-4o-mini",
            "email": "",
            "app_password": "",
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertNotIn(placeholder, response.text)
        saved = load_player_settings()
        self.assertEqual(saved["OPENAI_API_KEY"], placeholder)
        self.assertNotIn("EMAIL_APP_PASSWORD", saved)

    def test_key_test_calls_validator_without_echoing_key(self):
        placeholder = "unit-test-placeholder-not-a-secret"
        with patch("api.verify_openai_key") as verify:
            response = self.client.post("/api/setup/test-key", json={
                "api_key": placeholder, "model": "gpt-4o-mini",
            })
        self.assertEqual(response.status_code, 200, response.text)
        verify.assert_called_once()
        self.assertNotIn(placeholder, response.text)

    def test_setup_routes_reject_non_loopback_clients(self):
        remote = TestClient(self.app, base_url="http://127.0.0.1:3010", client=("203.0.113.10", 43123))
        response = remote.get("/api/setup/status")
        self.assertEqual(response.status_code, 403)
        remote.close()


if __name__ == "__main__":
    unittest.main()
