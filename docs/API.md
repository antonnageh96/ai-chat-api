# API Reference

Base URL (local development): `http://localhost:8000/api/v1`

- All IDs are UUID strings.
- All timestamps are UTC ISO-8601 strings ending with `Z`.
- Protected endpoints require `Authorization: Bearer <access_token>`.
- All error responses use the standard envelope:

```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-readable safe description.",
    "details": [],
    "request_id": "optional-request-id"
  }
}
```

---

## Health

### `GET /health/live`

- **Auth**: None
- **Purpose**: Process liveness probe.
- **Response `200`**:

```json
{
  "status": "ok"
}
```

```bash
curl -s http://localhost:8000/api/v1/health/live
```

### `GET /health/ready`

- **Auth**: None
- **Purpose**: Database readiness probe (`SELECT 1`).
- **Response `200`**:

```json
{
  "status": "ready",
  "database": "ok"
}
```

- **Response `503`**:

```json
{
  "status": "not_ready",
  "database": "unavailable"
}
```

```bash
curl -i http://localhost:8000/api/v1/health/ready
```

---

## Authentication

### `POST /auth/register`

- **Auth**: None
- **Request Body** (`extra="forbid"`):
  - `email` (string, valid email, max 320, normalized to lowercase)
  - `password` (string, 8–128 chars)
  - `display_name` (string, optional, max 120)
- **Response `201`**:

```json
{
  "id": "uuid",
  "email": "user@example.com",
  "display_name": "Alex",
  "created_at": "2026-01-01T12:00:00Z"
}
```

- **Errors**: `409 CONFLICT`, `422 VALIDATION_ERROR`

```bash
curl -s -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"strong-password-123","display_name":"Alex"}'
```

### `POST /auth/login`

- **Auth**: None
- **Request Body**: `email`, `password`
- **Response `200`**:

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "expires_in": 3600
}
```

- **Errors**: `401 UNAUTHORIZED` (identical generic message for unknown email and wrong password), `422 VALIDATION_ERROR`

```bash
curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"strong-password-123"}'
```

### `GET /auth/me`

- **Auth**: Bearer token required
- **Response `200`**:

```json
{
  "id": "uuid",
  "email": "user@example.com",
  "display_name": "Alex",
  "is_active": true,
  "created_at": "2026-01-01T12:00:00Z",
  "updated_at": "2026-01-01T12:00:00Z"
}
```

- **Errors**: `401 UNAUTHORIZED`

```bash
curl -s http://localhost:8000/api/v1/auth/me \
  -H "Authorization: Bearer $TOKEN"
```

---

## Users

### `GET /users/me`

- **Auth**: Bearer token required
- **Response `200`**: Same shape as `GET /auth/me`.
- **Errors**: `401 UNAUTHORIZED`

```bash
curl -s http://localhost:8000/api/v1/users/me \
  -H "Authorization: Bearer $TOKEN"
```

### `PATCH /users/me`

- **Auth**: Bearer token required
- **Request Body** (`extra="forbid"`): `display_name` (string or `null`, max 120). Privileged fields such as `is_active` are rejected.
- **Response `200`**: Updated `UserResponse`.
- **Errors**: `401 UNAUTHORIZED`, `422 VALIDATION_ERROR`

```bash
curl -s -X PATCH http://localhost:8000/api/v1/users/me \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"display_name":"Alex Updated"}'
```

---

## Conversations

### `POST /conversations`

- **Auth**: Bearer token required
- **Request Body** (`extra="forbid"`): `title` (optional string, max 200; defaults to `"New conversation"`).
- **Response `201`**:

```json
{
  "id": "uuid",
  "title": "My first conversation",
  "created_at": "2026-01-01T12:00:00Z",
  "updated_at": "2026-01-01T12:00:00Z"
}
```

- **Errors**: `401 UNAUTHORIZED`, `422 VALIDATION_ERROR`

```bash
curl -s -X POST http://localhost:8000/api/v1/conversations \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"title":"My first conversation"}'
```

### `GET /conversations`

- **Auth**: Bearer token required
- **Query Params**: `limit` (1–100, default `20`), `offset` (>= 0, default `0`)
- **Sorting**: Most recently updated first (`updated_at DESC, id DESC`).
- **Response `200`**:

```json
{
  "items": [
    {
      "id": "uuid",
      "title": "My first conversation",
      "created_at": "2026-01-01T12:00:00Z",
      "updated_at": "2026-01-01T12:05:00Z"
    }
  ],
  "pagination": {
    "limit": 20,
    "offset": 0,
    "total": 1
  }
}
```

- **Errors**: `401 UNAUTHORIZED`, `422 VALIDATION_ERROR`

```bash
curl -s "http://localhost:8000/api/v1/conversations?limit=20&offset=0" \
  -H "Authorization: Bearer $TOKEN"
