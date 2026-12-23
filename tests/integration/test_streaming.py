"""Integration tests for SSE streaming endpoint and failure/disconnect handling."""

from __future__ import annotations

import asyncio
import contextlib
import json

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import AIProviderError
from app.db.models.message import Message, MessageRole, MessageStatus
from app.services.chat import ChatService
from tests.fakes import FakeAIProvider


def _parse_sse_events(raw_text: str) -> list[tuple[str, dict[str, object]]]:
    events: list[tuple[str, dict[str, object]]] = []
    for block in raw_text.strip().split("\n\n"):
        if not block.strip():
            continue
        event_name = ""
        data_line = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line[len("event:") :].strip()
            elif line.startswith("data:"):
                data_line = line[len("data:") :].strip()
        if event_name and data_line:
            events.append((event_name, json.loads(data_line)))
    return events


async def test_stream_message_success_and_persistence(
    client: AsyncClient,
    fake_ai: FakeAIProvider,
    register_and_login,
) -> None:
    fake_ai.stream_chunks = ["FastAPI ", "is ", "fast."]
    auth = await register_and_login(client, email="stream@example.com")
    headers = auth["headers"]
    conv_id = (await client.post("/api/v1/conversations", headers=headers, json={})).json()["id"]

    async with client.stream(
        "POST",
        f"/api/v1/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={"content": "Explain FastAPI"},
    ) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        raw_body = (await response.aread()).decode("utf-8")

    events = _parse_sse_events(raw_body)
    assert events[0][0] == "message_start"
    assert events[0][1]["conversation_id"] == conv_id
    token_texts = [data["text"] for name, data in events if name == "token"]
    assert token_texts == ["FastAPI ", "is ", "fast."]
    assert events[-1][0] == "message_complete"
    assert events[-1][1]["content"] == "FastAPI is fast."

    history = (
        await client.get(f"/api/v1/conversations/{conv_id}/messages", headers=headers)
    ).json()
    assert history["pagination"]["total"] == 2
    assert history["items"][0]["role"] == "user"
    assert history["items"][0]["status"] == "completed"
    assert history["items"][1]["role"] == "assistant"
    assert history["items"][1]["content"] == "FastAPI is fast."
    assert history["items"][1]["status"] == "completed"


async def test_stream_message_provider_error_emits_error_event(
    client: AsyncClient,
    fake_ai: FakeAIProvider,
    register_and_login,
) -> None:
    fake_ai.stream_chunks = ["partial ", "text"]
    fake_ai.stream_error_after_chunks = 1
    fake_ai.error_to_raise = AIProviderError("The AI provider could not complete the request.")

    auth = await register_and_login(client, email="streamerr@example.com")
    headers = auth["headers"]
    conv_id = (await client.post("/api/v1/conversations", headers=headers, json={})).json()["id"]

    async with client.stream(
        "POST",
        f"/api/v1/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={"content": "Cause stream error"},
    ) as response:
        assert response.status_code == 200
        raw_body = (await response.aread()).decode("utf-8")

    events = _parse_sse_events(raw_body)
    event_names = [name for name, _ in events]
    assert event_names == ["message_start", "token", "error"]
    assert events[-1][1]["code"] == "AI_PROVIDER_ERROR"

    # No partial assistant message should be persisted
    history = (
        await client.get(f"/api/v1/conversations/{conv_id}/messages", headers=headers)
    ).json()
    assert history["pagination"]["total"] == 1
    assert history["items"][0]["role"] == "user"
    assert history["items"][0]["status"] == "failed"


async def test_stream_disconnect_marks_user_message_failed_without_partial_reply(
    client: AsyncClient,
    db_session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
    test_settings: Settings,
    register_and_login,
) -> None:
    from uuid import UUID

    auth = await register_and_login(client, email="disc@example.com")
    headers = auth["headers"]
    user_id = UUID(str(auth["user"]["id"]))  # type: ignore[index]
    conv_id = UUID(
        (await client.post("/api/v1/conversations", headers=headers, json={})).json()["id"]
    )

    fake_ai = FakeAIProvider(stream_chunks=["one ", "two ", "three"], stream_delay_seconds=0.05)
    service = ChatService(db_session, test_settings, fake_ai)
    prepared = await service.prepare_stream(
        user_id=user_id,
        conversation_id=conv_id,
        content="Disconnect test",
    )

    # Simulate cancellation directly inside generator
    gen = service.stream_events(
        prepared=prepared,
        session_factory=session_factory,
        user_id=user_id,
    )
    await gen.__anext__()
    await gen.__anext__()
    with contextlib.suppress(asyncio.CancelledError):
        await gen.athrow(asyncio.CancelledError())

    async with session_factory() as verify_db:
        messages = (
            (await verify_db.execute(select(Message).where(Message.conversation_id == conv_id)))
            .scalars()
            .all()
        )
        assert len(messages) == 1
        assert messages[0].role == MessageRole.USER.value
        assert messages[0].status == MessageStatus.FAILED.value
