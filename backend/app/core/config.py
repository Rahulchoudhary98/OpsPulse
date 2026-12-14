
from functools import lru_cache
from pathlib import Path

from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict,
)


PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):

    # Application
    app_name: str = "OpsPulse"
    app_env: str = "development"
    app_version: str = "0.1.0"

    # Database
    database_url: str
    db_pool_min_size: int = 1
    db_pool_max_size: int = 10

    # API
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    frontend_origin: str = "http://localhost:5173"

    # Worker configuration
    worker_poll_interval: float = 0.5
    worker_lease_seconds: int = 30
    worker_max_attempts: int = 5

    # Retry configuration
    retry_base_seconds: int = 2
    retry_max_seconds: int = 60

    # Offline monitoring
    offline_check_interval: int = 10

    # Notifications
    notification_failure_rate: float = 0.0

    # Logging
    log_level: str = "INFO"

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
