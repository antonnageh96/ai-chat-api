"""Repository for Conversation persistence operations."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.conversation import Conversation
from app.utils.time import utc_now


class ConversationRepository:
    """Data-access layer for user-scoped conversation records."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, *, user_id: UUID, title: str) -> Conversation:
        now = utc_now()
        conversation = Conversation(
            user_id=user_id,
            title=title,
            created_at=now,
            updated_at=now,
        )
        self._session.add(conversation)
        await self._session.flush()
        await self._session.refresh(conversation)
        return conversation

    async def get_by_id_for_user(
        self,
        conversation_id: UUID,
        *,
        user_id: UUID,
    ) -> Conversation | None:
        stmt = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_for_user(
        self,
        *,
        user_id: UUID,
        limit: int,
        offset: int,
    ) -> tuple[list[Conversation], int]:
        count_stmt = (
            select(func.count()).select_from(Conversation).where(Conversation.user_id == user_id)
        )
        total = int((await self._session.execute(count_stmt)).scalar_one())

        stmt = (
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
            .limit(limit)
            .offset(offset)
        )
        items = list((await self._session.execute(stmt)).scalars().all())
        return items, total

    async def rename(self, conversation: Conversation, *, title: str) -> Conversation:
        conversation.title = title
        conversation.updated_at = utc_now()
        await self._session.flush()
        await self._session.refresh(conversation)
        return conversation

    async def touch(self, conversation: Conversation) -> None:
        conversation.updated_at = utc_now()
        await self._session.flush()

    async def delete(self, conversation: Conversation) -> None:
        await self._session.delete(conversation)
        await self._session.flush()
