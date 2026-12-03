import json
import logging
import os
import re
import subprocess
import tempfile
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

PLAYER_SETTING_KEYS = {
    "OPENAI_API_KEY", "OPENAI_MODEL", "EMAIL_ADDRESS", "EMAIL_APP_PASSWORD",
    "SMTP_HOST", "SMTP_PORT", "SMTP_USERNAME", "SMTP_PASSWORD", "SMTP_FROM",
    "SMTP_STARTTLS", "SMTP_SSL", "DB_DIALECT", "DATABASE_PATH",
}


def player_data_dir() -> Path:
    override = os.getenv("TWENTY_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    if os.name == "nt":
        root = Path(os.getenv("APPDATA", str(Path.home() / "AppData" / "Roaming")))
        return root / "TwentyQuestions"
    root = Path(os.getenv("XDG_DATA_HOME", str(Path.home() / ".local" / "share")))
    return root / "twenty-questions"


def settings_file_path() -> Path:
    override = os.getenv("TWENTY_SETTINGS_PATH", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    if os.name == "nt":
        root = Path(os.getenv("APPDATA", str(Path.home() / "AppData" / "Roaming")))
        return root / "TwentyQuestions" / "settings.json"
    root = Path(os.getenv("XDG_CONFIG_HOME", str(Path.home() / ".config")))
    return root / "twenty-questions" / "settings.json"


def load_player_settings() -> dict:
    path = settings_file_path()
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError):
        logging.warning("Local settings file could not be read; using environment settings.")
        return {}


def get_setting(name: str, default=None):
    value = os.environ.get(name, "").strip()
    if value:
        return value
    return load_player_settings().get(name, default)


def _secure_settings_file(path: Path) -> None:
    try:
        path.chmod(0o600)
    except OSError:
        pass
    if os.name == "nt":
        user = os.getenv("USERNAME", "").strip()
        if user:
            subprocess.run(["icacls", str(path), "/inheritance:r", "/grant:r", f"{user}:F"],
                           capture_output=True, check=False, timeout=10)


def save_player_settings(values: dict) -> Path:
    path = settings_file_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    current = load_player_settings()
    for key, value in values.items():
        if key not in PLAYER_SETTING_KEYS:
            continue
        if value is None or value == "":
            current.pop(key, None)
        elif isinstance(value, (str, int, bool)):
            current[key] = value
    fd, temp_name = tempfile.mkstemp(prefix="settings-", suffix=".tmp", dir=path.parent)
    temp_path = Path(temp_name)
    try:
        try:
            temp_path.chmod(0o600)
        except OSError:
            pass
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(current, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
        _secure_settings_file(path)
        return path
    except Exception:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def setting(name: str):
    value = get_setting(name)
    if value is None or not str(value).strip():
        raise RuntimeError(f"{name} is not set. Add it to {ROOT / '.env'} or the game's local Settings screen.")
    return str(value).strip()

def openai_settings():
    return {"api_key": setting("OPENAI_API_KEY"), "model": setting("OPENAI_MODEL")}

def prices():
    try:
        return {"input": float(setting("OPENAI_PRICE_INPUT_PER_M")),
                "output": float(setting("OPENAI_PRICE_OUTPUT_PER_M"))}
    except (RuntimeError, ValueError):
        return None

def clean_text(text: str):
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", text)).strip()
