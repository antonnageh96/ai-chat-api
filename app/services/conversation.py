"""Conversation CRUD service with strict ownership enforcement."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.db.models.conversation import Conversation
from app.db.models.message import Message
from app.repositories.conversation import ConversationRepository
from app.repositories.message import MessageRepository
from app.schemas.conversation import (
    DEFAULT_CONVERSATION_TITLE,
    ConversationCreateRequest,
    ConversationUpdateRequest,
)


class ConversationService:
    """Manage user-owned conversations and enforce resource isolation."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._conversations = ConversationRepository(session)
        self._messages = MessageRepository(session)

    async def create_conversation(
        self,
        *,
        user_id: UUID,
        payload: ConversationCreateRequest,
    ) -> Conversation:
        title = payload.title or DEFAULT_CONVERSATION_TITLE
        conversation = await self._conversations.create(user_id=user_id, title=title)
        await self._session.commit()
        return conversation

    async def list_conversations(
        self,
        *,
        user_id: UUID,
        limit: int,
        offset: int,
    ) -> tuple[list[Conversation], int]:
        return await self._conversations.list_for_user(
            user_id=user_id,
            limit=limit,
            offset=offset,
        )

    async def get_owned_conversation(
        self,
        *,
        user_id: UUID,
        conversation_id: UUID,
    ) -> Conversation:
        """Return the conversation if owned by ``user_id``, otherwise raise 404."""
        conversation = await self._conversations.get_by_id_for_user(
            conversation_id,
            user_id=user_id,
        )
        if conversation is None:
            raise NotFoundError("Conversation not found.")
        return conversation

    async def get_conversation_with_messages(
        self,
        *,
        user_id: UUID,
        conversation_id: UUID,
        limit: int,
        offset: int,
    ) -> tuple[Conversation, list[Message], int]:
        conversation = await self.get_owned_conversation(
            user_id=user_id,
            conversation_id=conversation_id,
        )
        messages, total = await self._messages.list_for_conversation(
            conversation_id=conversation.id,
            limit=limit,
            offset=offset,
        )
        return conversation, messages, total

    async def rename_conversation(
        self,
        *,
        user_id: UUID,
        conversation_id: UUID,
        payload: ConversationUpdateRequest,
    ) -> Conversation:
        conversation = await self.get_owned_conversation(
            user_id=user_id,
            conversation_id=conversation_id,
        )
        updated = await self._conversations.rename(conversation, title=payload.title)
        await self._session.commit()
        return updated

    async def delete_conversation(
        self,
        *,
        user_id: UUID,
        conversation_id: UUID,
    ) -> None:
        conversation = await self.get_owned_conversation(
            user_id=user_id,
            conversation_id=conversation_id,
        )
        await self._conversations.delete(conversation)
        await self._session.commit()
