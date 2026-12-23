"""OpenAI-compatible Chat Completions HTTP provider adapter.

Works with OpenAI as well as any service exposing a compatible
``POST {base_url}/chat/completions`` endpoint (e.g., OpenRouter, Groq, vLLM, Ollama).
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.ai.base import AIProvider, AIRequest, AIResponse, AIStreamEvent
from app.core.errors import AIProviderError, AIProviderTimeoutError

logger = logging.getLogger(__name__)


class OpenAICompatibleProvider(AIProvider):
    """Async HTTP adapter for OpenAI-compatible chat completion APIs."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        default_model: str = "gpt-4o-mini",
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._default_model = default_model
        self._external_client = client

    @property
    def provider_name(self) -> str:
        return "openai_compatible"

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key.strip() and self._base_url and self._default_model.strip())

    def _build_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _build_payload(self, request: AIRequest, *, stream: bool) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": request.model or self._default_model,
            "messages": [
                {"role": message.role, "content": message.content} for message in request.messages
            ],
            "stream": stream,
        }
        if request.temperature is not None:
            payload["temperature"] = request.temperature
        return payload

    def _endpoint_url(self) -> str:
        return f"{self._base_url}/chat/completions"

    async def generate_reply(self, request: AIRequest) -> AIResponse:
        """Request a complete non-streaming chat completion."""
        payload = self._build_payload(request, stream=False)
        timeout = httpx.Timeout(request.timeout_seconds)

        try:
            if self._external_client is not None:
                response = await self._external_client.post(
                    self._endpoint_url(),
                    headers=self._build_headers(),
                    json=payload,
                    timeout=timeout,
                )
            else:
                async with httpx.AsyncClient(timeout=timeout) as client:
                    response = await client.post(
                        self._endpoint_url(),
                        headers=self._build_headers(),
                        json=payload,
                    )
        except httpx.TimeoutException as exc:
            logger.warning(
                "AI provider request timed out",
                extra={"provider": self.provider_name, "model": payload["model"]},
            )
            raise AIProviderTimeoutError("The AI provider request timed out.") from exc
        except httpx.RequestError as exc:
            logger.warning(
                "AI provider network error",
                extra={"provider": self.provider_name, "error_type": type(exc).__name__},
            )
            raise AIProviderError("The AI provider could not be reached.") from exc

        if response.status_code >= 400:
            logger.warning(
                "AI provider returned error status",
                extra={
                    "provider": self.provider_name,
                    "status_code": response.status_code,
                    "model": payload["model"],
                },
            )
            raise AIProviderError(self._safe_error_message(response.status_code))

        try:
            data = response.json()
            choices = data["choices"]
            if not isinstance(choices, list) or not choices:
                raise KeyError("choices")
            content = choices[0]["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise ValueError("empty content")
        except (ValueError, KeyError, TypeError) as exc:
            logger.warning(
                "AI provider returned malformed response",
                extra={"provider": self.provider_name, "model": payload["model"]},
            )
            raise AIProviderError("The AI provider returned an invalid response.") from exc

        model = data.get("model") if isinstance(data.get("model"), str) else payload["model"]
        token_usage = self._extract_token_usage(data.get("usage"))
        return AIResponse(
            content=content,
            provider=self.provider_name,
            model=model,
            token_usage=token_usage,
        )

    async def stream_reply(self, request: AIRequest) -> AsyncIterator[AIStreamEvent]:
        """Stream token deltas from an OpenAI-compatible SSE endpoint."""
        payload = self._build_payload(request, stream=True)
        timeout = httpx.Timeout(request.timeout_seconds)
        headers = self._build_headers()
        headers["Accept"] = "text/event-stream"

        if self._external_client is not None:
            async for event in self._stream_with_client(
                self._external_client,
                headers=headers,
                payload=payload,
                request_timeout=timeout,
            ):
                yield event
        else:
            async with httpx.AsyncClient(timeout=timeout) as client:
                async for event in self._stream_with_client(
                    client,
                    headers=headers,
                    payload=payload,
                    request_timeout=timeout,
                ):
                    yield event

    async def _stream_with_client(
        self,
        client: httpx.AsyncClient,
        *,
        headers: dict[str, str],
        payload: dict[str, Any],
        request_timeout: httpx.Timeout,
    ) -> AsyncIterator[AIStreamEvent]:
        saw_done = False
        last_model: str = payload["model"]
        last_usage: dict[str, Any] | None = None

        try:
            async with client.stream(
                "POST",
                self._endpoint_url(),
                headers=headers,
                json=payload,
                timeout=request_timeout,
            ) as response:
                if response.status_code >= 400:
                    logger.warning(
                        "AI provider streaming returned error status",
                        extra={
                            "provider": self.provider_name,
                            "status_code": response.status_code,
                            "model": payload["model"],
                        },
                    )
                    raise AIProviderError(self._safe_error_message(response.status_code))

                async for raw_line in response.aiter_lines():
                    line = raw_line.strip()
                    if not line or line.startswith(":"):
                        continue
                    if not line.startswith("data:"):
                        continue

                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        saw_done = True
                        break

                    try:
                        chunk = json.loads(data_str)
                    except json.JSONDecodeError as exc:
                        logger.warning(
                            "AI provider emitted invalid JSON stream chunk",
                            extra={"provider": self.provider_name},
                        )
                        raise AIProviderError(
                            "The AI provider returned an invalid streaming chunk."
                        ) from exc

                    if isinstance(chunk.get("model"), str):
                        last_model = chunk["model"]
                    if chunk.get("usage") is not None:
                        last_usage = self._extract_token_usage(chunk.get("usage"))

                    choices = chunk.get("choices") or []
                    if not isinstance(choices, list) or not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    text = delta.get("content")
                    if isinstance(text, str) and text:
                        yield AIStreamEvent(text=text, model=last_model)
        except httpx.TimeoutException as exc:
            logger.warning(
                "AI provider stream timed out",
                extra={"provider": self.provider_name, "model": payload["model"]},
            )
            raise AIProviderTimeoutError("The AI provider request timed out.") from exc
        except httpx.RequestError as exc:
            logger.warning(
                "AI provider stream network error",
                extra={"provider": self.provider_name, "error_type": type(exc).__name__},
            )
            raise AIProviderError("The AI provider could not be reached.") from exc

        if saw_done or last_usage is not None:
            yield AIStreamEvent(is_final=True, model=last_model, token_usage=last_usage)
        else:
            yield AIStreamEvent(is_final=True, model=last_model)

    @staticmethod
    def _extract_token_usage(usage: object) -> dict[str, int] | None:
        if not isinstance(usage, dict):
            return None
        extracted: dict[str, int] = {}
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
            value = usage.get(key)
            if isinstance(value, int):
                extracted[key] = value
        return extracted or None

    @staticmethod
    def _safe_error_message(status_code: int) -> str:
        if status_code == 400:
            return "The AI provider rejected the request (possibly due to context limits)."
        if status_code in {401, 403}:
            return "The AI provider rejected the configured credentials."
        if status_code == 429:
            return "The AI provider rate limit was exceeded. Please try again shortly."
        return "The AI provider could not complete the request."
