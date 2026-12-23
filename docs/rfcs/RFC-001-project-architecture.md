# RFC-001: Project Architecture and Persistence

- **Status**: Accepted
- **Date**: 2026-12-23

## Context and Problem

The backend must support authentication, conversation CRUD, non-streaming chat, and SSE streaming while remaining maintainable, testable, and cleanly separated from any single AI vendor or database session lifecycle detail.

## Decision

1. Adopt a **layered FastAPI architecture**:
   - `app/api/` for thin HTTP endpoints and dependency injection
   - `app/schemas/` for Pydantic v2 wire contracts
   - `app/services/` for business rules, ownership enforcement, and transaction boundaries
   - `app/repositories/` for SQLAlchemy 2.x async persistence queries
   - `app/db/` for declarative models, async engine, and session factories
   - `app/ai/` for replaceable AI provider adapters
2. Use **PostgreSQL** with **SQLAlchemy 2.x async (`asyncpg`)** and explicit **Alembic** async migrations. Do not call `create_all()` during application startup.
3. Keep database columns portable (`Uuid`, `JSON`, `UTCDateTime`) so automated tests can execute rapidly against isolated per-test SQLite databases (`aiosqlite`) while also supporting PostgreSQL via `TEST_DATABASE_URL`.
4. Do not introduce Redis or a vector database in v1.

## Alternatives Considered

- **Single-file / fat-route architecture**: Rejected because mixing persistence, provider calls, and HTTP validation in routes hinders testability and increases coupling.
- **Synchronous SQLAlchemy**: Rejected because SSE streaming and upstream HTTP calls benefit from consistent non-blocking async I/O.
- **Auto-creating tables on startup**: Rejected because implicit schema changes are unsafe for production deployments.

## Consequences and Trade-offs

- Slightly more files and boilerplate up front, compensated by clear separation of concerns and straightforward unit/integration testing.
- Using `TEST_DATABASE_URL` lets CI or developers verify PostgreSQL-specific behavior while keeping default local test runs zero-setup.

## Implementation References

- `app/main.py`
- `app/api/deps.py`
- `app/db/base.py`, `app/db/session.py`
- `alembic/env.py`, `alembic/versions/0001_initial_schema.py`
