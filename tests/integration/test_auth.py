"""Integration tests for registration, login, password hashing, and auth guards."""

from __future__ import annotations

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.user import User


async def test_register_success_and_password_is_hashed(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": "Alice@Example.com", "password": "strong-password-123"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "alice@example.com"
    assert "password" not in data
    assert "password_hash" not in data
    assert data["created_at"].endswith("Z")

    result = await db_session.execute(select(User).where(User.email == "alice@example.com"))
    user = result.scalar_one()
    assert user.password_hash != "strong-password-123"
    assert user.password_hash.startswith("$argon2")


async def test_register_duplicate_email_rejected(client: AsyncClient) -> None:
    payload = {"email": "dup@example.com", "password": "strong-password-123"}
    first = await client.post("/api/v1/auth/register", json=payload)
    assert first.status_code == 201

    second = await client.post(
        "/api/v1/auth/register",
        json={"email": "DUP@example.com", "password": "another-password-456"},
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "CONFLICT"


async def test_login_success_and_me(client: AsyncClient) -> None:
    await client.post(
        "/api/v1/auth/register",
        json={"email": "bob@example.com", "password": "strong-password-123"},
    )
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "bob@example.com", "password": "strong-password-123"},
    )
    assert login_resp.status_code == 200
    token_data = login_resp.json()
    assert token_data["token_type"] == "bearer"
    assert token_data["expires_in"] == 3600

    me_resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token_data['access_token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "bob@example.com"
    assert "password_hash" not in me_resp.json()


async def test_login_invalid_credentials_generic_error(client: AsyncClient) -> None:
    await client.post(
        "/api/v1/auth/register",
        json={"email": "carol@example.com", "password": "strong-password-123"},
    )

    unknown = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "wrong-password"},
    )
    wrong_pw = await client.post(
        "/api/v1/auth/login",
        json={"email": "carol@example.com", "password": "wrong-password"},
    )
    assert unknown.status_code == 401
    assert wrong_pw.status_code == 401
    assert unknown.json()["error"]["code"] == "UNAUTHORIZED"
    assert unknown.json()["error"]["message"] == wrong_pw.json()["error"]["message"]


async def test_protected_endpoint_rejects_missing_or_invalid_token(client: AsyncClient) -> None:
    missing = await client.get("/api/v1/auth/me")
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "UNAUTHORIZED"

    invalid = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer invalid.jwt.token"},
    )
    assert invalid.status_code == 401
    assert invalid.json()["error"]["code"] == "UNAUTHORIZED"


async def test_register_rejects_short_password(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": "short@example.com", "password": "short"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
