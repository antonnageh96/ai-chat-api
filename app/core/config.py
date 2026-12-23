"""Application settings loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_SECRET_PLACEHOLDERS = {
    "",
    "replace-this-with-a-long-random-secret",
    "replace-this-with-a-long-random-secret-key-min-32-chars",
    "change-me",
    "secret",
    "dev-secret",
}


class Settings(BaseSettings):
    """Typed runtime configuration validated with Pydantic v2."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "AI Chat API"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    # Security
    secret_key: SecretStr = Field(
        default=SecretStr("dev-only-insecure-secret-key-change-before-production")
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=60, ge=1, le=60 * 24 * 7)

    # Database
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/ai_chat"
    db_echo: bool = False
    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_max_overflow: int = Field(default=20, ge=0, le=100)

    # AI Provider
    ai_provider: str = "openai_compatible"
    ai_api_key: SecretStr | None = None
    ai_base_url: str = "https://api.openai.com/v1"
    default_ai_model: str = "gpt-4o-mini"
    ai_request_timeout_seconds: float = Field(default=60.0, gt=0.0, le=300.0)
    ai_temperature: float | None = Field(default=0.7, ge=0.0, le=2.0)
    ai_system_prompt: str = "You are a helpful, accurate, and safe AI assistant."

    # Chat and request limits
    max_message_length: int = Field(default=10000, ge=1, le=100000)
    max_context_messages: int = Field(default=20, ge=1, le=200)
    max_request_body_bytes: int = Field(default=1_048_576, ge=1024, le=10_485_760)

    # CORS (accepts comma-separated string or list)
    cors_origins: str = "http://localhost:3000,http://localhost:5173"

    # Logging
    log_level: str = "INFO"
    log_json: bool = False

    @field_validator("api_v1_prefix")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        """Ensure the API prefix starts with a slash and has no trailing slash."""
        normalized = value.strip()
        if not normalized.startswith("/"):
            normalized = f"/{normalized}"
        return normalized.rstrip("/") or "/api/v1"

    @field_validator("ai_base_url")
    @classmethod
    def normalize_base_url(cls, value: str) -> str:
        """Strip whitespace and trailing slashes from the AI base URL."""
        return value.strip().rstrip("/")

    @field_validator("log_level")
    @classmethod
    def normalize_log_level(cls, value: str) -> str:
        """Normalize log level to uppercase."""
        level = value.strip().upper()
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if level not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(allowed)}")
        return level

    @field_validator("ai_provider")
    @classmethod
    def normalize_provider(cls, value: str) -> str:
        """Normalize provider identifier to lowercase."""
        return value.strip().lower()

    @field_validator("ai_api_key", mode="before")
    @classmethod
    def empty_key_to_none(cls, value: object) -> object:
        """Treat empty or whitespace-only API key values as unconfigured."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def validate_production_settings(self) -> Settings:
        """Reject weak or placeholder secrets and unsafe CORS in production."""
        raw_secret = self.secret_key.get_secret_value().strip()
        if self.app_env in {"production", "staging"}:
            if (
                raw_secret.lower() in _INSECURE_SECRET_PLACEHOLDERS
                or len(raw_secret) < 32
                or "dev-only" in raw_secret.lower()
            ):
                raise ValueError(
                    "SECRET_KEY must be a strong random value of at least 32 characters "
                    "in production/staging."
                )
            if self.debug:
                raise ValueError("DEBUG must be false in production/staging.")
            if "*" in self.parsed_cors_origins:
                raise ValueError("Wildcard CORS origins are not allowed in production/staging.")
        return self

    @property
    def parsed_cors_origins(self) -> list[str]:
        """Return CORS origins as a cleaned list of strings."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def docs_enabled(self) -> bool:
        """Expose interactive OpenAPI docs outside production by default."""
        return self.app_env != "production"

    @property
    def is_ai_configured(self) -> bool:
        """Return whether the minimum settings for the configured AI provider are present."""
        if self.ai_provider in {"", "none", "unconfigured"}:
            return False
        if self.ai_provider == "openai_compatible":
            has_key = self.ai_api_key is not None and bool(
                self.ai_api_key.get_secret_value().strip()
            )
            return bool(has_key and self.ai_base_url and self.default_ai_model.strip())
        return False


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
