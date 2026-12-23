# AI Chat API

A production-ready REST and Server-Sent Events (SSE) backend for an AI chatbot built with **FastAPI**, **SQLAlchemy 2.x async**, **PostgreSQL**, and a replaceable **AI provider abstraction**.

## Features

- **Authentication & Users**: Email/password registration and login with **Argon2** password hashing and signed **JWT** bearer access tokens.
- **Strict Ownership Isolation**: Every conversation and message is scoped to the authenticated user; inaccessible resources consistently return `404 NOT_FOUND`.
- **Conversation Management**: Create, list (paginated, sorted by most recently updated), retrieve with paginated messages, rename, and delete (with cascade deletion of messages).
- **Normal & Streaming Chat**: Send messages with bounded conversation context, server-controlled system prompts, and real-time **SSE streaming** (`message_start`, `token`, `message_complete`, `error`).
- **Replaceable AI Provider Interface**: Vendor-neutral `AIProvider` interface with an OpenAI-compatible HTTP adapter (`OpenAICompatibleProvider`) and a safe `UnconfiguredAIProvider` fallback that allows startup without credentials while returning `503 AI_PROVIDER_NOT_CONFIGURED` on chat calls.
- **Safe Failure Semantics**: Provider errors and timeouts never create fabricated assistant messages; user messages are retained with `status="failed"`.
- **Operational Readiness**: Liveness and database readiness endpoints, structured logs (plain or JSON) with `X-Request-ID` propagation, request body size limits, and standardized JSON error responses.
- **Database Migrations**: Explicit **Alembic** async migrations (no implicit table creation at startup).
- **Developer Tooling**: Docker Compose stack, non-root slim Dockerfile, Ruff linting/formatting, and deterministic automated tests using a fake AI provider.

## Architecture Overview

The application uses a layered architecture where HTTP routes stay thin and business logic lives in services:

```text
HTTP Request
  -> Middleware (Request ID, body size limit, CORS)
  -> FastAPI Router / Endpoint (validation & DI)
  -> Service Layer (business rules, ownership checks, orchestration)
  -> Repository Layer (SQLAlchemy 2.x async queries)  |  AI Provider Interface
  -> PostgreSQL                                       |  OpenAI-Compatible API
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for detailed lifecycle diagrams and [docs/rfcs/](docs/rfcs/) for architectural decision records.

## Technology Stack

| Layer | Technology |
|---|---|
| Runtime | Python 3.11+ |
| Web framework | FastAPI |
| ASGI server | Uvicorn |
| Validation & settings | Pydantic v2, `pydantic-settings`, `email-validator` |
| Database | PostgreSQL 16 |
| ORM & driver | SQLAlchemy 2.x async, `asyncpg` |
| Migrations | Alembic |
| Auth & hashing | `PyJWT` (JWT bearer), `argon2-cffi` (Argon2) |
| HTTP client | `httpx` |
| Testing | `pytest`, `pytest-asyncio`, `aiosqlite`, `httpx` |
| Lint & format | Ruff |
| Containers | Docker, Docker Compose |

## Repository Structure

```text
ai-chat-api/
├── app/
│   ├── main.py                  # FastAPI app factory, lifespan, middleware
│   ├── api/
│   │   ├── deps.py              # Dependency injection providers
│   │   └── v1/
│   │       ├── router.py        # Aggregate v1 router
│   │       └── endpoints/       # auth, users, conversations, messages, health
│   ├── core/                    # config, security, logging, errors, prompts
│   ├── db/                      # declarative base, async session, ORM models
│   ├── schemas/                 # Pydantic v2 request/response schemas
│   ├── repositories/            # SQLAlchemy data-access layer
│   ├── services/                # Business logic & chat/streaming orchestration
│   ├── ai/                      # AIProvider ABC, factory, concrete adapters
│   └── utils/                   # UTC datetime and SSE formatting helpers
├── alembic/
│   ├── env.py                   # Async Alembic environment
│   └── versions/                # Database migrations
├── tests/
│   ├── conftest.py              # Isolated test DB & HTTP client fixtures
│   ├── fakes.py                 # Deterministic FakeAIProvider
│   ├── unit/                    # Config, security, AI adapter, SSE tests
│   └── integration/             # Health, auth, users, conversations, chat, stream
├── docs/
│   ├── ARCHITECTURE.md
│   ├── API.md
│   ├── DATA_MODEL.md
│   ├── SECURITY.md
│   ├── DEVELOPMENT.md
│   └── rfcs/
│       ├── RFC-001-project-architecture.md
│       ├── RFC-002-authentication-and-authorization.md
│       ├── RFC-003-chat-and-streaming.md
│       └── RFC-004-ai-provider-abstraction.md
├── scripts/
│   ├── start.sh
│   └── check.sh
├── .env.example
├── .gitignore
├── Dockerfile
├── docker-compose.yml
├── alembic.ini
├── pyproject.toml
├── README.md
└── LICENSE
```

## Prerequisites

- Python 3.11 or newer
- Docker and Docker Compose (for PostgreSQL and containerized runs)
- An OpenAI-compatible API key (optional; required only for live AI responses)

## Installation and Local Setup

1. Create and activate a virtual environment:

```bash
python -m venv .venv
# Linux / macOS
source .venv/bin/activate
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
```

2. Install the package and development dependencies:

```bash
pip install -e ".[dev]"
```

3. Copy the environment template:

```bash
# Linux / macOS
cp .env.example .env
# Windows (PowerShell)
Copy-Item .env.example .env
```

4. Start PostgreSQL with Docker Compose:

```bash
docker compose up -d db
```

5. Run database migrations:

```bash
alembic upgrade head
```

6. Start the API server with Uvicorn:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

7. Open the interactive API documentation (enabled outside `APP_ENV=production`):

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- OpenAPI JSON: `http://localhost:8000/openapi.json`

