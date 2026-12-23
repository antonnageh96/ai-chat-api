"""Abstract AI provider interface and vendor-neutral request/response types."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Literal

AIMessageRole = Literal["system", "user", "assistant"]


@dataclass(frozen=True, slots=True)
class AIMessage:
    """Single message passed to an AI provider adapter."""

    role: AIMessageRole
    content: str


@dataclass(frozen=True, slots=True)
class AIRequest:
    """Normalized request passed from the chat service to an AI provider."""

    messages: list[AIMessage]
    model: str
    temperature: float | None = None
    timeout_seconds: float = 60.0


@dataclass(frozen=True, slots=True)
class AIResponse:
    """Normalized non-streaming reply returned by an AI provider."""

    content: str
    provider: str
    model: str
    token_usage: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class AIStreamEvent:
    """Chunk emitted by a streaming AI provider adapter."""

    text: str = ""
    model: str | None = None
    token_usage: dict[str, Any] | None = None
    is_final: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


class AIProvider(ABC):
    """Replaceable interface isolating business logic from model vendors."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Stable identifier for the provider (non-secret)."""

    @property
    @abstractmethod
    def is_configured(self) -> bool:
        """Return True when required credentials and settings are available."""

    @abstractmethod
    async def generate_reply(self, request: AIRequest) -> AIResponse:
        """Generate a complete assistant reply for the given conversation context."""

    @abstractmethod
    def stream_reply(self, request: AIRequest) -> AsyncIterator[AIStreamEvent]:
        """Yield assistant reply chunks asynchronously as they arrive from the provider."""
