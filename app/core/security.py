"""Argon2 password hashing and JWT access-token helpers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from jwt.exceptions import InvalidTokenError

from app.core.errors import UnauthorizedError
from app.utils.time import utc_now

_password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against its stored Argon2 hash."""
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """Return True if the stored Argon2 hash uses outdated parameters."""
    return _password_hasher.check_needs_rehash(password_hash)


@dataclass(frozen=True, slots=True)
class TokenPayload:
    """Decoded claims extracted from a validated JWT access token."""

    subject: UUID
    issued_at: datetime
    expires_at: datetime


def create_access_token(
    *,
    subject: UUID,
    secret_key: str,
    algorithm: str = "HS256",
    expires_minutes: int = 60,
    extra_claims: dict[str, Any] | None = None,
) -> tuple[str, int]:
    """Create a signed JWT access token and return ``(token, expires_in_seconds)``."""
    now = utc_now()
    expires_delta = timedelta(minutes=expires_minutes)
    expire_at = now + expires_delta

    payload: dict[str, Any] = {
        "sub": str(subject),
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(expire_at.timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)

    token = jwt.encode(payload, secret_key, algorithm=algorithm)
    return token, int(expires_delta.total_seconds())


def decode_access_token(
    token: str,
    *,
    secret_key: str,
    algorithm: str = "HS256",
) -> TokenPayload:
    """Validate and decode a JWT access token, raising ``UnauthorizedError`` on failure."""
    try:
        payload = jwt.decode(
            token,
            secret_key,
            algorithms=[algorithm],
            options={"require": ["sub", "iat", "exp"]},
        )
    except InvalidTokenError as exc:
        raise UnauthorizedError("Invalid or expired authentication token.") from exc

    if payload.get("type") != "access":
        raise UnauthorizedError("Invalid token type.")

    raw_sub = payload.get("sub")
    if not isinstance(raw_sub, str):
        raise UnauthorizedError("Invalid token subject.")

    try:
        subject = UUID(raw_sub)
    except ValueError as exc:
        raise UnauthorizedError("Invalid token subject.") from exc

    from datetime import UTC

    issued_at = datetime.fromtimestamp(payload["iat"], tz=UTC)
    expires_at = datetime.fromtimestamp(payload["exp"], tz=UTC)
    return TokenPayload(subject=subject, issued_at=issued_at, expires_at=expires_at)