## Environment Variables

| Variable | Default | Required | Description |
|---|---|---|---|
| `APP_NAME` | `AI Chat API` | No | Service name shown in OpenAPI docs |
| `APP_ENV` | `development` | No | `development`, `staging`, `production`, or `test` |
| `DEBUG` | `true` | No | Must be `false` in `staging`/`production` |
| `API_V1_PREFIX` | `/api/v1` | No | Base prefix for all API routes |
| `SECRET_KEY` | dev placeholder | **Yes (prod)** | JWT signing secret (>=32 random chars in prod/staging) |
| `JWT_ALGORITHM` | `HS256` | No | JWT signing algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | No | Access token lifetime in minutes |
| `DATABASE_URL` | `postgresql+asyncpg://...` | Yes | Async SQLAlchemy database URL |
| `DB_ECHO` | `false` | No | Enable SQL query logging |
| `AI_PROVIDER` | `openai_compatible` | No | Active AI adapter (`openai_compatible` or `none`) |
| `AI_API_KEY` | *(empty)* | For chat | Provider API key; if empty, chat returns `503` |
| `AI_BASE_URL` | `https://api.openai.com/v1` | No | OpenAI-compatible base URL |
| `DEFAULT_AI_MODEL` | `gpt-4o-mini` | For chat | Default model identifier |
| `AI_REQUEST_TIMEOUT_SECONDS` | `60` | No | Timeout for upstream AI requests |
| `AI_TEMPERATURE` | `0.7` | No | Sampling temperature sent to the provider |
| `AI_SYSTEM_PROMPT` | default prompt | No | Server-controlled system instruction |
| `MAX_MESSAGE_LENGTH` | `10000` | No | Max characters allowed in a user message |
| `MAX_CONTEXT_MESSAGES` | `20` | No | Max recent history messages sent to provider |
| `MAX_REQUEST_BODY_BYTES` | `1048576` | No | Max HTTP `Content-Length` accepted |
| `CORS_ORIGINS` | `http://localhost:3000,http://localhost:5173` | No | Comma-separated allowed origins |
| `LOG_LEVEL` | `INFO` | No | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `LOG_JSON` | `false` | No | Emit structured JSON logs when `true` |

## Database Setup and Migrations

