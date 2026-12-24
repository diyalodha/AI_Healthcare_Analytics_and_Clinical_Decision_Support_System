"""Application settings, read from environment variables or .env."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_prefix="HEALTHCARE_",
        extra="ignore",
    )

    # An address avoids slow name lookups on Windows.
    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_name: str = "healthcare_ai_db"
    db_user: str = "healthcare_api"
    db_password: SecretStr = SecretStr("")

    # Signs login tokens; created by backend/setup_login.py.
    auth_secret: SecretStr = SecretStr("")
    token_minutes: int = 30
    login_max_failures: int = 5
    login_lock_minutes: int = 15

    # Maximum simultaneous database connections.
    db_pool_size: int = 8
    # Seconds a request waits for a free connection.
    db_pool_wait: int = 10
    # Milliseconds before MySQL stops a slow query.
    db_query_timeout_ms: int = 10000


@lru_cache
def get_settings() -> Settings:
    return Settings()
