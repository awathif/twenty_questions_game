import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from api import create_app
from database import DatabaseConfigurationError
from game_service import GameBackendUnavailable
from twenty import rules


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.app = create_app(Path(self.temp_dir.name) / "api.sqlite3", session_secret="test-secret", environment="development")
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        self.temp_dir.cleanup()

    def register(self, email="player@example.com", username="PlayerOne", password="secret-pass-1"):
        return self.client.post("/api/auth/register", json={
            "email": email, "username": username, "password": password,
        })

    def test_registration_creates_unique_player_id_and_authenticated_session(self):
        response = self.register()
        self.assertEqual(response.status_code, 201, response.text)
        self.assertRegex(response.json()["player_id"], r"^QST-[A-Z0-9]{4}-[A-Z0-9]{4}$")
        self.assertEqual(self.client.get("/api/auth/me").json()["email"], "player@example.com")

    def test_forgot_password_is_off_when_optional_mail_is_not_configured(self):
        self.register()
        with patch.dict(os.environ, {"EMAIL_ADDRESS": "", "EMAIL_APP_PASSWORD": ""}):
            response = self.client.post("/api/auth/forgot-password", json={"email": "player@example.com"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("Password reset is off", response.json()["message"])
        self.assertNotIn("reset_token", response.json())

    def test_password_reset_works_and_token_can_only_be_used_once(self):
        self.register()
        with patch.dict(os.environ, {"EMAIL_ADDRESS": "player@example.com", "EMAIL_APP_PASSWORD": "fake-app-password"}):
            requested = self.client.post("/api/auth/forgot-password", json={"email": "player@example.com"})
        self.assertEqual(requested.status_code, 200)
        token = requested.json()["reset_token"]
        reset = self.client.post("/api/auth/reset-password", json={
            "token": token, "password": "a-different-password",
        })
        self.assertEqual(reset.status_code, 200, reset.text)
        repeated = self.client.post("/api/auth/reset-password", json={
            "token": token, "password": "another-password",
        })
        self.assertEqual(repeated.status_code, 400)
        self.client.post("/api/auth/logout")
        login = self.client.post("/api/auth/login", json={
            "email": "player@example.com", "password": "a-different-password",
        })
        self.assertEqual(login.status_code, 200, login.text)

    def test_player_can_change_username_and_password(self):
        self.register()
        changed = self.client.patch("/api/account/username", json={"username": "NewPlayer"})
        self.assertEqual(changed.status_code, 200, changed.text)
        self.assertEqual(changed.json()["username"], "NewPlayer")
        password = self.client.patch("/api/account/password", json={
            "current_password": "secret-pass-1", "new_password": "new-secret-2",
        })
        self.assertEqual(password.status_code, 200, password.text)
        self.client.post("/api/auth/logout")
        self.assertEqual(self.client.post("/api/auth/login", json={
            "email": "player@example.com", "password": "new-secret-2",
        }).status_code, 200)

    def test_game_turn_is_saved_and_restored_after_api_restart(self):
        created = self.register()
        self.assertEqual(created.status_code, 201, created.text)
        game = self.client.post("/api/game/new")
        self.assertEqual(game.status_code, 200, game.text)
        public = game.json()
        self.assertNotIn("secret_id", public)
        self.assertIsNone(public["answer"])

        turn = self.client.post("/api/game/turn", json={
            "game_id": public["id"], "action": "guess", "text": "not a possible secret",
        })
        self.assertEqual(turn.status_code, 200, turn.text)
        self.assertEqual(turn.json()["used"], 1)
        self.assertEqual(self.client.get("/api/game/current").json()["game"]["used"], 1)

        reopened = create_app(self.app.state.database.path, session_secret="test-secret", environment="development")
        other_client = TestClient(reopened)
        other_client.cookies.set("twenty_session", self.client.cookies.get("twenty_session"))
        restored = other_client.get("/api/game/current")
        self.assertEqual(restored.status_code, 200, restored.text)
        self.assertEqual(restored.json()["game"]["history"][-1]["text"], "Nope, that's not it. Try harder.")
        other_client.close()

    def test_correct_guess_returns_win_state_and_updates_leaderboard(self):
        self.register()
        user_id = self.client.get("/api/auth/me").json()["id"]
        game = self.client.post("/api/game/new").json()
        saved = self.app.state.database.get_game(user_id, game["id"])
        answer = rules.BY_ID[saved["secret_id"]]["name"]
        result = self.client.post("/api/game/turn", json={
            "game_id": game["id"], "action": "guess", "text": answer,
        })
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["status"], "won")
        self.assertEqual(result.json()["answer"], answer)
        self.assertIn("Congratulations", result.json()["history"][-1]["text"])
        ranking = self.client.get("/api/leaderboard").json()
        self.assertEqual(ranking[0]["wins"], 1)

    def test_twentieth_wrong_guess_returns_lost_state_and_reveal(self):
        self.register()
        user_id = self.client.get("/api/auth/me").json()["id"]
        game = self.client.post("/api/game/new").json()
        for _ in range(20):
            result = self.client.post("/api/game/turn", json={
                "game_id": game["id"], "action": "guess", "text": "definitely not the answer",
            })
            self.assertEqual(result.status_code, 200, result.text)
        saved = self.app.state.database.get_game(user_id, game["id"])
        self.assertEqual(result.json()["status"], "lost")
        self.assertEqual(result.json()["used"], 20)
        self.assertEqual(result.json()["answer"], rules.BY_ID[saved["secret_id"]]["name"])
        self.assertIn("Out of questions", result.json()["history"][-1]["text"])

    def test_ai_host_configuration_error_is_returned_as_actionable_503(self):
        self.register()
        game_id = self.client.post("/api/game/new").json()["id"]
        with patch("game_service.answer_question", side_effect=GameBackendUnavailable("Set OPENAI_API_KEY and OPENAI_MODEL in .env.")):
            response = self.client.post("/api/game/turn", json={
                "game_id": game_id, "action": "ask", "text": "Is it alive?",
            })
        self.assertEqual(response.status_code, 503)
        self.assertIn("OPENAI_API_KEY", response.json()["detail"])

    def test_database_connection_error_is_exposed_as_clear_service_unavailable(self):
        app = create_app(session_secret="test-secret", environment="development")
        client = TestClient(app, raise_server_exceptions=False)
        with patch("api.Database", side_effect=DatabaseConfigurationError(
                "Could not connect to PostgreSQL. Check DB_USER and DB_PASSWORD.")):
            response = client.get("/api/leaderboard")
        self.assertEqual(response.status_code, 503)
        self.assertIn("DB_USER", response.json()["detail"])
        client.close()

    def test_database_schema_is_created_when_api_starts(self):
        with tempfile.TemporaryDirectory() as folder:
            database_path = Path(folder) / "startup.sqlite3"
            with patch.dict(os.environ, {"DB_DIALECT": "sqlite", "DATABASE_PATH": str(database_path)}):
                app = create_app(session_secret="startup-secret", environment="development")
                with TestClient(app):
                    self.assertTrue(database_path.exists())
                    connection = sqlite3.connect(database_path)
                    try:
                        tables = {row[0] for row in connection.execute(
                            "SELECT name FROM sqlite_master WHERE type='table'")}
                    finally:
                        connection.close()
                    self.assertTrue({"accounts", "games", "password_resets"}.issubset(tables))

    def test_installed_static_page_falls_back_for_client_routes(self):
        static_dir = Path(self.temp_dir.name) / "web"
        static_dir.mkdir()
        (static_dir / "index.html").write_text("root-shell", encoding="utf-8")
        (static_dir / "login").mkdir()
        (static_dir / "login" / "index.html").write_text("login-prerender", encoding="utf-8")
        static_app = create_app(Path(self.temp_dir.name) / "static.sqlite3", session_secret="test-secret", static_dir=static_dir)
        with TestClient(static_app) as client:
            response = client.get("/login")
        self.assertEqual(response.status_code, 200)
        self.assertIn("login-prerender", response.text)

    def test_leaderboard_is_public_and_empty_before_first_win(self):
        response = self.client.get("/api/leaderboard")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])


if __name__ == "__main__":
    unittest.main()