Tables are **never** created implicitly on application startup. Apply migrations explicitly:

```bash
# Apply all migrations
alembic upgrade head

# Create a new migration after changing ORM models
alembic revision --autogenerate -m "describe change"

# Roll back one revision
alembic downgrade -1
```

## API Endpoints

All endpoints are prefixed with `/api/v1`.

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `GET` | `/health/live` | No | Process liveness check |
| `GET` | `/health/ready` | No | Database readiness check |
| `POST` | `/auth/register` | No | Register a new user account |
| `POST` | `/auth/login` | No | Authenticate and receive a JWT access token |
| `GET` | `/auth/me` | Yes | Get current authenticated user profile |
| `GET` | `/users/me` | Yes | Get current user profile |
| `PATCH` | `/users/me` | Yes | Update allowed profile fields (`display_name`) |
| `POST` | `/conversations` | Yes | Create a conversation |
| `GET` | `/conversations` | Yes | List current user's conversations (paginated) |
| `GET` | `/conversations/{conversation_id}` | Yes | Get conversation and paginated messages |
| `PATCH` | `/conversations/{conversation_id}` | Yes | Rename a conversation |
| `DELETE` | `/conversations/{conversation_id}` | Yes | Delete a conversation and cascade messages |
| `POST` | `/conversations/{conversation_id}/messages` | Yes | Send message and receive complete AI reply |
| `GET` | `/conversations/{conversation_id}/messages` | Yes | List conversation messages chronologically |
| `POST` | `/conversations/{conversation_id}/messages/stream` | Yes | Send message and stream AI reply via SSE |

Full schemas and examples are in [docs/API.md](docs/API.md).

## Usage Examples

### 1. Register and Login

```bash
# Register
curl -s -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"strong-password-123","display_name":"Alex"}'

# Login and capture the token
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"strong-password-123"}' | python -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# Verify current user
curl -s http://localhost:8000/api/v1/auth/me \
  -H "Authorization: Bearer $TOKEN"
```

### 2. Conversation CRUD

```bash
# Create
CONV_ID=$(curl -s -X POST http://localhost:8000/api/v1/conversations \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"title":"FastAPI discussion"}' | python -c "import sys,json; print(json.load(sys.stdin)['id'])")

# List
curl -s "http://localhost:8000/api/v1/conversations?limit=20&offset=0" \
  -H "Authorization: Bearer $TOKEN"

# Retrieve with paginated messages
curl -s "http://localhost:8000/api/v1/conversations/$CONV_ID?limit=20&offset=0" \
  -H "Authorization: Bearer $TOKEN"

# Rename
curl -s -X PATCH "http://localhost:8000/api/v1/conversations/$CONV_ID" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"title":"FastAPI architecture"}'

# Delete
curl -i -X DELETE "http://localhost:8000/api/v1/conversations/$CONV_ID" \
  -H "Authorization: Bearer $TOKEN"
```

### 3. Normal Chat Message

```bash
curl -s -X POST "http://localhost:8000/api/v1/conversations/$CONV_ID/messages" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"content":"Explain what FastAPI is in two sentences."}'
```

### 4. Streaming Chat (SSE)

**With `curl`:**

```bash
curl -N -X POST "http://localhost:8000/api/v1/conversations/$CONV_ID/messages/stream" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"content":"Stream a short explanation of SSE."}'
```

**With JavaScript `fetch()`:**

> Note: Native browser `EventSource` only supports `GET` requests and cannot send custom headers (`Authorization`) or a JSON `POST` body. Use `fetch()` with a `ReadableStream` reader instead.

