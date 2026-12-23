"""Message and chat request/response schemas."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.db.models.message import MessageRole, MessageStatus
from app.schemas.common import PaginationMeta, UTCDatetime


class MessageCreateRequest(BaseModel):
    """Public send-message request body.

    Clients may only supply user message content. Extra fields such as ``role``,
    system instructions, or provider parameters are strictly rejected.
    """

    model_config = ConfigDict(extra="forbid")

    content: str = Field(..., min_length=1)

    @field_validator("content")
    @classmethod
    def require_non_blank_content(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message content cannot be empty or whitespace only.")
        return value


class MessageResponse(BaseModel):
    """Public persisted message representation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID
    role: MessageRole
    content: str
    status: MessageStatus
    created_at: UTCDatetime


class ChatMessageSummary(BaseModel):
    """Message summary embedded inside the chat reply response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    role: MessageRole
    content: str
    status: MessageStatus
    created_at: UTCDatetime


class ChatReplyResponse(BaseModel):
    """Non-streaming chat completion response containing both saved messages."""

    conversation_id: UUID
    user_message: ChatMessageSummary
    assistant_message: ChatMessageSummary


class MessageListResponse(BaseModel):
    """Paginated chronological list of messages in a conversation."""

    items: list[MessageResponse]
    pagination: PaginationMeta