```

### `GET /conversations/{conversation_id}`

- **Auth**: Bearer token required
- **Path Params**: `conversation_id` (UUID)
- **Query Params**: `limit` (1–100, default `20`), `offset` (>= 0, default `0`) for messages
- **Response `200`**: Conversation metadata plus `messages` and `messages_pagination`.
- **Errors**: `401 UNAUTHORIZED`, `404 NOT_FOUND`, `422 VALIDATION_ERROR`

```bash
curl -s "http://localhost:8000/api/v1/conversations/$CONV_ID?limit=20&offset=0" \
  -H "Authorization: Bearer $TOKEN"
```

### `PATCH /conversations/{conversation_id}`

- **Auth**: Bearer token required
- **Request Body** (`extra="forbid"`): `title` (non-blank string, 1–200 chars)
- **Response `200`**: Updated `ConversationResponse`.
- **Errors**: `401 UNAUTHORIZED`, `404 NOT_FOUND`, `422 VALIDATION_ERROR`

```bash
curl -s -X PATCH "http://localhost:8000/api/v1/conversations/$CONV_ID" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"title":"Updated title"}'
```

### `DELETE /conversations/{conversation_id}`

- **Auth**: Bearer token required
- **Response `204`**: Empty body. Deletes conversation and cascades all messages.
- **Errors**: `401 UNAUTHORIZED`, `404 NOT_FOUND`

```bash
curl -i -X DELETE "http://localhost:8000/api/v1/conversations/$CONV_ID" \
  -H "Authorization: Bearer $TOKEN"
```

---

## Messages & Chat

### `POST /conversations/{conversation_id}/messages`

- **Auth**: Bearer token required
- **Request Body** (`extra="forbid"`): `content` (non-blank string, length <= `MAX_MESSAGE_LENGTH`). Client-supplied `role`, system instructions, or provider parameters are rejected with `422`.
- **Response `200`**:

```json
{
  "conversation_id": "uuid",
  "user_message": {
    "id": "uuid",
    "role": "user",
    "content": "Explain what FastAPI is.",
    "status": "completed",
    "created_at": "2026-01-01T12:00:00Z"
  },
  "assistant_message": {
    "id": "uuid",
    "role": "assistant",
    "content": "FastAPI is a modern Python web framework.",
    "status": "completed",
    "created_at": "2026-01-01T12:00:02Z"
  }
}
```

- **Errors**: `401 UNAUTHORIZED`, `404 NOT_FOUND`, `422 VALIDATION_ERROR`, `502 AI_PROVIDER_ERROR`, `503 AI_PROVIDER_NOT_CONFIGURED`, `504 AI_PROVIDER_TIMEOUT`

```bash
curl -s -X POST "http://localhost:8000/api/v1/conversations/$CONV_ID/messages" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"content":"Explain what FastAPI is."}'
```

### `GET /conversations/{conversation_id}/messages`

- **Auth**: Bearer token required
- **Query Params**: `limit` (1–100, default `20`), `offset` (>= 0, default `0`)
- **Ordering**: Chronological (`created_at ASC, id ASC`).
- **Response `200`**:

```json
{
  "items": [
    {
      "id": "uuid",
      "conversation_id": "uuid",
      "role": "user",
      "content": "Explain what FastAPI is.",
      "status": "completed",
      "created_at": "2026-01-01T12:00:00Z"
    }
  ],
  "pagination": {
    "limit": 20,
    "offset": 0,
    "total": 1
  }
}
```

- **Errors**: `401 UNAUTHORIZED`, `404 NOT_FOUND`, `422 VALIDATION_ERROR`

```bash
curl -s "http://localhost:8000/api/v1/conversations/$CONV_ID/messages?limit=20&offset=0" \
  -H "Authorization: Bearer $TOKEN"
```

### `POST /conversations/{conversation_id}/messages/stream`

- **Auth**: Bearer token required
- **Request Body**: Identical to `POST /conversations/{conversation_id}/messages`.
- **Pre-stream errors (JSON)**: `401 UNAUTHORIZED`, `404 NOT_FOUND`, `422 VALIDATION_ERROR`, `503 AI_PROVIDER_NOT_CONFIGURED`.
- **Streaming Response `200`**: `Content-Type: text/event-stream`.
- **Events**:
  - `message_start`: `{"conversation_id":"uuid","message_id":"uuid"}`
  - `token`: `{"text":"chunk"}`
  - `message_complete`: `{"message_id":"uuid","content":"full text"}`
  - `error`: `{"code":"AI_PROVIDER_ERROR","message":"The AI provider could not complete the request."}`

```bash
curl -N -X POST "http://localhost:8000/api/v1/conversations/$CONV_ID/messages/stream" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"content":"Explain what FastAPI is."}'
```

For browser clients, use `fetch()` with `response.body.getReader()` (see [README.md](../README.md#4-streaming-chat-sse)), because native `EventSource` does not support `POST` bodies or `Authorization` headers.
