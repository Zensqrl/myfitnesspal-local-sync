import hashlib
import math
import os
import subprocess
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

import platformdirs

APP_NAME = "myfitnesspal-mcp"
DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_SYNC_DAYS = 30
MAX_SYNC_DAYS = 3650
DEFAULT_CACHE_TODAY_TTL_MINUTES = 60.0
DEFAULT_CACHE_RECENT_DAYS = 2
DEFAULT_CACHE_RECENT_TTL_HOURS = 2.0
DEFAULT_CACHE_AUTO_REFRESH_DAYS = 7
DEFAULT_CACHE_HISTORICAL_TTL_HOURS = 24.0


@dataclass(frozen=True)
class CachePolicy:
    today_ttl: timedelta
    recent_days: int
    recent_ttl: timedelta
    auto_refresh_days: int
    historical_ttl: timedelta


def _restrict_owned_directory(path: Path) -> None:
    if os.name == "nt":
        identity = subprocess.run(
            ["whoami"], capture_output=True, text=True, check=False
        )
        principal = identity.stdout.strip()
        if identity.returncode or not principal:
            raise RuntimeError("could not secure application directory")
        result = subprocess.run(
            ["icacls", str(path), "/inheritance:r", "/grant:r", f"{principal}:(OI)(CI)F"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
        )
        if result.returncode:
            raise RuntimeError("could not secure application directory")
    else:
        path.chmod(0o700)


def _directory(path: Path, *, owned: bool = False) -> Path:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if owned:
        _restrict_owned_directory(path)
    return path


def config_dir() -> Path:
    return _directory(Path(platformdirs.user_config_dir(APP_NAME)), owned=True)


def data_dir() -> Path:
    override = os.environ.get("MFP_MCP_DATA_DIR")
    if override:
        path = Path(override)
    else:
        path = Path(platformdirs.user_data_dir(APP_NAME))
    return _directory(path, owned=not bool(override))


def cookies_path() -> Path:
    return config_dir() / "cookies.json"


def normalize_username(username: str) -> str:
    normalized = username.strip().casefold()
    if not normalized:
        raise ValueError("username must not be empty")
    return normalized


def account_key(username: str) -> str:
    return hashlib.sha256(normalize_username(username).encode("utf-8")).hexdigest()


def account_data_dir(username: str) -> Path:
    accounts = _directory(data_dir() / "accounts", owned=True)
    return _directory(accounts / account_key(username), owned=True)


def owned_directory(path: Path) -> Path:
    """Create a private directory beneath an application-owned directory."""
    return _directory(path, owned=True)


def legacy_database_path() -> Path:
    return data_dir() / "data.db"


def database_path(username: str | None = None) -> Path:
    return legacy_database_path() if username is None else account_data_dir(username) / "data.db"


def cookie_env() -> str | None:
    return os.environ.get("MFP_COOKIE")


def username_env() -> str | None:
    value = os.environ.get("MFP_USERNAME")
    return value.strip() if value and value.strip() else None


def impersonate() -> str:
    return os.environ.get("MFP_IMPERSONATE", "chrome")


def request_timeout() -> float:
    raw = os.environ.get("MFP_REQUEST_TIMEOUT", str(DEFAULT_TIMEOUT_SECONDS))
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError("MFP_REQUEST_TIMEOUT must be a number") from exc
    if not 0 < value <= 300:
        raise ValueError("MFP_REQUEST_TIMEOUT must be greater than 0 and at most 300")
    return value


def sync_days() -> int:
    raw = os.environ.get("MFP_SYNC_DAYS", str(DEFAULT_SYNC_DAYS))
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError("MFP_SYNC_DAYS must be an integer") from exc
    if not 1 <= value <= MAX_SYNC_DAYS:
        raise ValueError(f"MFP_SYNC_DAYS must be between 1 and {MAX_SYNC_DAYS}")
    return value


def _nonnegative_number(name: str, default: float) -> float:
    raw = os.environ.get(name, str(default))
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number") from exc
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a finite nonnegative number")
    return value


def _cache_days(name: str, default: int) -> int:
    raw = os.environ.get(name, str(default))
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if not 1 <= value <= MAX_SYNC_DAYS:
        raise ValueError(f"{name} must be between 1 and {MAX_SYNC_DAYS}")
    return value


def _cache_duration(name: str, default: float, *, minutes: bool = False) -> timedelta:
    value = _nonnegative_number(name, default)
    try:
        return timedelta(minutes=value) if minutes else timedelta(hours=value)
    except OverflowError as exc:
        raise ValueError(f"{name} is too large") from exc


def cache_policy() -> CachePolicy:
    recent_days = _cache_days("MFP_CACHE_RECENT_DAYS", DEFAULT_CACHE_RECENT_DAYS)
    auto_refresh_days = _cache_days(
        "MFP_CACHE_AUTO_REFRESH_DAYS", DEFAULT_CACHE_AUTO_REFRESH_DAYS
    )
    if recent_days > auto_refresh_days:
        raise ValueError(
            "MFP_CACHE_AUTO_REFRESH_DAYS must be greater than or equal to "
            "MFP_CACHE_RECENT_DAYS"
        )
    return CachePolicy(
        today_ttl=_cache_duration(
            "MFP_CACHE_TODAY_TTL_MINUTES",
            DEFAULT_CACHE_TODAY_TTL_MINUTES,
            minutes=True,
        ),
        recent_days=recent_days,
        recent_ttl=_cache_duration(
            "MFP_CACHE_RECENT_TTL_HOURS", DEFAULT_CACHE_RECENT_TTL_HOURS
        ),
        auto_refresh_days=auto_refresh_days,
        historical_ttl=_cache_duration(
            "MFP_CACHE_HISTORICAL_TTL_HOURS",
            DEFAULT_CACHE_HISTORICAL_TTL_HOURS,
        ),
    )
