# RFC-003: Chat Lifecycle and SSE Streaming

- **Status**: Accepted
- **Date**: 2026-12-23

## Context and Problem

Chat generation is a multi-step operation involving user input persistence, bounded context loading, upstream AI latency, streaming token delivery, and partial/network failures. The API must never fabricate assistant answers or leave corrupted database state when generation fails or a client disconnects.

## Decision

1. **Input restrictions**: `MessageCreateRequest` accepts only `content` with `extra="forbid"`, preventing clients from injecting `role="system"`, system prompts, or provider parameters. Content length is bounded by `MAX_MESSAGE_LENGTH`.
2. **Configuration check first**: Check `ai_provider.is_configured` after verifying ownership and before inserting messages, returning `503 AI_PROVIDER_NOT_CONFIGURED` cleanly without polluting history.
3. **Explicit message lifecycle (`pending` -> `completed` | `failed`)**:
   - Persist user message as `pending` and commit before calling the provider.
   - Load the most recent `MAX_CONTEXT_MESSAGES` completed messages plus the active user message in chronological order, prepending the server-controlled system prompt from `app/core/prompts.py`.
   - On success, mark the user message `completed`, save the assistant message as `completed`, and update `conversation.updated_at`.
   - On provider error, timeout, empty response, or client disconnect, mark the user message `failed` and save **no** assistant message.
4. **SSE Contract**:
   - `POST /api/v1/conversations/{conversation_id}/messages/stream` accepts the same JSON body as the non-streaming endpoint and returns `text/event-stream`.
   - Emit framed events: `message_start`, `token`, `message_complete`, and `error`.
   - Execute final DB updates using a fresh session from `session_factory` inside the streaming generator (shielded on `asyncio.CancelledError`) so session lifetime never breaks on disconnects.
   - Document JavaScript `fetch()` streaming instead of `EventSource`, since `EventSource` cannot send `POST` bodies or `Authorization` headers.

## Alternatives Considered

- **Deleting the user message on provider failure**: Rejected because retaining it with `status="failed"` preserves an accurate audit trail and makes retry UX explicit.
- **Saving partial assistant replies on disconnect/error**: Rejected to avoid corrupting future conversation context with truncated output.
- **GET streaming URL with query params**: Rejected because putting user prompts or bearer tokens in URLs exposes sensitive data in proxy/access logs.

## Consequences and Trade-offs

- Two DB commits occur per successful turn (one before provider call, one after), trading minimal write overhead for durability and clear failure tracking.
- Streaming endpoints emit HTTP `200` once headers are flushed; errors during generation are delivered via the SSE `error` event rather than changing the HTTP status code.

## Implementation References

- `app/services/chat.py`
- `app/api/v1/endpoints/messages.py`
- `app/utils/sse.py`
- `app/repositories/message.py`
