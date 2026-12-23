"""Deterministic fake AI providers for unit and integration testing."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from app.ai.base import AIProvider, AIRequest, AIResponse, AIStreamEvent


@dataclass
class FakeAIProvider(AIProvider):
    """Configurable fake provider that records requests without calling external APIs."""

    reply_text: str = "Hello from the fake AI provider."
    stream_chunks: list[str] = field(default_factory=lambda: ["Hello ", "from ", "stream."])
    configured: bool = True
    error_to_raise: Exception | None = None
    stream_error_after_chunks: int | None = None
    stream_delay_seconds: float = 0.0
    model_override: str | None = None
    token_usage: dict[str, int] | None = field(
        default_factory=lambda: {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20}
    )
    requests: list[AIRequest] = field(default_factory=list)

    @property
    def provider_name(self) -> str:
        return "fake"

    @property
    def is_configured(self) -> bool:
        return self.configured

    async def generate_reply(self, request: AIRequest) -> AIResponse:
        self.requests.append(request)
        if self.error_to_raise is not None:
            raise self.error_to_raise
        return AIResponse(
            content=self.reply_text,
            provider=self.provider_name,
            model=self.model_override or request.model,
            token_usage=self.token_usage,
        )

    async def stream_reply(self, request: AIRequest) -> AsyncIterator[AIStreamEvent]:
        self.requests.append(request)
        if self.error_to_raise is not None and self.stream_error_after_chunks is None:
            raise self.error_to_raise

        for index, chunk in enumerate(self.stream_chunks):
            if (
                self.stream_error_after_chunks is not None
                and index == self.stream_error_after_chunks
                and self.error_to_raise is not None
            ):
                raise self.error_to_raise
            if self.stream_delay_seconds > 0:
                await asyncio.sleep(self.stream_delay_seconds)
            yield AIStreamEvent(text=chunk, model=self.model_override or request.model)

        yield AIStreamEvent(
            is_final=True,
            model=self.model_override or request.model,
            token_usage=self.token_usage,
        )
