from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RUNTIME_DIR = PROJECT_ROOT / "runtime"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_prefix="VIVO_SGRNA_",
        extra="ignore",
    )

    app_name: str = "ContextTSS-CRISPR"
    environment: str = "development"
    debug: bool = False
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    reference_data_dir: Path = PROJECT_ROOT / "reference-data"
    runtime_dir: Path = DEFAULT_RUNTIME_DIR
    database_url: str = f"sqlite+aiosqlite:///{DEFAULT_RUNTIME_DIR / 'app.db'}"
    sqlite_busy_timeout_ms: int = Field(default=5_000, ge=100, le=120_000)
    preflight_ttl_minutes: int = Field(default=30, ge=5, le=240)
    idempotency_ttl_hours: int = Field(default=168, ge=1, le=720)
    task_token_key_version: str = Field(default="v1", pattern=r"^[a-z0-9][a-z0-9._-]{0,31}$")
    task_token_secret: SecretStr = SecretStr("development-only-change-me")
    admin_session_ttl_hours: int = Field(default=12, ge=1, le=168)
    admin_cookie_secure: bool = False
    admin_login_max_failures: int = Field(default=5, ge=3, le=20)
    admin_login_lockout_minutes: int = Field(default=15, ge=1, le=1_440)
    worker_poll_interval_seconds: float = Field(default=1.0, ge=0.05, le=60)
    worker_lease_seconds: int = Field(default=30, ge=5, le=3_600)
    worker_heartbeat_seconds: float = Field(default=5.0, ge=0.25, le=60)
    worker_threads: int = Field(default=4, ge=1, le=32)
    worker_task_timeout_seconds: int = Field(default=86_400, ge=1, le=86_400)
    worker_max_concurrent_tasks: int = Field(default=1, ge=1, le=8)
    worker_safe_max_concurrent_tasks: int = Field(default=4, ge=1, le=32)
    require_worker_heartbeat: bool = False
    task_retention_days: int = Field(default=30, ge=1, le=3_650)
    task_cleanup_minute_of_day: int = Field(default=120, ge=0, le=1_439)
    min_free_disk_gb: float = Field(default=1.0, ge=0, le=10_000)
    email_enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65_535)
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_sender: str = ""
    smtp_use_tls: bool = True
    smtp_use_ssl: bool = False
    smtp_timeout_seconds: int = Field(default=15, ge=1, le=120)
    email_frontend_base_url: str = "http://127.0.0.1:3320"
    email_max_attempts: int = Field(default=5, ge=1, le=20)


@lru_cache
def get_settings() -> Settings:
    return Settings()
