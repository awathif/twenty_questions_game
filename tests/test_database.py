import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from database import Database, DuplicateAccount, InvalidResetToken


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.temp_dir.name) / "test.sqlite3")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_account_gets_unique_player_id_and_duplicate_email_is_rejected(self):
        user = self.db.create_user("one@example.com", "FirstPlayer", "hash")
        other = self.db.create_user("two@example.com", "SecondPlayer", "hash")
        self.assertRegex(user["player_id"], r"^QST-[A-Z0-9]{4}-[A-Z0-9]{4}$")
        self.assertNotEqual(user["player_id"], other["player_id"])
        with self.assertRaises(DuplicateAccount):
            self.db.create_user("one@example.com", "OtherName", "hash")

    def test_player_id_is_immutable_at_database_level(self):
        user = self.db.create_user("one@example.com", "FirstPlayer", "hash")
        connection = self.db._impl._connect()
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("UPDATE accounts SET player_id=? WHERE id=?", ("QST-ZZZZ-9999", user["id"]))
        finally:
            connection.close()
        self.assertEqual(self.db.get_user(user["id"])["player_id"], user["player_id"])

    def test_game_state_survives_database_reopen(self):
        user = self.db.create_user("one@example.com", "FirstPlayer", "hash")
        game = {"id": "game-1", "secret_id": "moon", "status": "playing",
                "used": 3, "history": [{"who": "you", "text": "Is it in space?"}]}
        self.db.save_game(user["id"], game)
        reopened = Database(self.db.path)
        self.assertEqual(reopened.get_current_game(user["id"])["state"], game)

    def test_password_reset_token_is_one_time_and_expiring(self):
        user = self.db.create_user("one@example.com", "FirstPlayer", "hash")
        raw_token = "a-long-random-reset-token"
        self.db.store_reset_token(user["id"], raw_token, expires_at=4_000_000_000)
        self.assertEqual(self.db.consume_reset_token(raw_token, now=3_000_000_000), user["id"])
        with self.assertRaises(InvalidResetToken):
            self.db.consume_reset_token(raw_token, now=3_000_000_000)

    def test_expired_password_reset_token_is_rejected(self):
        user = self.db.create_user("one@example.com", "FirstPlayer", "hash")
        self.db.store_reset_token(user["id"], "expired-token", expires_at=10)
        with self.assertRaises(InvalidResetToken):
            self.db.consume_reset_token("expired-token", now=11)

    def test_leaderboard_ranks_by_wins_then_fewest_questions(self):
        first = self.db.create_user("one@example.com", "FirstPlayer", "hash")
        second = self.db.create_user("two@example.com", "SecondPlayer", "hash")
        self.db.save_game(first["id"], {"id": "a", "secret_id": "moon", "status": "won", "used": 4, "history": []})
        self.db.save_game(first["id"], {"id": "b", "secret_id": "moon", "status": "won", "used": 8, "history": []})
        self.db.save_game(second["id"], {"id": "c", "secret_id": "moon", "status": "won", "used": 3, "history": []})
        self.assertEqual([row["username"] for row in self.db.leaderboard()],
                         ["FirstPlayer", "SecondPlayer"])
        self.assertEqual([row["wins"] for row in self.db.leaderboard()], [2, 1])


class DatabaseConfigurationTests(unittest.TestCase):
    def test_installed_sqlite_mode_overrides_developer_postgres_settings(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = {
                "DB_DIALECT": "sqlite", "DB_HOST": "pg.example.invalid", "DB_NAME": "twenty_test",
                "DATABASE_PATH": str(Path(folder) / "embedded.sqlite3"),
            }
            with patch.dict(os.environ, settings):
                with patch.object(Database, "_initialize"):
                    database = Database()
        self.assertEqual(database.dialect, "sqlite")
        self.assertEqual(database.path, Path(folder) / "embedded.sqlite3")

    def test_default_sqlite_path_uses_the_player_data_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = {
                "DB_DIALECT": "", "DB_HOST": "", "DB_NAME": "", "DATABASE_URL": "",
                "POSTGRES_URL": "", "DATABASE_PATH": "", "TWENTY_DATA_DIR": folder,
            }
            with patch.dict(os.environ, settings):
                with patch.object(Database, "_initialize"):
                    database = Database()
        self.assertEqual(database.dialect, "sqlite")
        self.assertEqual(database.path, Path(folder) / "game.sqlite3")

    def test_postgres_env_selects_postgres_without_sqlite_path(self):
        settings = {
            "DB_HOST": "pg.example.invalid", "DB_PORT": "5433", "DB_NAME": "twenty_test",
            "DB_USER": "game_user", "DB_PASSWORD": "fake-test-secret",
            "DATABASE_URL": "", "DATABASE_PATH": "",
        }
        with patch.dict(os.environ, settings):
            with patch.object(Database, "_initialize"):
                database = Database()
        self.assertEqual(database.dialect, "postgresql")
        self.assertIsNone(database.path)

    def test_postgres_schema_file_covers_accounts_games_and_password_resets(self):
        schema = (Path(__file__).resolve().parents[1] / "schema.sql").read_text(encoding="utf-8").lower()
        for token in ("create table if not exists accounts", "create table if not exists games",
                      "create table if not exists password_resets", "create unique index", "lower(username)"):
            with self.subTest(token=token):
                self.assertIn(token, schema)


if __name__ == "__main__":
    unittest.main()
