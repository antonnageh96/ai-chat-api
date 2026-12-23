"""Factory for constructing the configured AI provider adapter."""

from __future__ import annotations

from app.ai.base import AIProvider
from app.ai.providers.openai_compatible import OpenAICompatibleProvider
from app.ai.providers.unconfigured import UnconfiguredAIProvider
from app.core.config import Settings


def build_ai_provider(settings: Settings) -> AIProvider:
    """Create the active ``AIProvider`` instance from application settings."""
    provider_name = settings.ai_provider.strip().lower()

    if provider_name in {"", "none", "unconfigured"}:
        return UnconfiguredAIProvider(
            "No AI provider is configured. Set AI_PROVIDER, AI_API_KEY, and DEFAULT_AI_MODEL."
        )

    if provider_name == "openai_compatible":
        if settings.ai_api_key is None or not settings.ai_api_key.get_secret_value().strip():
            return UnconfiguredAIProvider(
                "AI_API_KEY is missing. Configure AI_API_KEY to enable chat completions."
            )
        if not settings.default_ai_model.strip():
            return UnconfiguredAIProvider(
                "DEFAULT_AI_MODEL is missing. Configure DEFAULT_AI_MODEL to enable chat."
            )
        return OpenAICompatibleProvider(
            api_key=settings.ai_api_key.get_secret_value(),
            base_url=settings.ai_base_url,
            default_model=settings.default_ai_model,
        )

    return UnconfiguredAIProvider(
        f"Unsupported AI provider '{provider_name}'. Set AI_PROVIDER to a supported adapter."
    )
