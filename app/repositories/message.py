"""Repository for Message persistence operations."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.message import Message, MessageRole, MessageStatus
from app.utils.time import utc_now


class MessageRepository:
    """Data-access layer for conversation message records."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        *,
        conversation_id: UUID,
        role: MessageRole,
        content: str,
        status: MessageStatus = MessageStatus.COMPLETED,
        provider: str | None = None,
        model: str | None = None,
        token_usage: dict[str, Any] | None = None,
        message_id: UUID | None = None,
    ) -> Message:
        kwargs: dict[str, Any] = {
            "conversation_id": conversation_id,
            "role": role.value,
            "content": content,
            "status": status.value,
            "provider": provider,
            "model": model,
            "token_usage": token_usage,
            "created_at": utc_now(),
        }
        if message_id is not None:
            kwargs["id"] = message_id

        message = Message(**kwargs)
        self._session.add(message)
        await self._session.flush()
        await self._session.refresh(message)
        return message

    async def get_by_id(self, message_id: UUID) -> Message | None:
        stmt = select(Message).where(Message.id == message_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_for_conversation(
        self,
        *,
        conversation_id: UUID,
        limit: int,
        offset: int,
    ) -> tuple[list[Message], int]:
        count_stmt = (
            select(func.count())
            .select_from(Message)
            .where(Message.conversation_id == conversation_id)
        )
        total = int((await self._session.execute(count_stmt)).scalar_one())

        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc(), Message.id.asc())
            .limit(limit)
            .offset(offset)
        )
        items = list((await self._session.execute(stmt)).scalars().all())
        return items, total

    async def get_recent_context_messages(
        self,
        *,
        conversation_id: UUID,
        limit: int,
        include_message_id: UUID | None = None,
    ) -> list[Message]:
        """Load the most recent completed messages (plus the active user message) in order."""
        stmt = select(Message).where(Message.conversation_id == conversation_id)
        if include_message_id is not None:
            stmt = stmt.where(
                (Message.status == MessageStatus.COMPLETED.value)
                | (Message.id == include_message_id)
            )
        else:
            stmt = stmt.where(Message.status == MessageStatus.COMPLETED.value)

        stmt = stmt.order_by(Message.created_at.desc(), Message.id.desc()).limit(limit)
        recent_desc = list((await self._session.execute(stmt)).scalars().all())
        recent_desc.reverse()
        return recent_desc

    async def update_status(self, message: Message, *, status: MessageStatus) -> Message:
        message.status = status.value
        await self._session.flush()
        await self._session.refresh(message)
        return message
