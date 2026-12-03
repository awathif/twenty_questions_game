"""PostgreSQL persistence implementation used when DB_HOST/DB_NAME are set."""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
import os
import secrets
import string
import time
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

from database import DuplicateAccount, InvalidResetToken, DatabaseConfigurationError

ROOT = Path(__file__).resolve().parent


def split_schema_sql(schema: str) -> list[str]:
    """Split simple DDL statements while ignoring comment lines with semicolons."""
    source = "\n".join(line for line in schema.splitlines() if not line.lstrip().startswith("--"))
    return [statement.strip() for statement in source.split(";") if statement.strip()]


class PostgresDatabase:
    dialect = "postgresql"
    path = None

    def __init__(self):
        self.url = os.getenv("DATABASE_URL", "").strip() or os.getenv("POSTGRES_URL", "").strip()
        self.config: dict[str, Any] = {}
        if not self.url:
            self.config = {
                "host": os.getenv("DB_HOST", "").strip(),
                "port": int(os.getenv("DB_PORT", "5432") or "5432"),
                "dbname": os.getenv("DB_NAME", "").strip(),
            }
            user = os.getenv("DB_USER", "").strip()
            password = os.getenv("DB_PASSWORD", "")
            if user:
                self.config["user"] = user
            if password:
                self.config["password"] = password
        self._initialize()

    def _connect(self):
        options = {"connect_timeout": 8, "row_factory": dict_row}
        try:
            if self.url:
                url = self.url.replace("postgresql+psycopg://", "postgresql://", 1)
                return psycopg.connect(url, **options)
            return psycopg.connect(**self.config, **options)
        except psycopg.OperationalError as error:
            raise DatabaseConfigurationError(
                "Could not connect to PostgreSQL. Check DB_HOST, DB_PORT, DB_NAME, DB_USER, and DB_PASSWORD in .env."
            ) from error

    def _initialize(self) -> None:
        schema = (ROOT / "schema.sql").read_text(encoding="utf-8")
        with closing(self._connect()) as conn, conn:
            for statement in split_schema_sql(schema):
                conn.execute(statement)

    @staticmethod
    def _account(row: dict[str, Any] | None) -> dict[str, Any] | None:
        return dict(row) if row is not None else None

    def create_user(self, email: str, username: str, password_hash: str) -> dict[str, Any]:
        email = email.strip().lower()
        username = username.strip()
        alphabet = string.ascii_uppercase + string.digits
        with closing(self._connect()) as conn, conn:
            for _ in range(8):
                player_id = f"QST-{''.join(secrets.choice(alphabet) for _ in range(4))}-{''.join(secrets.choice(alphabet) for _ in range(4))}"
                try:
                    row = conn.execute("""
                        INSERT INTO accounts(player_id,email,username,password_hash,created_at)
                        VALUES(%s,%s,%s,%s,%s)
                        ON CONFLICT(player_id) DO NOTHING
                        RETURNING *
                    """, (player_id, email, username, password_hash, int(time.time()))).fetchone()
                    if row is None:
                        continue
                    return self._account(row) or {}
                except psycopg.errors.UniqueViolation as error:
                    constraint = error.diag.constraint_name or ""
                    if "email" in constraint:
                        raise DuplicateAccount("An account with this email already exists.") from error
                    if "username" in constraint:
                        raise DuplicateAccount("That username is already taken.") from error
                    raise
        raise DuplicateAccount("Could not allocate a unique player ID; try again.")

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        with closing(self._connect()) as conn, conn:
            row = conn.execute("SELECT * FROM accounts WHERE lower(email)=lower(%s)", (email.strip(),)).fetchone()
            return self._account(row)

    def get_user(self, user_id: int) -> dict[str, Any] | None:
        with closing(self._connect()) as conn, conn:
            return self._account(conn.execute("SELECT * FROM accounts WHERE id=%s", (user_id,)).fetchone())

    def update_username(self, user_id: int, username: str) -> dict[str, Any]:
        try:
            with closing(self._connect()) as conn, conn:
                row = conn.execute("""
                    UPDATE accounts SET username=%s WHERE id=%s RETURNING *
                """, (username.strip(), user_id)).fetchone()
                if row is None:
                    raise LookupError("Account not found.")
                return self._account(row) or {}
        except psycopg.errors.UniqueViolation as error:
            raise DuplicateAccount("That username is already taken.") from error

    def update_password(self, user_id: int, password_hash: str) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute("UPDATE accounts SET password_hash=%s WHERE id=%s", (password_hash, user_id))
            conn.execute("DELETE FROM password_resets WHERE user_id=%s", (user_id,))

    def store_reset_token(self, user_id: int, raw_token: str, expires_at: int) -> None:
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        with closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM password_resets WHERE user_id=%s", (user_id,))
            conn.execute("""
                INSERT INTO password_resets(token_hash,user_id,expires_at) VALUES(%s,%s,%s)
            """, (token_hash, user_id, expires_at))

    def consume_reset_token(self, raw_token: str, now: int | None = None) -> int:
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        current = int(time.time()) if now is None else now
        with closing(self._connect()) as conn, conn:
            row = conn.execute("""
                SELECT user_id,expires_at FROM password_resets WHERE token_hash=%s FOR UPDATE
            """, (token_hash,)).fetchone()
            if row is None or row["expires_at"] <= current:
                conn.execute("DELETE FROM password_resets WHERE token_hash=%s", (token_hash,))
                raise InvalidResetToken("This reset link is invalid or expired.")
            conn.execute("DELETE FROM password_resets WHERE token_hash=%s", (token_hash,))
            return int(row["user_id"])

    def save_game(self, user_id: int, game: dict[str, Any]) -> None:
        state = dict(game)
        now = int(time.time())
        with closing(self._connect()) as conn, conn:
            conn.execute("""
                INSERT INTO games(id,user_id,secret_id,status,used,state_json,created_at,updated_at)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT(id) DO UPDATE SET status=EXCLUDED.status, used=EXCLUDED.used,
                    state_json=EXCLUDED.state_json, updated_at=EXCLUDED.updated_at
                WHERE games.user_id=EXCLUDED.user_id
            """, (str(state["id"]), user_id, str(state["secret_id"]), str(state["status"]),
                  int(state.get("used", 0)), json.dumps(state, ensure_ascii=False), now, now))

    @staticmethod
    def _game(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        result = dict(row)
        result["state"] = json.loads(result.pop("state_json"))
        return result

    def get_game(self, user_id: int, game_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as conn, conn:
            row = conn.execute("SELECT * FROM games WHERE user_id=%s AND id=%s", (user_id, game_id)).fetchone()
            return self._game(row)

    def get_current_game(self, user_id: int) -> dict[str, Any] | None:
        with closing(self._connect()) as conn, conn:
            row = conn.execute("""
                SELECT * FROM games WHERE user_id=%s
                ORDER BY updated_at DESC, created_at DESC, id DESC LIMIT 1
            """, (user_id,)).fetchone()
            return self._game(row)

    def leaderboard(self, limit: int = 50) -> list[dict[str, Any]]:
        with closing(self._connect()) as conn, conn:
            rows = conn.execute("""
                SELECT a.player_id, a.username, COUNT(g.id) AS wins,
                       COALESCE(SUM(g.used),0) AS questions_used
                FROM accounts a JOIN games g ON g.user_id=a.id
                WHERE g.status='won'
                GROUP BY a.id
                ORDER BY wins DESC, questions_used ASC, lower(a.username) ASC
                LIMIT %s
            """, (limit,)).fetchall()
            return [dict(row) for row in rows]
