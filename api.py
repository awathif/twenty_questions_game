"""FastAPI application for the Nuxt client and persistent game API."""
from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import re
import secrets
import smtplib
import sys
import time
from contextlib import asynccontextmanager
from email.message import EmailMessage
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlparse

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from database import Database, DatabaseConfigurationError, DuplicateAccount, InvalidResetToken
from game_service import GameBackendUnavailable, GameMoveError, apply_turn, public_game
from twenty import rules
from twenty.settings import get_setting, player_data_dir, save_player_settings

ROOT = Path(__file__).resolve().parent
SESSION_COOKIE = "twenty_session"
SESSION_TTL = 60 * 60 * 24 * 30


class RegisterPayload(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    username: str = Field(min_length=3, max_length=20)
    password: str = Field(min_length=8, max_length=128)


class LoginPayload(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class EmailPayload(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class ResetPayload(BaseModel):
    token: str = Field(min_length=20, max_length=512)
    password: str = Field(min_length=8, max_length=128)


class UsernamePayload(BaseModel):
    username: str = Field(min_length=3, max_length=20)


class PasswordPayload(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class TurnPayload(BaseModel):
    game_id: str = Field(min_length=1, max_length=80)
    action: str = Field(min_length=1, max_length=12)
    text: str = Field(default="", max_length=200)


class SetupKeyPayload(BaseModel):
    api_key: str = Field(min_length=20, max_length=512)
    model: str = Field(default="gpt-4o-mini", min_length=1, max_length=100)


class SetupEmailPayload(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    app_password: str = Field(min_length=1, max_length=256)
    smtp_host: str = Field(default="", max_length=255)
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_ssl: bool = False


class SetupSavePayload(BaseModel):
    api_key: str = Field(default="", max_length=512)
    model: str = Field(default="gpt-4o-mini", min_length=1, max_length=100)
    email: str = Field(default="", max_length=254)
    app_password: str = Field(default="", max_length=256)
    smtp_host: str = Field(default="", max_length=255)
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_ssl: bool = False


def _guess_smtp_host(email: str) -> str | None:
    domain = email.rsplit("@", 1)[-1].lower()
    providers = {
        "gmail.com": "smtp.gmail.com", "outlook.com": "smtp-mail.outlook.com",
        "hotmail.com": "smtp-mail.outlook.com", "live.com": "smtp-mail.outlook.com",
        "yahoo.com": "smtp.mail.yahoo.com",
    }
    return providers.get(domain)


def verify_openai_key(api_key: str, model: str) -> None:
    from openai import OpenAI
    client = OpenAI(api_key=api_key, timeout=15, max_retries=0)
    client.responses.create(model=model, input="Reply with OK.", max_output_tokens=8)


def _ensure_local_setup_request(request: Request) -> None:
    address = request.client.host if request.client else ""
    if address not in {"127.0.0.1", "::1", "localhost", "testclient"}:
        raise HTTPException(status_code=403, detail="Settings setup is available only from this computer.")
    origin = request.headers.get("origin")
    if origin and urlparse(origin).hostname not in {"127.0.0.1", "::1", "localhost"}:
        raise HTTPException(status_code=403, detail="Settings setup is available only from this computer.")


def _setup_status() -> dict[str, Any]:
    key = str(get_setting("OPENAI_API_KEY", "") or "")
    email = str(get_setting("EMAIL_ADDRESS", "") or "")
    app_password = str(get_setting("EMAIL_APP_PASSWORD", "") or "")
    return {
        "configured": bool(key.strip()),
        "key_masked": f"••••{key[-4:]}" if key else None,
        "model": str(get_setting("OPENAI_MODEL", "gpt-4o-mini") or "gpt-4o-mini"),
        "email_configured": bool(email and app_password),
        "email_address": email or None,
    }


def _send_test_email(payload: SetupEmailPayload) -> None:
    host = payload.smtp_host.strip() or _guess_smtp_host(payload.email)
    if not host:
        raise ValueError("Select Other provider and enter your SMTP host.")
    message = EmailMessage()
    message["Subject"] = "Twenty Questions email test"
    message["From"] = payload.email
    message["To"] = payload.email
    message.set_content("Email setup is working. You can now use password reset.")
    client_type = smtplib.SMTP_SSL if payload.smtp_ssl else smtplib.SMTP
    with client_type(host, payload.smtp_port, timeout=15) as server:
        if not payload.smtp_ssl:
            server.starttls()
        server.login(payload.email, payload.app_password)
        server.send_message(message)


def _hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=64)
    return "scrypt$16384$" + base64.urlsafe_b64encode(salt).decode() + "$" + base64.urlsafe_b64encode(digest).decode()


def _verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, cost, salt_text, digest_text = stored.split("$", 3)
        if algorithm != "scrypt" or int(cost) != 16384:
            return False
        salt = base64.urlsafe_b64decode(salt_text.encode())
        expected = base64.urlsafe_b64decode(digest_text.encode())
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=len(expected))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def _persisted_session_secret() -> str:
    configured = os.getenv("SESSION_SECRET", "").strip()
    if configured:
        return configured
    secret_path = Path(os.getenv("SESSION_SECRET_FILE", "").strip() or str(player_data_dir() / "session.secret")).expanduser()
    secret_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with secret_path.open("x", encoding="utf-8") as handle:
            value = secrets.token_urlsafe(48)
            handle.write(value)
        try:
            secret_path.chmod(0o600)
        except OSError:
            pass
        return value
    except FileExistsError:
        return secret_path.read_text(encoding="utf-8").strip()


def _session_token(user_id: int, secret: str, now: int | None = None) -> str:
    expires = (int(time.time()) if now is None else now) + SESSION_TTL
    payload = f"{user_id}:{expires}".encode("ascii")
    encoded = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
    signature = hmac.new(secret.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{encoded}.{signature}"


def _session_user_id(token: str | None, secret: str, now: int | None = None) -> int | None:
    if not token or "." not in token:
        return None
    encoded, signature = token.rsplit(".", 1)
    expected = hmac.new(secret.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        padded = encoded + "=" * (-len(encoded) % 4)
        user_id_text, expires_text = base64.urlsafe_b64decode(padded).decode("ascii").split(":", 1)
        if int(expires_text) <= (int(time.time()) if now is None else now):
            return None
        return int(user_id_text)
    except (ValueError, UnicodeDecodeError):
        return None


def _public_user(user: dict[str, Any]) -> dict[str, Any]:
    return {key: user[key] for key in ("id", "player_id", "email", "username", "created_at")}


def _valid_email(email: str) -> bool:
    return bool(re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email.strip()))


def _valid_username(username: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_]{3,20}", username.strip()))


def _send_reset_email(email: str, token: str) -> bool:
    configured_email = str(get_setting("EMAIL_ADDRESS", "") or "").strip()
    host = str(get_setting("SMTP_HOST", "") or _guess_smtp_host(configured_email) or "").strip()
    sender = str(get_setting("SMTP_FROM", "") or configured_email).strip()
    if not host or not sender:
        return False
    frontend = str(get_setting("PUBLIC_FRONTEND_URL", "http://127.0.0.1:3010") or "http://127.0.0.1:3010").rstrip("/")
    reset_url = f"{frontend}/login?{urlencode({'token': token})}"
    message = EmailMessage()
    message["Subject"] = "Reset your Field Club password"
    message["From"] = sender
    message["To"] = email
    message.set_content(f"Use this one-time link within 30 minutes to reset your password:\n\n{reset_url}\n")
    port = int(get_setting("SMTP_PORT", 587) or 587)
    username = str(get_setting("SMTP_USERNAME", "") or configured_email)
    password = str(get_setting("SMTP_PASSWORD", "") or get_setting("EMAIL_APP_PASSWORD", "") or "")
    use_ssl = str(get_setting("SMTP_SSL", "false")).lower() == "true"
    client_type = smtplib.SMTP_SSL if use_ssl else smtplib.SMTP
    with client_type(host, port, timeout=15) as server:
        if not use_ssl and str(get_setting("SMTP_STARTTLS", "true")).lower() == "true":
            server.starttls()
        if username:
            server.login(username, password)
        server.send_message(message)
    return True


def create_app(db_path: str | Path | None = None, session_secret: str | None = None,
               environment: str | None = None, static_dir: str | Path | None = None) -> FastAPI:
    database = Database(db_path) if db_path is not None else None
    secret = session_secret or _persisted_session_secret()
    app_environment = (environment or os.getenv("APP_ENV", "development")).lower()

    def get_database() -> Database:
        nonlocal database
        if database is None:
            database = Database()
            app.state.database = database
        return database

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        get_database()
        yield

    app = FastAPI(title="Twenty Questions API", version="1.0.0", lifespan=lifespan)
    app.state.database = database
    app.state.session_secret = secret

    @app.exception_handler(DatabaseConfigurationError)
    async def database_unavailable_handler(request: Request, error: DatabaseConfigurationError):
        return JSONResponse(status_code=503, content={"detail": str(error)})

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origin.strip() for origin in os.getenv("FRONTEND_ORIGINS", "http://localhost:3010,http://127.0.0.1:3010").split(",") if origin.strip()],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Content-Type"],
    )

    def get_user(request: Request) -> dict[str, Any]:
        user_id = _session_user_id(request.cookies.get(SESSION_COOKIE), secret)
        user = get_database().get_user(user_id) if user_id is not None else None
        if user is None:
            raise HTTPException(status_code=401, detail="Please sign in to continue.")
        return user

    def set_session(response: Response, user: dict[str, Any]) -> None:
        response.set_cookie(
            SESSION_COOKIE, _session_token(int(user["id"]), secret),
            httponly=True, secure=os.getenv("COOKIE_SECURE", "false").lower() == "true",
            samesite="lax", max_age=SESSION_TTL, path="/",
        )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/setup/status")
    def setup_status(request: Request) -> dict[str, Any]:
        _ensure_local_setup_request(request)
        return _setup_status()

    @app.post("/api/setup/test-key")
    def setup_test_key(payload: SetupKeyPayload, request: Request) -> dict[str, Any]:
        _ensure_local_setup_request(request)
        try:
            verify_openai_key(payload.api_key, payload.model)
        except Exception as error:
            logging.warning("OpenAI setup-key test failed (%s).", type(error).__name__)
            raise HTTPException(status_code=400, detail="OpenAI rejected this key or model. Check them and try again.") from error
        return {"ok": True, "model": payload.model}

    @app.post("/api/setup/test-email")
    def setup_test_email(payload: SetupEmailPayload, request: Request) -> dict[str, bool]:
        _ensure_local_setup_request(request)
        if not _valid_email(payload.email):
            raise HTTPException(status_code=422, detail="Enter a valid email address.")
        try:
            _send_test_email(payload)
        except (OSError, smtplib.SMTPException, ValueError) as error:
            logging.warning("SMTP setup test failed (%s).", type(error).__name__)
            raise HTTPException(status_code=400, detail="Test email failed. Check the email app password and SMTP settings.") from error
        return {"ok": True}

    @app.post("/api/setup/save")
    def setup_save(payload: SetupSavePayload, request: Request) -> dict[str, Any]:
        _ensure_local_setup_request(request)
        key = payload.api_key.strip() or str(get_setting("OPENAI_API_KEY", "") or "").strip()
        if not key:
            raise HTTPException(status_code=400, detail="Test and enter an OpenAI API key before saving.")
        model = payload.model.strip() or str(get_setting("OPENAI_MODEL", "gpt-4o-mini") or "gpt-4o-mini")
        values: dict[str, Any] = {"OPENAI_API_KEY": payload.api_key.strip(), "OPENAI_MODEL": model}
        email = payload.email.strip()
        app_password = payload.app_password.strip()
        if email:
            if not _valid_email(email) or not app_password:
                raise HTTPException(status_code=400, detail="Enter a valid email and its app password, or skip email setup.")
            host = payload.smtp_host.strip() or _guess_smtp_host(email)
            if not host:
                raise HTTPException(status_code=400, detail="Choose Other provider and enter an SMTP host.")
            values.update({"EMAIL_ADDRESS": email, "EMAIL_APP_PASSWORD": app_password,
                           "SMTP_HOST": host, "SMTP_PORT": payload.smtp_port,
                           "SMTP_USERNAME": email, "SMTP_FROM": email,
                           "SMTP_SSL": str(payload.smtp_ssl).lower(),
                           "SMTP_STARTTLS": str(not payload.smtp_ssl).lower()})
        else:
            values.update({"EMAIL_ADDRESS": "", "EMAIL_APP_PASSWORD": "", "SMTP_HOST": "",
                           "SMTP_PORT": "", "SMTP_USERNAME": "", "SMTP_FROM": "",
                           "SMTP_PASSWORD": ""})
        if os.getenv("TWENTY_APP_MODE", "").lower() == "installed":
            values["DB_DIALECT"] = "sqlite"
            values["DATABASE_PATH"] = str(player_data_dir() / "game.sqlite3")
        save_player_settings(values)
        llm_module = sys.modules.get("twenty.llm")
        if llm_module is not None:
            llm_module.get_llm.cache_clear()
        return {"saved": True, **_setup_status()}

    @app.post("/api/auth/register", status_code=201)
    def register(payload: RegisterPayload, response: Response) -> dict[str, Any]:
        if not _valid_email(payload.email):
            raise HTTPException(status_code=422, detail="Enter a valid email address.")
        if not _valid_username(payload.username):
            raise HTTPException(status_code=422, detail="Use 3–20 letters, numbers, or underscores for your username.")
        try:
            user = get_database().create_user(payload.email, payload.username, _hash_password(payload.password))
        except DuplicateAccount as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        set_session(response, user)
        return _public_user(user)

    @app.post("/api/auth/login")
    def login(payload: LoginPayload, response: Response) -> dict[str, Any]:
        user = get_database().get_user_by_email(payload.email)
        if user is None or not _verify_password(payload.password, user["password_hash"]):
            raise HTTPException(status_code=401, detail="Email or password is incorrect.")
        set_session(response, user)
        return _public_user(user)

    @app.post("/api/auth/logout")
    def logout(response: Response) -> dict[str, bool]:
        response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, samesite="lax")
        return {"ok": True}

    @app.get("/api/auth/me")
    def me(request: Request) -> dict[str, Any]:
        return _public_user(get_user(request))

    @app.post("/api/auth/forgot-password")
    def forgot_password(payload: EmailPayload) -> dict[str, Any]:
        if not _setup_status()["email_configured"]:
            return {"message": "Password reset is off. Add an email in Settings."}
        user = get_database().get_user_by_email(payload.email)
        result: dict[str, Any] = {"message": "If the account exists, a password reset link has been created."}
        if user:
            token = secrets.token_urlsafe(32)
            get_database().store_reset_token(int(user["id"]), token, int(time.time()) + 30 * 60)
            if app_environment != "production":
                result["reset_token"] = token
            else:
                try:
                    if not _send_reset_email(user["email"], token):
                        logging.error("Password reset requested but SMTP_HOST or SMTP_FROM is not configured.")
                except (OSError, smtplib.SMTPException, ValueError):
                    logging.exception("Password reset email delivery failed.")
        return result

    @app.post("/api/auth/reset-password")
    def reset_password(payload: ResetPayload) -> dict[str, bool]:
        try:
            user_id = get_database().consume_reset_token(payload.token)
        except InvalidResetToken as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        get_database().update_password(user_id, _hash_password(payload.password))
        return {"ok": True}

    @app.patch("/api/account/username")
    def change_username(payload: UsernamePayload, request: Request) -> dict[str, Any]:
        if not _valid_username(payload.username):
            raise HTTPException(status_code=422, detail="Use 3–20 letters, numbers, or underscores for your username.")
        try:
            user = get_database().update_username(int(get_user(request)["id"]), payload.username)
        except DuplicateAccount as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        return _public_user(user)

    @app.patch("/api/account/password")
    def change_password(payload: PasswordPayload, request: Request) -> dict[str, bool]:
        user = get_user(request)
        if not _verify_password(payload.current_password, user["password_hash"]):
            raise HTTPException(status_code=400, detail="Current password is incorrect.")
        get_database().update_password(int(user["id"]), _hash_password(payload.new_password))
        return {"ok": True}

    @app.get("/api/leaderboard")
    def leaderboard() -> list[dict[str, Any]]:
        return get_database().leaderboard()

    @app.get("/api/game/current")
    def current_game(request: Request) -> dict[str, Any]:
        user = get_user(request)
        saved = get_database().get_current_game(int(user["id"]))
        return {"game": public_game(saved["state"]) if saved else None}

    @app.post("/api/game/new")
    def new_game(request: Request) -> dict[str, Any]:
        user = get_user(request)
        secret_id = rules.pick_secret()
        secret = rules.BY_ID[secret_id]
        state = {"id": secrets.token_hex(16), "secret_id": secret_id,
                 "category": secret["category"], "history": [], "used": 0,
                 "hinted": False, "status": "playing"}
        get_database().save_game(int(user["id"]), state)
        return public_game(state)

    @app.post("/api/game/turn")
    def game_turn(payload: TurnPayload, request: Request) -> dict[str, Any]:
        user = get_user(request)
        saved = get_database().get_game(int(user["id"]), payload.game_id)
        if saved is None:
            raise HTTPException(status_code=404, detail="Game not found.")
        try:
            state = apply_turn(saved["state"], payload.action, payload.text)
        except GameMoveError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        except GameBackendUnavailable as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        get_database().save_game(int(user["id"]), state)
        return public_game(state)

    static_location = static_dir or os.getenv("TWENTY_STATIC_DIR", "").strip()
    if static_location:
        static_root = Path(static_location).expanduser().resolve()

        @app.get("/{full_path:path}", include_in_schema=False)
        def static_page(full_path: str):
            if full_path == "api" or full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="Not found.")
            candidate = (static_root / full_path).resolve()
            if candidate.is_relative_to(static_root) and candidate.is_file():
                return FileResponse(candidate)
            if candidate.is_relative_to(static_root) and candidate.is_dir():
                nested_index = candidate / "index.html"
                if nested_index.is_file():
                    return FileResponse(nested_index)
            index_file = static_root / "index.html"
            if index_file.is_file():
                return FileResponse(index_file)
            raise HTTPException(status_code=404, detail="Built frontend assets are missing.")

    return app


app = create_app()
