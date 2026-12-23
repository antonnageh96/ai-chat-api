"""Authentication service handling registration, login, and token issuance."""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import ConflictError, UnauthorizedError
from app.core.security import (
    create_access_token,
    hash_password,
    password_needs_rehash,
    verify_password,
)
from app.db.models.user import User
from app.repositories.user import UserRepository
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse

# Pre-computed dummy hash keeps failed login timing closer to real password verification.
_DUMMY_PASSWORD_HASH = hash_password("dummy-password-for-timing-mitigation")


class AuthService:
    """User registration and JWT authentication business logic."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._users = UserRepository(session)

    async def register(self, payload: RegisterRequest) -> User:
        """Create a new user account with an Argon2-hashed password."""
        existing = await self._users.get_by_email(payload.email)
        if existing is not None:
            raise ConflictError("An account with this email already exists.")

        password_hash = hash_password(payload.password)
        try:
            user = await self._users.create(
                email=payload.email,
                password_hash=password_hash,
                display_name=payload.display_name,
            )
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictError("An account with this email already exists.") from exc
        return user

    async def login(self, payload: LoginRequest) -> TokenResponse:
        """Authenticate credentials and issue a signed JWT bearer token."""
        user = await self._users.get_by_email(payload.email)
        if user is None:
            verify_password(payload.password, _DUMMY_PASSWORD_HASH)
            raise UnauthorizedError("Invalid email or password.")

        if not verify_password(payload.password, user.password_hash):
            raise UnauthorizedError("Invalid email or password.")

        if not user.is_active:
            raise UnauthorizedError("Invalid email or password.")

        if password_needs_rehash(user.password_hash):
            await self._users.update_password_hash(
                user, password_hash=hash_password(payload.password)
            )
            await self._session.commit()

        token, expires_in = create_access_token(
            subject=user.id,
            secret_key=self._settings.secret_key.get_secret_value(),
            algorithm=self._settings.jwt_algorithm,
            expires_minutes=self._settings.access_token_expire_minutes,
        )
        return TokenResponse(access_token=token, token_type="bearer", expires_in=expires_in)
