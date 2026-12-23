# Architecture Documentation

## Overview

`ai-chat-api` follows a layered FastAPI architecture designed for clarity, testability, strict user ownership isolation, and vendor-independent AI integration.

```mermaid
flowchart LR
    Client["HTTP / SSE Client"] --> MW["Middleware\n(Request ID, Body Limit, CORS)"]
    MW --> Router["API v1 Routers & Endpoints"]
    Router --> Services["Service Layer\n(Auth, User, Conversation, Chat, Health)"]
    Services --> Repos["Repository Layer"]
    Repos --> DB[("PostgreSQL / Async SQLAlchemy")]
    Services --> AI["AIProvider Interface"]
    AI --> OpenAI["OpenAICompatibleProvider"]
    AI --> Unconf["UnconfiguredAIProvider"]
    AI -. "tests" .-> Fake["FakeAIProvider"]
```

## Layer Responsibilities

| Layer | Location | Responsibility |
|---|---|---|
| Entrypoint & Middleware | `app/main.py` | App factory, lifespan engine/provider setup, CORS, `X-Request-ID`, body size limit, centralized exception handler registration |
| API / Endpoints | `app/api/v1/endpoints/` | Thin route handlers: parameter extraction, Pydantic validation, calling services, mapping outputs to response schemas |
| Dependencies | `app/api/deps.py` | FastAPI dependency injection for settings, DB session, session factory, `AIProvider`, and authenticated `CurrentUser` |
| Core | `app/core/` | Settings validation, Argon2 + JWT security, structured logging, canonical exceptions/error envelope, server-controlled system prompt |
| Schemas | `app/schemas/` | Pydantic v2 request/response contracts strictly separated from ORM models |
| Services | `app/services/` | Business rules, ownership checks, transaction boundaries, AI context construction, SSE orchestration |
| Repositories | `app/repositories/` | Encapsulated SQLAlchemy 2.x async queries (`select`, `flush`, `delete`) |
| Database / Models | `app/db/` | Declarative base, `UTCDateTime` custom type, async engine/session factory, `User`, `Conversation`, `Message` models |
| AI Providers | `app/ai/` | `AIProvider` ABC, vendor-neutral DTOs, factory, `OpenAICompatibleProvider`, `UnconfiguredAIProvider` |
| Utilities | `app/utils/` | UTC timestamp helpers and SSE event framing |

## Dependency Injection

FastAPI dependencies wire runtime collaborators through `app.state`:

- `get_app_settings()` returns the active `Settings` instance.
- `get_session_factory()` returns the `async_sessionmaker[AsyncSession]`.
- `get_db_session()` yields a per-request `AsyncSession`.
- `get_ai_provider()` returns the active `AIProvider` (`OpenAICompatibleProvider`, `UnconfiguredAIProvider`, or a test `FakeAIProvider`).
- `get_current_user()` validates the `Authorization: Bearer <token>` header, decodes the JWT, and fetches the active `User`.

For tests, `create_app(settings=..., ai_provider=...)` injects isolated settings and a deterministic `FakeAIProvider` without mutating global singletons or making network calls.

## Non-Streaming Chat Sequence

```mermaid
sequenceDiagram
    participant C as Client
    participant E as messages.py
    participant S as ChatService
    participant R as Repositories / DB
    participant P as AIProvider

    C->>E: POST /api/v1/conversations/{id}/messages
    E->>S: send_message(user_id, conv_id, content)
    S->>R: Fetch conversation owned by user_id
    alt Not found or not owned
        S-->>C: 404 NOT_FOUND
    end
    S->>P: Check is_configured
    alt Provider not configured
        S-->>C: 503 AI_PROVIDER_NOT_CONFIGURED
    end
    S->>R: Insert user message (status=pending) & commit
    S->>R: Load last MAX_CONTEXT_MESSAGES completed messages (+ current)
    S->>P: generate_reply(system prompt + context)
    alt Provider error / timeout
        S->>R: Mark user message status=failed & commit
        S-->>C: 502 AI_PROVIDER_ERROR / 504 AI_PROVIDER_TIMEOUT
    else Success
        S->>R: Mark user message completed, insert assistant message & commit
        S-->>C: 200 ChatReplyResponse
    end
```

## Streaming Chat Sequence (SSE)

```mermaid
sequenceDiagram
    participant C as Client
    participant E as messages.py
    participant S as ChatService
    participant DB as SessionFactory / DB
    participant P as AIProvider

    C->>E: POST /api/v1/conversations/{id}/messages/stream
    E->>S: prepare_stream(user_id, conv_id, content)
    S->>DB: Verify ownership, check config, save user message (pending)
    E-->>C: 200 text/event-stream
    S-->>C: event: message_start
    loop For each token chunk
        P-->>S: AIStreamEvent(text)
        S-->>C: event: token
    end
    alt Stream completes
        S->>DB: Fresh session: mark user completed, save assistant message
        S-->>C: event: message_complete
    else Provider error or disconnect
        S->>DB: Fresh session: mark user failed (no partial assistant message)
        S-->>C: event: error (if client still connected)
    end
```

Streaming uses a fresh `AsyncSession` from `session_factory` inside the async generator so persistence remains decoupled from the HTTP request dependency scope.

## Error Translation

All domain, validation, HTTP, and unexpected exceptions flow through centralized handlers in `app/core/errors.py`:

- `AppError` subclasses map directly to HTTP status codes and `ErrorCode` values.
- `RequestValidationError` produces `422 VALIDATION_ERROR` with sanitized field metadata (raw secret values are never echoed).
- `StarletteHTTPException` (such as unknown paths returning 404) is wrapped in the same `{"error": {...}}` envelope.
- Unexpected `Exception` instances are logged server-side with `request_id` and returned as a generic `500 INTERNAL_ERROR` with no stack trace.

## Key Trade-offs

- **No Redis in v1**: Avoided unnecessary operational complexity; rate limiting is documented as a gateway/future enhancement.
- **SQLite in default test suite**: Keeps automated tests fast and zero-setup locally while preserving strict PostgreSQL compatibility via SQLAlchemy portable types (`Uuid`, `JSON`, `UTCDateTime`) and `TEST_DATABASE_URL` support.
- **Fresh session on stream completion**: Adds one lightweight session checkout per stream but prevents closed-session errors during long-lived or cancelled SSE connections.
