"""FastAPI dependency injection providers."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.base import AIProvider
from app.core.config import Settings
from app.core.errors import UnauthorizedError
from app.core.security import decode_access_token
from app.db.models.user import User
from app.repositories.user import UserRepository

bearer_scheme = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    """Return the active ``Settings`` stored on application state."""
    return request.app.state.settings  # type: ignore[no-any-return]


def get_session_factory(request: Request) -> async_sessionmaker[AsyncSession]:
    """Return the active async session factory stored on application state."""
    return request.app.state.session_factory  # type: ignore[no-any-return]


async def get_db_session(
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> AsyncIterator[AsyncSession]:
    """Yield an async SQLAlchemy session scoped to a single request."""
    async with session_factory() as session:
        yield session


def get_ai_provider(request: Request) -> AIProvider:
    """Return the active ``AIProvider`` adapter stored on application state."""
    return request.app.state.ai_provider  # type: ignore[no-any-return]


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> User:
    """Validate the Bearer JWT and return the active authenticated user."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise UnauthorizedError("Missing or invalid authorization header.")

    token_payload = decode_access_token(
        credentials.credentials,
        secret_key=settings.secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )

    user = await UserRepository(session).get_by_id(token_payload.subject)
    if user is None or not user.is_active:
        raise UnauthorizedError("Authentication token is no longer valid.")
    return user


AppSettings = Annotated[Settings, Depends(get_app_settings)]
DBSession = Annotated[AsyncSession, Depends(get_db_session)]
SessionFactory = Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)]
CurrentAIProvider = Annotated[AIProvider, Depends(get_ai_provider)]
CurrentUser = Annotated[User, Depends(get_current_user)]
