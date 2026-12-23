"""Integration tests for conversation CRUD, isolation, pagination, and cascade delete."""

from __future__ import annotations

from uuid import UUID

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.message import Message


async def test_create_list_retrieve_rename_delete_conversation(
    client: AsyncClient,
    db_session: AsyncSession,
    register_and_login,
) -> None:
    alice = await register_and_login(client, email="alice@example.com")
    headers = alice["headers"]

    # Create with default title
    create_resp = await client.post("/api/v1/conversations", headers=headers, json={})
    assert create_resp.status_code == 201
    conv = create_resp.json()
    conv_id = conv["id"]
    assert conv["title"] == "New conversation"
    assert conv["created_at"].endswith("Z")

    # Add a chat message to verify cascade deletion later
    msg_resp = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=headers,
        json={"content": "Hello"},
    )
    assert msg_resp.status_code == 200

    # List conversations
    list_resp = await client.get("/api/v1/conversations", headers=headers)
    assert list_resp.status_code == 200
    assert list_resp.json()["pagination"] == {"limit": 20, "offset": 0, "total": 1}
    assert list_resp.json()["items"][0]["id"] == conv_id

    # Retrieve conversation detail with messages
    detail_resp = await client.get(f"/api/v1/conversations/{conv_id}", headers=headers)
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["id"] == conv_id
    assert len(detail["messages"]) == 2
    assert detail["messages_pagination"]["total"] == 2

    # Rename conversation
    rename_resp = await client.patch(
        f"/api/v1/conversations/{conv_id}",
        headers=headers,
        json={"title": "Renamed Title"},
    )
    assert rename_resp.status_code == 200
    assert rename_resp.json()["title"] == "Renamed Title"

    # Delete conversation and verify messages are cascade-deleted
    delete_resp = await client.delete(f"/api/v1/conversations/{conv_id}", headers=headers)
    assert delete_resp.status_code == 204

    after_delete = await client.get(f"/api/v1/conversations/{conv_id}", headers=headers)
    assert after_delete.status_code == 404

    remaining_messages = (
        (await db_session.execute(select(Message).where(Message.conversation_id == UUID(conv_id))))
        .scalars()
        .all()
    )
    assert remaining_messages == []


async def test_conversation_ownership_isolation(client: AsyncClient, register_and_login) -> None:
    alice = await register_and_login(client, email="alice@example.com")
    bob = await register_and_login(client, email="bob@example.com")

    create_resp = await client.post(
        "/api/v1/conversations",
        headers=alice["headers"],
        json={"title": "Alice private"},
    )
    conv_id = create_resp.json()["id"]

    # Bob's list does not contain Alice's conversation
    bob_list = await client.get("/api/v1/conversations", headers=bob["headers"])
    assert bob_list.status_code == 200
    assert bob_list.json()["items"] == []
    assert bob_list.json()["pagination"]["total"] == 0

    # Bob cannot read, rename, delete, or send messages to Alice's conversation
    assert (
        await client.get(f"/api/v1/conversations/{conv_id}", headers=bob["headers"])
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/conversations/{conv_id}",
            headers=bob["headers"],
            json={"title": "Hijacked"},
        )
    ).status_code == 404
    assert (
        await client.delete(f"/api/v1/conversations/{conv_id}", headers=bob["headers"])
    ).status_code == 404
    assert (
        await client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            headers=bob["headers"],
            json={"content": "Sneaky"},
        )
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/conversations/{conv_id}/messages", headers=bob["headers"])
    ).status_code == 404
    assert (
        await client.post(
            f"/api/v1/conversations/{conv_id}/messages/stream",
            headers=bob["headers"],
            json={"content": "Sneaky stream"},
        )
    ).status_code == 404


async def test_conversation_pagination_and_validation(
    client: AsyncClient,
    register_and_login,
) -> None:
    alice = await register_and_login(client, email="pager@example.com")
    headers = alice["headers"]

    for i in range(5):
        resp = await client.post(
            "/api/v1/conversations",
            headers=headers,
            json={"title": f"Chat {i}"},
        )
        assert resp.status_code == 201

    page = await client.get("/api/v1/conversations?limit=2&offset=1", headers=headers)
    assert page.status_code == 200
    body = page.json()
    assert len(body["items"]) == 2
    assert body["pagination"] == {"limit": 2, "offset": 1, "total": 5}

    invalid_limit = await client.get("/api/v1/conversations?limit=101", headers=headers)
    assert invalid_limit.status_code == 422
    assert invalid_limit.json()["error"]["code"] == "VALIDATION_ERROR"

    invalid_offset = await client.get("/api/v1/conversations?offset=-1", headers=headers)
    assert invalid_offset.status_code == 422
    assert invalid_offset.json()["error"]["code"] == "VALIDATION_ERROR"
