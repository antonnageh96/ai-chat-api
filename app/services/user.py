"""User profile service."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.user import User
from app.repositories.user import UserRepository
from app.schemas.user import UserUpdateRequest


class UserService:
    """Business logic for viewing and updating the authenticated user's profile."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._users = UserRepository(session)

    async def update_profile(self, user: User, payload: UserUpdateRequest) -> User:
        """Update allowed non-privileged fields on the current user."""
        if "display_name" in payload.model_fields_set:
            await self._users.update_display_name(user, display_name=payload.display_name)
            await self._session.commit()
        return user
