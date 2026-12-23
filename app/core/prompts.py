"""Server-controlled system prompt helpers."""

from __future__ import annotations

from app.core.config import Settings

DEFAULT_SYSTEM_PROMPT = "You are a helpful, accurate, and safe AI assistant."


def get_system_prompt(settings: Settings) -> str:
    """Return the server-controlled system prompt (never supplied by clients)."""
    prompt = settings.ai_system_prompt.strip()
    return prompt or DEFAULT_SYSTEM_PROMPT
