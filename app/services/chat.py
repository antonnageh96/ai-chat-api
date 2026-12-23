"""Chat orchestration service for normal and SSE streaming replies."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from fastapi.exceptions import RequestValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.base import AIMessage, AIProvider, AIRequest
from app.core.config import Settings
from app.core.errors import (
    AIProviderError,
    AIProviderNotConfiguredError,
    AppError,
    ErrorCode,
    NotFoundError,
)
from app.core.prompts import get_system_prompt
from app.db.models.message import Message, MessageRole, MessageStatus
from app.repositories.conversation import ConversationRepository
from app.repositories.message import MessageRepository
from app.utils.sse import format_sse_event

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class PreparedStream:
    """State prepared and persisted before an SSE stream begins."""

    conversation_id: UUID
    user_message_id: UUID
    assistant_message_id: UUID
    ai_request: AIRequest


class ChatService:
    """Coordinates persistence, context building, provider calls, and SSE streaming."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        ai_provider: AIProvider,
    ) -> None:
        self._session = session
        self._settings = settings
        self._provider = ai_provider
        self._conversations = ConversationRepository(session)
        self._messages = MessageRepository(session)

    def _validate_content_length(self, content: str) -> None:
        if len(content) > self._settings.max_message_length:
            raise RequestValidationError(
                [
                    {
                        "type": "string_too_long",
                        "loc": ("body", "content"),
                        "msg": (
                            f"Message content must not exceed "
                            f"{self._settings.max_message_length} characters."
                        ),
                    }
                ]
            )

    def _ensure_provider_configured(self) -> None:
        if not self._provider.is_configured:
            raise AIProviderNotConfiguredError()

    def _build_ai_request(self, history: list[Message]) -> AIRequest:
        messages = [AIMessage(role="system", content=get_system_prompt(self._settings))]
        for item in history:
            role = "user" if item.role == MessageRole.USER.value else "assistant"
            messages.append(AIMessage(role=role, content=item.content))
        return AIRequest(
            messages=messages,
            model=self._settings.default_ai_model,
            temperature=self._settings.ai_temperature,
            timeout_seconds=self._settings.ai_request_timeout_seconds,
        )

    async def list_messages(
        self,
        *,
        user_id: UUID,
        conversation_id: UUID,
        limit: int,
        offset: int,
    ) -> tuple[list[Message], int]:
        conversation = await self._conversations.get_by_id_for_user(
            conversation_id,
            user_id=user_id,
        )
        if conversation is None:
            raise NotFoundError("Conversation not found.")
        return await self._messages.list_for_conversation(
            conversation_id=conversation.id,
            limit=limit,
            offset=offset,
        )

    async def send_message(
        self,
        *,
        user_id: UUID,
        conversation_id: UUID,
        content: str,
    ) -> tuple[Message, Message]:
        """Persist a user message, invoke the AI provider, and persist the reply."""
        self._validate_content_length(content)

        conversation = await self._conversations.get_by_id_for_user(
            conversation_id,
            user_id=user_id,
        )
        if conversation is None:
            raise NotFoundError("Conversation not found.")

        self._ensure_provider_configured()

        user_message = await self._messages.create(
            conversation_id=conversation.id,
            role=MessageRole.USER,
            content=content,
            status=MessageStatus.PENDING,
        )
        await self._conversations.touch(conversation)
        await self._session.commit()

        history = await self._messages.get_recent_context_messages(
            conversation_id=conversation.id,
            limit=self._settings.max_context_messages,
            include_message_id=user_message.id,
        )
        ai_request = self._build_ai_request(history)

        try:
            ai_response = await self._provider.generate_reply(ai_request)
            if not ai_response.content.strip():
                raise AIProviderError("The AI provider returned an empty response.")
        except AppError:
            await self._mark_user_message_failed(
                conversation_id=conversation.id,
                user_message_id=user_message.id,
            )
            raise
        except Exception as exc:
            logger.exception(
                "Unexpected AI provider failure",
                extra={"conversation_id": str(conversation.id)},
                exc_info=exc,
            )
            await self._mark_user_message_failed(
                conversation_id=conversation.id,
                user_message_id=user_message.id,
            )
            raise AIProviderError() from exc

        await self._messages.update_status(user_message, status=MessageStatus.COMPLETED)
        assistant_message = await self._messages.create(
            conversation_id=conversation.id,
            role=MessageRole.ASSISTANT,
            content=ai_response.content,
            status=MessageStatus.COMPLETED,
            provider=ai_response.provider,
            model=ai_response.model,
            token_usage=ai_response.token_usage,
        )
        await self._conversations.touch(conversation)
        await self._session.commit()
        return user_message, assistant_message

    async def prepare_stream(
        self,
        *,
        user_id: UUID,
        conversation_id: UUID,
        content: str,
    ) -> PreparedStream:
        """Validate ownership/config, persist pending user message, and build context."""
        self._validate_content_length(content)

        conversation = await self._conversations.get_by_id_for_user(
            conversation_id,
            user_id=user_id,
        )
        if conversation is None:
            raise NotFoundError("Conversation not found.")

        self._ensure_provider_configured()

        user_message = await self._messages.create(
            conversation_id=conversation.id,
            role=MessageRole.USER,
            content=content,
            status=MessageStatus.PENDING,
        )
        await self._conversations.touch(conversation)
        await self._session.commit()

        history = await self._messages.get_recent_context_messages(
            conversation_id=conversation.id,
            limit=self._settings.max_context_messages,
            include_message_id=user_message.id,
        )
        return PreparedStream(
            conversation_id=conversation.id,
            user_message_id=user_message.id,
            assistant_message_id=uuid.uuid4(),
            ai_request=self._build_ai_request(history),
        )

    async def stream_events(
        self,
        *,
        prepared: PreparedStream,
        session_factory: async_sessionmaker[AsyncSession],
        user_id: UUID,
    ) -> AsyncIterator[str]:
        """Yield valid SSE events and persist completion/failure safely."""
        accumulated_parts: list[str] = []
        final_model: str | None = prepared.ai_request.model
        final_usage: dict[str, Any] | None = None
        completed = False

        yield format_sse_event(
            "message_start",
            {
                "conversation_id": str(prepared.conversation_id),
                "message_id": str(prepared.assistant_message_id),
            },
        )

        try:
            async for chunk in self._provider.stream_reply(prepared.ai_request):
                if chunk.model:
                    final_model = chunk.model
                if chunk.token_usage is not None:
                    final_usage = chunk.token_usage
                if chunk.text:
                    accumulated_parts.append(chunk.text)
                    yield format_sse_event("token", {"text": chunk.text})

            full_content = "".join(accumulated_parts)
            if not full_content.strip():
                raise AIProviderError("The AI provider returned an empty response.")

            await self._persist_stream_completion(
                session_factory=session_factory,
                user_id=user_id,
                prepared=prepared,
                content=full_content,
                model=final_model,
                token_usage=final_usage,
            )
            completed = True

            yield format_sse_event(
                "message_complete",
                {
                    "message_id": str(prepared.assistant_message_id),
                    "content": full_content,
                },
            )
        except asyncio.CancelledError:
            if not completed:
                await asyncio.shield(
                    self._persist_stream_failure(
                        session_factory=session_factory,
                        user_id=user_id,
                        prepared=prepared,
                    )
                )
            raise
        except AppError as exc:
            await self._persist_stream_failure(
                session_factory=session_factory,
                user_id=user_id,
                prepared=prepared,
            )
            yield format_sse_event(
                "error",
                {"code": exc.code.value, "message": exc.message},
            )
        except Exception as exc:
            logger.exception(
                "Unexpected error during AI response streaming",
                extra={"conversation_id": str(prepared.conversation_id)},
                exc_info=exc,
            )
            await self._persist_stream_failure(
                session_factory=session_factory,
                user_id=user_id,
                prepared=prepared,
            )
            yield format_sse_event(
                "error",
                {
                    "code": ErrorCode.AI_PROVIDER_ERROR.value,
                    "message": "The AI provider could not complete the request.",
                },
            )

    async def _mark_user_message_failed(
        self,
        *,
        conversation_id: UUID,
        user_message_id: UUID,
    ) -> None:
        message = await self._messages.get_by_id(user_message_id)
        if message is not None:
            await self._messages.update_status(message, status=MessageStatus.FAILED)
        # Keep conversation timestamp updated to reflect the attempt.
        from sqlalchemy import select

        from app.db.models.conversation import Conversation

        result = await self._session.execute(
            select(Conversation).where(Conversation.id == conversation_id)
        )
        conversation = result.scalar_one_or_none()
        if conversation is not None:
            await self._conversations.touch(conversation)
        await self._session.commit()

    async def _persist_stream_completion(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        user_id: UUID,
        prepared: PreparedStream,
        content: str,
        model: str | None,
        token_usage: dict[str, Any] | None,
    ) -> None:
        async with session_factory() as db:
            conversations = ConversationRepository(db)
            messages = MessageRepository(db)

            user_message = await messages.get_by_id(prepared.user_message_id)
            if user_message is not None:
                await messages.update_status(user_message, status=MessageStatus.COMPLETED)

            await messages.create(
                conversation_id=prepared.conversation_id,
                role=MessageRole.ASSISTANT,
                content=content,
                status=MessageStatus.COMPLETED,
                provider=self._provider.provider_name,
                model=model,
                token_usage=token_usage,
                message_id=prepared.assistant_message_id,
            )
            conversation = await conversations.get_by_id_for_user(
                prepared.conversation_id,
                user_id=user_id,
            )
            if conversation is not None:
                await conversations.touch(conversation)
            await db.commit()

    async def _persist_stream_failure(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        user_id: UUID,
        prepared: PreparedStream,
    ) -> None:
        async with session_factory() as db:
            conversations = ConversationRepository(db)
            messages = MessageRepository(db)

            user_message = await messages.get_by_id(prepared.user_message_id)
            if user_message is not None and user_message.status != MessageStatus.COMPLETED.value:
                await messages.update_status(user_message, status=MessageStatus.FAILED)

            conversation = await conversations.get_by_id_for_user(
                prepared.conversation_id,
                user_id=user_id,
            )
            if conversation is not None:
                await conversations.touch(conversation)
            await db.commit()
