"""Fallback provider used when AI credentials are missing or disabled."""

from __future__ import annotations

from collections.abc import AsyncIterator

from app.ai.base import AIProvider, AIRequest, AIResponse, AIStreamEvent
from app.core.errors import AIProviderNotConfiguredError


class UnconfiguredAIProvider(AIProvider):
    """Allows the API to boot cleanly while rejecting chat calls with HTTP 503."""

    def __init__(self, reason: str | None = None) -> None:
        self._reason = reason or (
            "The AI provider is not configured. Set AI_PROVIDER, AI_API_KEY, and DEFAULT_AI_MODEL."
        )

    @property
    def provider_name(self) -> str:
        return "unconfigured"

    @property
    def is_configured(self) -> bool:
        return False

    async def generate_reply(self, request: AIRequest) -> AIResponse:
        del request
        raise AIProviderNotConfiguredError(self._reason)

    async def stream_reply(self, request: AIRequest) -> AsyncIterator[AIStreamEvent]:
        del request
        raise AIProviderNotConfiguredError(self._reason)
        yield AIStreamEvent()  # pragma: no cover - marks function as an async generator
