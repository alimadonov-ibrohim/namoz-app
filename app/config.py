"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover - dotenv is optional at runtime
    pass

BASE_DIR = Path(__file__).resolve().parent.parent


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "Namoz API")
    base_dir: Path = BASE_DIR
    data_dir: Path = BASE_DIR / "data"
    static_dir: Path = BASE_DIR / "static"
    seed_file: Path = BASE_DIR / "data" / "seed_content.json"

    _default_db = ("/tmp/namoz.db" if os.getenv("VERCEL") else (BASE_DIR / "data" / "namoz.db").as_posix())
    database_url: str = os.getenv("DATABASE_URL", f"sqlite:///{_default_db}")

    jwt_secret: str = os.getenv("JWT_SECRET", "dev-secret-change-me")
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = int(os.getenv("ACCESS_TOKEN_MINUTES", "10080"))

    admin_email: str = os.getenv("ADMIN_EMAIL", "admin@namoz.uz")
    admin_password: str = os.getenv("ADMIN_PASSWORD", "admin12345")

    allow_origins: str = os.getenv("ALLOW_ORIGINS", "*")

    mosque_timeout: float = float(os.getenv("MOSQUE_TIMEOUT", "12"))
    gold_timeout: float = float(os.getenv("GOLD_TIMEOUT", "8"))
    gold_cache_seconds: int = int(os.getenv("GOLD_CACHE_SECONDS", "3600"))

    seed_on_startup: bool = _env_bool("SEED_ON_STARTUP", True)
    debug: bool = _env_bool("DEBUG", True)


settings = Settings()
