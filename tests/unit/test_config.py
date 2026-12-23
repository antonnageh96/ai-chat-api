"""Unit tests for configuration validation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_production_rejects_placeholder_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            debug=False,
            secret_key="replace-this-with-a-long-random-secret",
            _env_file=None,
        )


def test_production_rejects_debug_true() -> None:
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            debug=True,
            secret_key="a" * 40,
            _env_file=None,
        )


def test_production_rejects_wildcard_cors() -> None:
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            debug=False,
            secret_key="a" * 40,
            cors_origins="*",
            _env_file=None,
        )


def test_production_accepts_strong_config_and_disables_docs() -> None:
    settings = Settings(
        app_env="production",
        debug=False,
        secret_key="z" * 48,
        cors_origins="https://app.example.com",
        _env_file=None,
    )
    assert settings.docs_enabled is False
    assert settings.parsed_cors_origins == ["https://app.example.com"]


def test_empty_api_key_treated_as_unconfigured() -> None:
    settings = Settings(ai_api_key="   ", _env_file=None)
    assert settings.ai_api_key is None
    assert settings.is_ai_configured is False
