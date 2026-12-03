"""Small SQLite persistence layer for accounts, resets, and game snapshots."""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
import os
import secrets
import sqlite3
import string
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from twenty.settings import get_setting, player_data_dir


ROOT = Path(__file__).resolve().parent


class DuplicateAccount(ValueError):
    """An email, username, or player ID is already registered."""


class InvalidResetToken(ValueError):
    """A reset token is missing, expired, or has already been used."""


class DatabaseConfigurationError(RuntimeError):
    """Database connection settings are missing or invalid."""


class _SQLiteDatabase:
    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=15)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 15000")
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as conn, conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS accounts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    player_id TEXT NOT NULL UNIQUE,
                    email TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    username TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    password_hash TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );
                CREATE TRIGGER IF NOT EXISTS accounts_player_id_immutable
                BEFORE UPDATE OF player_id ON accounts
                WHEN OLD.player_id <> NEW.player_id
                BEGIN
                    SELECT RAISE(ABORT, 'player_id is immutable');
                END;
                CREATE TABLE IF NOT EXISTS games (
                    id TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                    secret_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    used INTEGER NOT NULL DEFAULT 0,
                    state_json TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS games_user_updated ON games(user_id, updated_at DESC);
                CREATE TABLE IF NOT EXISTS password_resets (
                    token_hash TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                    expires_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS reset_user ON password_resets(user_id);
            """)

    @staticmethod
    def _account(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        return {key: row[key] for key in row.keys()}

    def create_user(self, email: str, username: str, password_hash: str) -> dict[str, Any]:
        email = email.strip().lower()
        username = username.strip()
        alphabet = string.ascii_uppercase + string.digits
        with closing(self._connect()) as conn, conn:
            for _ in range(8):
                player_id = f"QST-{''.join(secrets.choice(alphabet) for _ in range(4))}-{''.join(secrets.choice(alphabet) for _ in range(4))}"
                try:
                    cursor = conn.execute(
                        "INSERT INTO accounts(player_id,email,username,password_hash,created_at) VALUES(?,?,?,?,?)",
                        (player_id, email, username, password_hash, int(time.time())),
                    )
                    row = conn.execute("SELECT * FROM accounts WHERE id=?", (cursor.lastrowid,)).fetchone()
                    return self._account(row) or {}
                except sqlite3.IntegrityError as error:
                    if conn.execute("SELECT 1 FROM accounts WHERE email=? COLLATE NOCASE", (email,)).fetchone():
                        raise DuplicateAccount("An account with this email already exists.") from error
                    if conn.execute("SELECT 1 FROM accounts WHERE username=? COLLATE NOCASE", (username,)).fetchone():
                        raise DuplicateAccount("That username is already taken.") from error
                    if conn.execute("SELECT 1 FROM accounts WHERE player_id=?", (player_id,)).fetchone():
                        continue
                    raise
        raise DuplicateAccount("Could not allocate a unique player ID; try again.")

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        with closing(self._connect()) as conn, conn:
            return self._account(conn.execute("SELECT * FROM accounts WHERE email=? COLLATE NOCASE", (email.strip(),)).fetchone())

    def get_user(self, user_id: int) -> dict[str, Any] | None:
        with closing(self._connect()) as conn, conn:
            return self._account(conn.execute("SELECT * FROM accounts WHERE id=?", (user_id,)).fetchone())

    def update_username(self, user_id: int, username: str) -> dict[str, Any]:
        try:
            with closing(self._connect()) as conn, conn:
                conn.execute("UPDATE accounts SET username=? WHERE id=?", (username.strip(), user_id))
                row = conn.execute("SELECT * FROM accounts WHERE id=?", (user_id,)).fetchone()
                if row is None:
                    raise LookupError("Account not found.")
                return self._account(row) or {}
        except sqlite3.IntegrityError as error:
            raise DuplicateAccount("That username is already taken.") from error

    def update_password(self, user_id: int, password_hash: str) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute("UPDATE accounts SET password_hash=? WHERE id=?", (password_hash, user_id))
            conn.execute("DELETE FROM password_resets WHERE user_id=?", (user_id,))

    def store_reset_token(self, user_id: int, raw_token: str, expires_at: int) -> None:
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        with closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM password_resets WHERE user_id=?", (user_id,))
            conn.execute("INSERT INTO password_resets(token_hash,user_id,expires_at) VALUES(?,?,?)",
                         (token_hash, user_id, expires_at))

    def consume_reset_token(self, raw_token: str, now: int | None = None) -> int:
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        current = int(time.time()) if now is None else now
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT user_id,expires_at FROM password_resets WHERE token_hash=?", (token_hash,)).fetchone()
            if row is None or row["expires_at"] <= current:
                conn.execute("DELETE FROM password_resets WHERE token_hash=?", (token_hash,))
                raise InvalidResetToken("This reset link is invalid or expired.")
            conn.execute("DELETE FROM password_resets WHERE token_hash=?", (token_hash,))
            return int(row["user_id"])

    def save_game(self, user_id: int, game: dict[str, Any]) -> None:
        state = dict(game)
        game_id = str(state["id"])
        secret_id = str(state["secret_id"])
        status = str(state["status"])
        used = int(state.get("used", 0))
        now = int(time.time())
        with closing(self._connect()) as conn, conn:
            conn.execute("""
                INSERT INTO games(id,user_id,secret_id,status,used,state_json,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET status=excluded.status, used=excluded.used,
                    state_json=excluded.state_json, updated_at=excluded.updated_at
                WHERE games.user_id=excluded.user_id
            """, (game_id, user_id, secret_id, status, used,
                  json.dumps(state, ensure_ascii=False), now, now))

    @staticmethod
    def _game(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        return {"id": row["id"], "user_id": row["user_id"], "secret_id": row["secret_id"],
                "status": row["status"], "used": row["used"], "state": json.loads(row["state_json"]),
                "created_at": row["created_at"], "updated_at": row["updated_at"]}

    def get_game(self, user_id: int, game_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as conn, conn:
            row = conn.execute("SELECT * FROM games WHERE user_id=? AND id=?", (user_id, game_id)).fetchone()
            return self._game(row)

    def get_current_game(self, user_id: int) -> dict[str, Any] | None:
        with closing(self._connect()) as conn, conn:
            row = conn.execute("SELECT * FROM games WHERE user_id=? ORDER BY updated_at DESC LIMIT 1", (user_id,)).fetchone()
            return self._game(row)

    def leaderboard(self, limit: int = 50) -> list[dict[str, Any]]:
        with closing(self._connect()) as conn, conn:
            rows = conn.execute("""
                SELECT a.player_id, a.username, COUNT(g.id) AS wins,
                       COALESCE(SUM(g.used),0) AS questions_used
                FROM accounts a JOIN games g ON g.user_id=a.id
                WHERE g.status='won'
                GROUP BY a.id
                ORDER BY wins DESC, questions_used ASC, a.username COLLATE NOCASE ASC
                LIMIT ?
            """, (limit,)).fetchall()
            return [dict(row) for row in rows]


class Database:
    """Select PostgreSQL from .env DB settings, otherwise use SQLite."""

    def __init__(self, path: str | Path | None = None):
        load_dotenv(ROOT / ".env")
        configured_dialect = str(get_setting("DB_DIALECT", "") or "").strip().lower()
        url = str(get_setting("DATABASE_URL", "") or get_setting("POSTGRES_URL", "") or "").strip()
        host = str(get_setting("DB_HOST", "") or "").strip()
        name = str(get_setting("DB_NAME", "") or "").strip()

        if path is None and configured_dialect not in {"", "sqlite", "postgres", "postgresql"}:
            raise DatabaseConfigurationError("DB_DIALECT must be sqlite or postgresql.")

        use_postgres = path is None and configured_dialect in {"postgres", "postgresql"}
        use_postgres = use_postgres or (path is None and configured_dialect != "sqlite" and (
            url.startswith(("postgres://", "postgresql://", "postgresql+psycopg://")) or (host and name)
        ))
        if use_postgres:
            self.dialect = "postgresql"
            self.path = None
        else:
            configured_path = path or get_setting("DATABASE_PATH") or (player_data_dir() / "game.sqlite3")
            self.dialect = "sqlite"
            self.path = Path(configured_path).expanduser().resolve()
        self._impl = None
        self._initialize()

    def _initialize(self) -> None:
        if self.dialect == "postgresql":
            from postgres_database import PostgresDatabase
            self._impl = PostgresDatabase()
        else:
            self._impl = _SQLiteDatabase(self.path)

    def __getattr__(self, name: str):
        implementation = self.__dict__.get("_impl")
        if implementation is None:
            raise AttributeError(name)
        return getattr(implementation, name)

