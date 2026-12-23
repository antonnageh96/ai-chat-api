"""Conversation CRUD endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, DBSession
from app.schemas.common import ErrorResponse, PaginationMeta
from app.schemas.conversation import (
    ConversationCreateRequest,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationResponse,
    ConversationUpdateRequest,
)
from app.schemas.message import MessageResponse
from app.services.conversation import ConversationService

router = APIRouter(prefix="/conversations", tags=["Conversations"])


@router.post(
    "",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse, "description": "Unauthorized."},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ErrorResponse,
            "description": "Validation error.",
        },
    },
    summary="Create a conversation",
    description="Creates a new conversation owned by the authenticated user.",
)
async def create_conversation(
    payload: ConversationCreateRequest,
    current_user: CurrentUser,
    session: DBSession,
) -> ConversationResponse:
    conversation = await ConversationService(session).create_conversation(
        user_id=current_user.id,
        payload=payload,
    )
    return ConversationResponse.model_validate(conversation)


@router.get(
    "",
    response_model=ConversationListResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse, "description": "Unauthorized."},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ErrorResponse,
            "description": "Invalid pagination parameters.",
        },
    },
    summary="List conversations",
    description="Lists the authenticated user's conversations sorted by most recently updated.",
)
async def list_conversations(
    current_user: CurrentUser,
    session: DBSession,
    limit: int = Query(default=20, ge=1, le=100, description="Maximum items to return (1-100)."),
    offset: int = Query(default=0, ge=0, description="Number of items to skip."),
) -> ConversationListResponse:
    items, total = await ConversationService(session).list_conversations(
        user_id=current_user.id,
        limit=limit,
        offset=offset,
    )
    return ConversationListResponse(
        items=[ConversationResponse.model_validate(item) for item in items],
        pagination=PaginationMeta(limit=limit, offset=offset, total=total),
    )


@router.get(
    "/{conversation_id}",
    response_model=ConversationDetailResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse, "description": "Unauthorized."},
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Conversation not found.",
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ErrorResponse,
            "description": "Invalid identifier or pagination parameters.",
        },
    },
    summary="Get a conversation and its messages",
    description="Returns metadata and a paginated chronological slice of messages.",
)
async def get_conversation(
    conversation_id: UUID,
    current_user: CurrentUser,
    session: DBSession,
    limit: int = Query(default=20, ge=1, le=100, description="Maximum messages to return (1-100)."),
    offset: int = Query(default=0, ge=0, description="Number of messages to skip."),
) -> ConversationDetailResponse:
    conversation, messages, total = await ConversationService(
        session
    ).get_conversation_with_messages(
        user_id=current_user.id,
        conversation_id=conversation_id,
        limit=limit,
        offset=offset,
    )
    return ConversationDetailResponse(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        messages=[MessageResponse.model_validate(msg) for msg in messages],
        messages_pagination=PaginationMeta(limit=limit, offset=offset, total=total),
    )


@router.patch(
    "/{conversation_id}",
    response_model=ConversationResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse, "description": "Unauthorized."},
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Conversation not found.",
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ErrorResponse,
            "description": "Validation error.",
        },
    },
    summary="Rename a conversation",
    description="Updates the title of a conversation owned by the authenticated user.",
)
async def rename_conversation(
    conversation_id: UUID,
    payload: ConversationUpdateRequest,
    current_user: CurrentUser,
    session: DBSession,
) -> ConversationResponse:
    updated = await ConversationService(session).rename_conversation(
        user_id=current_user.id,
        conversation_id=conversation_id,
        payload=payload,
    )
    return ConversationResponse.model_validate(updated)


@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse, "description": "Unauthorized."},
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Conversation not found.",
        },
    },
    summary="Delete a conversation",
    description="Permanently deletes the conversation and cascades deletion to all its messages.",
)
async def delete_conversation(
    conversation_id: UUID,
    current_user: CurrentUser,
    session: DBSession,
) -> Response:
    await ConversationService(session).delete_conversation(
        user_id=current_user.id,
        conversation_id=conversation_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
