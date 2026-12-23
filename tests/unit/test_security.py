"""Unit tests for Argon2 password hashing and JWT token helpers."""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.core.errors import UnauthorizedError
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_password_hash_and_verify() -> None:
    password = "my-super-secret-password"
    hashed = hash_password(password)
    assert hashed != password
    assert hashed.startswith("$argon2")
    assert verify_password(password, hashed) is True
    assert verify_password("wrong-password", hashed) is False
    assert verify_password(password, "not-a-valid-hash") is False


def test_jwt_round_trip() -> None:
    user_id = uuid4()
    secret = "s" * 40
    token, expires_in = create_access_token(
        subject=user_id,
        secret_key=secret,
        expires_minutes=30,
    )
    assert expires_in == 1800
    payload = decode_access_token(token, secret_key=secret)
    assert payload.subject == user_id


def test_jwt_rejects_wrong_secret() -> None:
    token, _ = create_access_token(subject=uuid4(), secret_key="a" * 40)
    with pytest.raises(UnauthorizedError):
        decode_access_token(token, secret_key="b" * 40)


def test_jwt_rejects_wrong_type() -> None:
    token, _ = create_access_token(
        subject=uuid4(),
        secret_key="a" * 40,
        extra_claims={"type": "refresh"},
    )
    with pytest.raises(UnauthorizedError):
        decode_access_token(token, secret_key="a" * 40)