```javascript
async function streamChat(conversationId, token, content) {
  const response = await fetch(
    `http://localhost:8000/api/v1/conversations/${conversationId}/messages/stream`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body: JSON.stringify({ content }),
    }
  );

  if (!response.ok) {
    const errorBody = await response.json();
    throw new Error(errorBody.error?.message || `HTTP ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() || "";

    for (const block of blocks) {
      const eventLine = block.split("\n").find((line) => line.startsWith("event:"));
      const dataLine = block.split("\n").find((line) => line.startsWith("data:"));
      if (!eventLine || !dataLine) continue;

      const event = eventLine.slice(6).trim();
      const data = JSON.parse(dataLine.slice(5).trim());

      if (event === "message_start") {
        console.log("Started message:", data.message_id);
      } else if (event === "token") {
        process.stdout?.write ? process.stdout.write(data.text) : console.log(data.text);
      } else if (event === "message_complete") {
        console.log("\nCompleted:", data.message_id);
      } else if (event === "error") {
        console.error("Stream error:", data.code, data.message);
      }
    }
  }
}
```

## Error Response Format

All error responses share a consistent JSON envelope:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "The request is invalid.",
    "details": [],
    "request_id": "8e4f9a7f-4a4c-4d5e-b53e-1f6d9e7c2b10"
  }
}
```

| HTTP | Code | Meaning |
|---:|---|---|
| 400 | `BAD_REQUEST` | Invalid operation or header |
| 401 | `UNAUTHORIZED` | Missing, invalid, or expired token / credentials |
| 403 | `FORBIDDEN` | Authenticated user lacks permission |
| 404 | `NOT_FOUND` | Resource does not exist or belongs to another user |
| 409 | `CONFLICT` | Duplicate email or conflicting resource |
| 422 | `VALIDATION_ERROR` | Request body or query parameter validation failed |
| 429 | `RATE_LIMITED` | Rate limit exceeded (reserved for rate-limiting layer) |
| 500 | `INTERNAL_ERROR` | Unexpected server error |
| 502 | `AI_PROVIDER_ERROR` | Upstream AI provider failed or returned invalid data |
| 503 | `AI_PROVIDER_NOT_CONFIGURED` | Missing AI provider configuration or API key |
| 504 | `AI_PROVIDER_TIMEOUT` | Upstream AI provider timed out |

## Testing and Linting

Automated tests use an isolated async SQLite database by default and a deterministic `FakeAIProvider`, so no real AI API keys or charges are required. You can point tests at PostgreSQL by setting `TEST_DATABASE_URL`.

```bash
# Run tests
pytest

# Lint and format checks
ruff check app tests alembic
ruff format --check app tests alembic
```

## Docker Usage

Build and start the API and PostgreSQL locally:

```bash
docker compose up --build -d
docker compose exec api alembic upgrade head
```

Check health:

```bash
curl http://localhost:8000/api/v1/health/live
curl http://localhost:8000/api/v1/health/ready
```

Stop services:

```bash
docker compose down
```

## Production Deployment Notes

- Set `APP_ENV=production`, `DEBUG=false`, `LOG_JSON=true`, and a cryptographically random `SECRET_KEY` of at least 32 characters (startup validation rejects weak values).
- Do not publish PostgreSQL ports publicly in production; keep the database on a private network.
- Terminate TLS at a reverse proxy or load balancer (Nginx, Caddy, Envoy, cloud ALB).
- Run `alembic upgrade head` as a controlled deployment step before rolling out new application replicas.
- Restrict `CORS_ORIGINS` to explicit trusted origins.
- Interactive OpenAPI docs (`/docs`, `/redoc`, `/openapi.json`) are automatically disabled when `APP_ENV=production`.
- Add rate limiting at the API gateway / reverse proxy (or via a distributed Redis-backed limiter) to protect authentication and AI endpoints.

## Security Notes

See [docs/SECURITY.md](docs/SECURITY.md) for threat analysis, Argon2 hashing, JWT validation, ownership isolation, CORS policy, input validation, and logging hygiene.

## Known Limitations and Roadmap

- **Rate limiting**: `429 RATE_LIMITED` is part of the error contract, but in-app distributed rate limiting is not included in v1 (enforce at the reverse proxy/gateway).
- **Refresh tokens**: v1 issues short-lived JWT access tokens only. Refresh tokens with server-side rotation and revocation can be added later.
- **Idempotency keys**: Request idempotency keys for retrying message sends are not implemented in v1.
- **Out of scope for v1**: Frontend UI, file uploads/RAG, voice, image generation, billing, teams, and tool/agent execution.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE).
