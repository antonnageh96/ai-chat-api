"""Chat message and SSE streaming endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Query, status
from fastapi.responses import StreamingResponse

from app.api.deps import (
    AppSettings,
    CurrentAIProvider,
    CurrentUser,
    DBSession,
    SessionFactory,
)
from app.schemas.common import ErrorResponse, PaginationMeta
from app.schemas.message import (
    ChatMessageSummary,
    ChatReplyResponse,
    MessageCreateRequest,
    MessageListResponse,
    MessageResponse,
)
from app.services.chat import ChatService

router = APIRouter(prefix="/conversations/{conversation_id}/messages", tags=["Messages"])


@router.post(
    "",
    response_model=ChatReplyResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse, "description": "Unauthorized."},
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Conversation not found.",
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ErrorResponse,
            "description": "Validation error or message too long.",
        },
        status.HTTP_502_BAD_GATEWAY: {
            "model": ErrorResponse,
            "description": "AI provider failed.",
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ErrorResponse,
            "description": "AI provider not configured.",
        },
        status.HTTP_504_GATEWAY_TIMEOUT: {
            "model": ErrorResponse,
            "description": "AI provider timed out.",
        },
    },
    summary="Send a message and receive a reply",
    description=(
        "Persists the user message, loads bounded conversation context, invokes the configured "
        "AI provider, and persists and returns both messages."
    ),
)
async def send_message(
    conversation_id: UUID,
    payload: MessageCreateRequest,
    current_user: CurrentUser,
    session: DBSession,
    settings: AppSettings,
    ai_provider: CurrentAIProvider,
) -> ChatReplyResponse:
    service = ChatService(session, settings, ai_provider)
    user_message, assistant_message = await service.send_message(
        user_id=current_user.id,
        conversation_id=conversation_id,
        content=payload.content,
    )
    return ChatReplyResponse(
        conversation_id=conversation_id,
        user_message=ChatMessageSummary.model_validate(user_message),
        assistant_message=ChatMessageSummary.model_validate(assistant_message),
    )


@router.get(
    "",
    response_model=MessageListResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse, "description": "Unauthorized."},
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Conversation not found.",
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ErrorResponse,
            "description": "Invalid pagination parameters.",
        },
    },
    summary="List conversation messages",
    description="Returns paginated messages in chronological order.",
)
async def list_messages(
    conversation_id: UUID,
    current_user: CurrentUser,
    session: DBSession,
    settings: AppSettings,
    ai_provider: CurrentAIProvider,
    limit: int = Query(default=20, ge=1, le=100, description="Maximum messages to return (1-100)."),
    offset: int = Query(default=0, ge=0, description="Number of messages to skip."),
) -> MessageListResponse:
    service = ChatService(session, settings, ai_provider)
    items, total = await service.list_messages(
        user_id=current_user.id,
        conversation_id=conversation_id,
        limit=limit,
        offset=offset,
    )
    return MessageListResponse(
        items=[MessageResponse.model_validate(item) for item in items],
        pagination=PaginationMeta(limit=limit, offset=offset, total=total),
    )


@router.post(
    "/stream",
    responses={
        status.HTTP_200_OK: {
            "content": {"text/event-stream": {}},
            "description": (
                "Server-Sent Events stream emitting `message_start`, `token`, "
                "`message_complete`, or `error` events."
            ),
        },
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse, "description": "Unauthorized."},
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Conversation not found.",
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ErrorResponse,
            "description": "Validation error or message too long.",
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ErrorResponse,
            "description": "AI provider not configured.",
        },
    },
    summary="Send a message and stream the reply (SSE)",
    description=(
        "Accepts a JSON body identical to POST /messages and responds with `text/event-stream`. "
        "Note: native browser EventSource does not support POST bodies; use `fetch()` streaming."
    ),
)
async def stream_message(
    conversation_id: UUID,
    payload: MessageCreateRequest,
    current_user: CurrentUser,
    session: DBSession,
    session_factory: SessionFactory,
    settings: AppSettings,
    ai_provider: CurrentAIProvider,
) -> StreamingResponse:
    service = ChatService(session, settings, ai_provider)
    prepared = await service.prepare_stream(
        user_id=current_user.id,
        conversation_id=conversation_id,
        content=payload.content,
    )
    return StreamingResponse(
        service.stream_events(
            prepared=prepared,
            session_factory=session_factory,
            user_id=current_user.id,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
