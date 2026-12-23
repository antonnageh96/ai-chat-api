"""Unit tests for the OpenAI-compatible AI provider adapter."""

from __future__ import annotations

import json

import httpx
import pytest

from app.ai.base import AIMessage, AIRequest
from app.ai.providers.openai_compatible import OpenAICompatibleProvider
from app.core.errors import AIProviderError, AIProviderTimeoutError


def _sample_request() -> AIRequest:
    return AIRequest(
        messages=[
            AIMessage(role="system", content="You are helpful."),
            AIMessage(role="user", content="Hi!"),
        ],
        model="gpt-4o-mini",
        temperature=0.3,
        timeout_seconds=5.0,
    )


async def test_generate_reply_success() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer test-key"
        body = json.loads(request.content)
        assert body["model"] == "gpt-4o-mini"
        assert body["stream"] is False
        return httpx.Response(
            200,
            json={
                "model": "gpt-4o-mini",
                "choices": [{"message": {"role": "assistant", "content": "Hello!"}}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        provider = OpenAICompatibleProvider(
            api_key="test-key",
            base_url="https://api.example.com/v1",
            client=http_client,
        )
        result = await provider.generate_reply(_sample_request())

    assert result.content == "Hello!"
    assert result.provider == "openai_compatible"
    assert result.model == "gpt-4o-mini"
    assert result.token_usage == {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7}


async def test_generate_reply_timeout() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        provider = OpenAICompatibleProvider(api_key="test-key", client=http_client)
        with pytest.raises(AIProviderTimeoutError):
            await provider.generate_reply(_sample_request())


async def test_generate_reply_http_error_sanitizes_secret() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text="bad key super-secret-key")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        provider = OpenAICompatibleProvider(api_key="super-secret-key", client=http_client)
        with pytest.raises(AIProviderError) as exc_info:
            await provider.generate_reply(_sample_request())
        assert "super-secret-key" not in exc_info.value.message


async def test_generate_reply_malformed_json() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"unexpected": True})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        provider = OpenAICompatibleProvider(api_key="test-key", client=http_client)
        with pytest.raises(AIProviderError):
            await provider.generate_reply(_sample_request())


async def test_stream_reply_success() -> None:
    sse_payload = (
        'data: {"model":"gpt-4o-mini","choices":[{"delta":{"content":"Fast"}}]}\n\n'
        'data: {"model":"gpt-4o-mini","choices":[{"delta":{"content":"API"}}]}\n\n'
        "data: [DONE]\n\n"
    )

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=sse_payload.encode("utf-8"),
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        provider = OpenAICompatibleProvider(api_key="test-key", client=http_client)
        events = [event async for event in provider.stream_reply(_sample_request())]

    texts = [e.text for e in events if e.text]
    assert texts == ["Fast", "API"]
    assert events[-1].is_final is True
