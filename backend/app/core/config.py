"""Application settings loaded from environment variables / .env files."""

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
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
    # S3_BUCKET is the Phase 1 name and is still accepted.
    s3_bucket_name: str = Field(
        default="konkoor-media",
        validation_alias=AliasChoices("S3_BUCKET_NAME", "S3_BUCKET"),
    )
    s3_region: str = "us-east-1"

    # Security
    secret_key: str = "change-me-in-production"
    # Fernet key used to encrypt per-tenant Bale bot tokens at rest. The old
    # BALE_TOKEN_ENCRYPTION_KEY name is still accepted for existing .env files.
    token_encryption_key: str = Field(
        default="",
        validation_alias=AliasChoices("TOKEN_ENCRYPTION_KEY", "BALE_TOKEN_ENCRYPTION_KEY"),
    )
    jwt_secret_key: str = "dev-insecure-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    # Bale Messenger
    bale_api_base_url: str = "https://tapi.bale.ai"
    mini_app_base_url: str = "https://app.example.com"
    init_data_max_age_seconds: int = 300
    # CORS
    cors_origins: list[str] = ["http://localhost:5173"]
    # Deprecated: webhook secrets are now stored per tenant
    # (tenants.bale_webhook_secret). Kept so older .env files still load.
    bale_webhook_secret: str = ""

    @property
    def is_production(self) -> bool:
        return self.environment.lower() in {"production", "prod"}


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
