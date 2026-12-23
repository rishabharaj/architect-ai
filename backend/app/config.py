from __future__ import annotations

import os
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _default_database_url() -> str:
    # Vercel serverless filesystem is read-only outside /tmp.
    if os.environ.get("VERCEL"):
        return "sqlite+aiosqlite:////tmp/architect_ai.db"
    return "sqlite+aiosqlite:///./architect_ai.db"


class Settings(BaseSettings):
    """Application configuration loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "Architect AI Backend"
    environment: str = "development"
    debug: bool = False
    host: str = "0.0.0.0"
    port: int = 8000
    frontend_url: str = "http://localhost:3000"
    cors_origins: str = "*"

    # AI Provider (Fireworks AI / OpenAI-compatible)
    fireworks_api_key: str = ""
    fireworks_api_keys: str = ""
    fireworks_proxy_urls: str = ""
    fireworks_api_url: str = "https://api.fireworks.ai/inference/v1/chat/completions"
    fireworks_model: str = "accounts/fireworks/models/deepseek-v4p1-flash"
    # Optional smaller/faster non-reasoning model for analyze/next_question/chat fallback.
    fireworks_fast_model: str = ""
    # Optional separate OpenAI-compatible endpoint (e.g. local Ollama/llama.cpp on VPS)
    # used for fast/custom calls, falling back to Fireworks AI on error or timeout.
    fast_model_api_url: str = ""
    fast_model_api_key: str = ""
    fast_model_timeout_seconds: float = 25.0
    # Optional comma-separated backup model IDs tried if the active model returns 404 NOT_FOUND.
    fireworks_fallback_models: str = ""
    ai_request_timeout_seconds: float = 30.0
    ai_stream_timeout_seconds: float = 60.0
    max_concurrent_requests: int = 50
    ai_max_retries: int = 3

    # Hybrid Decision Graph & Token Optimization
    use_hybrid_graph: bool = True
    max_chat_history_messages: int = 6
    analyze_max_tokens: int = 220
    next_question_max_tokens: int = 512
    guide_max_tokens: int = 1600
    chat_max_tokens: int = 450

    # Rate Limiting
    rate_limit_tokens: int = 8
    rate_limit_refill: int = 8
    rate_limit_window_seconds: float = 10.0
    rate_limit_cleanup_seconds: float = 60.0

    # Cache
    cache_ttl_seconds: float = 3600.0
    cache_max_size: int = 1000

    # Database
    database_url: str = _default_database_url()

    # Auth / JWT
    jwt_secret_key: str = "change-me-in-production-use-a-long-random-secret"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 30
    reset_token_expire_minutes: int = 60
    verify_token_expire_hours: int = 24
    require_email_verification: bool = False

    # Google OAuth (optional)
    google_client_id: str = ""

    # SMTP Email Delivery (optional)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "noreply@architectai.local"
    smtp_use_tls: bool = True

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        """Normalize postgres:// URLs for SQLAlchemy asyncpg compatibility."""
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+asyncpg://", 1)
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+asyncpg://", 1)
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        origins = _split_csv(self.cors_origins)
        return origins or ["*"]

    @property
    def api_keys_list(self) -> list[str]:
        raw = self.fireworks_api_keys or self.fireworks_api_key
        return _split_csv(raw)

    @property
    def proxy_urls_list(self) -> list[str]:
        return _split_csv(self.fireworks_proxy_urls)

    @property
    def fallback_models_list(self) -> list[str]:
        return _split_csv(self.fireworks_fallback_models)

    @property
    def is_smtp_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_from_email)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
