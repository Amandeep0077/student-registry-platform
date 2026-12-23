"""Environment-driven application configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _parse_origins(raw: str | None) -> list[str]:
    if not raw:
        return ["http://localhost:8501", "http://127.0.0.1:8501"]
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings loaded from environment variables."""

    app_name: str = "Student Registry API"
    app_version: str = "1.0.0"
    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    api_v1_prefix: str = field(default_factory=lambda: os.getenv("API_V1_PREFIX", "/api/v1"))
    database_path: Path = field(
        default_factory=lambda: Path(
            os.getenv("DATABASE_PATH", str(BASE_DIR / "data" / "students.db"))
        )
    )
    seed_file_path: Path = field(
        default_factory=lambda: Path(
            os.getenv("SEED_FILE_PATH", str(BASE_DIR / "data" / "seed_students.json"))
        )
    )
    cors_origins: list[str] = field(
        default_factory=lambda: _parse_origins(os.getenv("CORS_ORIGINS"))
    )
    pass_marks: int = 60


def get_settings() -> Settings:
    """Return a fresh settings snapshot from the current environment."""
    return Settings()
