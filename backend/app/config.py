"""Application configuration loaded from environment variables and defaults."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
FRONTEND_DIST_DIR = BASE_DIR.parent / "frontend" / "dist"
DEFAULT_DB_PATH = DATA_DIR / "scheduler.db"
SEED_XLSX_PATH = DATA_DIR / "subjects.xlsx"


class Settings:
    """Runtime settings for the scheduling server."""

    APP_NAME: str = "University Class Scheduling & Resource Optimization System"
    VERSION: str = "2.0.0"
    HOST: str = os.getenv("SCHEDULER_HOST", "127.0.0.1")
    PORT: int = int(os.getenv("SCHEDULER_PORT", "8000"))
    DB_URL: str = os.getenv(
        "SCHEDULER_DB_URL",
        f"sqlite:///{DEFAULT_DB_PATH.as_posix()}",
    )
    SECRET_KEY: str = os.getenv(
        "SCHEDULER_SECRET_KEY",
        "class-scheduler-v2-local-dev-secret-change-in-prod",
    )
    DEFAULT_ADMIN_PASSWORD: str = os.getenv("SCHEDULER_ADMIN_PASSWORD", "admin123")
    SESSION_COOKIE_NAME: str = "cs_v2_session"
    TEACHER_SESSION_COOKIE_NAME: str = "cs_v2_teacher_session"
    SESSION_TTL_SECONDS: int = 60 * 60 * 12  # 12 hours


settings = Settings()
