"""Configuración centralizada desde variables de entorno (sin secretos hardcodeados)."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_name: str = "HidroAgro - Análisis de Escurrimiento Superficial"
    api_v1_prefix: str = "/api/v1"

    jwt_secret_key: str = Field(
        default="dev-only-change-me-in-production-min-32-chars",
        min_length=24,
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"
    max_upload_size_mb: int = 25
    rate_limit_default: str = "120/minute"
    rate_limit_auth: str = "15/minute"

    database_url: str = (
        "postgresql+psycopg://hidroagro:hidroagro_dev_password@localhost:5432/hidroagro"
    )
    redis_url: str = "redis://localhost:6379/0"
    rq_sync_mode: bool = False
    storage_dir: str = "./data/storage"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
