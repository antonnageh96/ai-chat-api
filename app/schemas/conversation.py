"""Conversation request and response schemas."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import PaginationMeta, UTCDatetime
from app.schemas.message import MessageResponse

DEFAULT_CONVERSATION_TITLE = "New conversation"


class ConversationCreateRequest(BaseModel):
    """Request body for creating a conversation."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=200)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ConversationUpdateRequest(BaseModel):
    """Request body for renaming an existing conversation."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1, max_length=200)

    @field_validator("title")
    @classmethod
    def require_non_blank_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Title cannot be empty or whitespace only.")
        return cleaned


class ConversationResponse(BaseModel):
    """Public metadata for a single conversation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    created_at: UTCDatetime
    updated_at: UTCDatetime


class ConversationListResponse(BaseModel):
    """Paginated list of user conversations."""

    items: list[ConversationResponse]
    pagination: PaginationMeta


class ConversationDetailResponse(ConversationResponse):
    """Conversation metadata accompanied by a paginated list of its messages."""

    messages: list[MessageResponse]
    messages_pagination: PaginationMeta
