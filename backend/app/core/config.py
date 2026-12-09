"""Application settings loaded from environment variables / .env files."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Central configuration for the Konkoor backend."""

    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "Konkoor"
    environment: str = "development"
    debug: bool = False

    # PostgreSQL (asyncpg)
    database_url: str = "postgresql+asyncpg://konkoor:konkoor@localhost:5432/konkoor"
    db_echo: bool = False
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_timeout: int = 30

    # Redis
    redis_url: str = "redis://localhost:6379/0"
    arq_redis_url: str = "redis://localhost:6379/1"

    # S3 / MinIO
    s3_endpoint_url: str = "http://localhost:9000"
    s3_public_endpoint_url: str = "http://localhost:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_bucket: str = "konkoor-media"
    s3_region: str = "us-east-1"

    # Security
    secret_key: str = "change-me-in-production"
    bale_token_encryption_key: str = ""

    # Bale Messenger
    bale_api_base_url: str = "https://tapi.bale.ai"
    bale_webhook_secret: str = ""

    @property
    def is_production(self) -> bool:
        return self.environment.lower() in {"production", "prod"}


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
