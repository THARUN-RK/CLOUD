"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    APP_NAME: str = "CloudSentry AI"
    APP_ENV: str = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    DATABASE_URL: str = "sqlite:///./cloudsentry_local.db"

    JWT_SECRET_KEY: str = "local-dev-secret-key-change-in-production-32bytes"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000"
    LOGIN_RATE_LIMIT: str = "10/minute"

    # Self-healing & restricted Docker socket proxy
    DOCKER_PROXY_URL: str = ""
    RECOVERY_ALLOWED_CONTAINERS: str = "cloudsentry-inventory-service,cloudsentry-orders-service,sample-inventory,sample-orders"
    RECOVERY_COOLDOWN_SECONDS: int = 60
    RECOVERY_MAX_RETRIES: int = 3

    # Optimization & assumed pricing table
    PRICING_CONFIG_PATH: str = str(ROOT_DIR / "config" / "pricing.yaml")

    model_config = SettingsConfigDict(
        env_file=[str(ROOT_DIR / ".env"), ".env"],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def allowed_containers_set(self) -> set[str]:
        return {c.strip() for c in self.RECOVERY_ALLOWED_CONTAINERS.split(",") if c.strip()}


@lru_cache
def get_settings() -> Settings:
    return Settings()
