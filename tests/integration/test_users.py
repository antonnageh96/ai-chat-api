"""Integration tests for user profile endpoints."""

from __future__ import annotations

from httpx import AsyncClient


async def test_get_and_update_user_profile(client: AsyncClient, register_and_login) -> None:
    auth = await register_and_login(client, email="profile@example.com", display_name="Initial")
    headers = auth["headers"]

    get_resp = await client.get("/api/v1/users/me", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["display_name"] == "Initial"

    patch_resp = await client.patch(
        "/api/v1/users/me",
        headers=headers,
        json={"display_name": "Updated Name"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["display_name"] == "Updated Name"

    forbidden_field = await client.patch(
        "/api/v1/users/me",
        headers=headers,
        json={"display_name": "Nope", "is_active": False},
    )
    assert forbidden_field.status_code == 422
    assert forbidden_field.json()["error"]["code"] == "VALIDATION_ERROR"
