# Data Model

## Entity Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ CONVERSATIONS : owns
    CONVERSATIONS ||--o{ MESSAGES : contains

    USERS {
        uuid id PK
        string email UK
        string password_hash
        string display_name
        boolean is_active
        timestamp created_at
        timestamp updated_at
    }

    CONVERSATIONS {
        uuid id PK
        uuid user_id FK
        string title
        timestamp created_at
        timestamp updated_at
    }

    MESSAGES {
        uuid id PK
        uuid conversation_id FK
        string role
        text content
        string status
        string provider
        string model
        json token_usage
        timestamp created_at
    }
```

## Tables

### `users`

| Column | Type | Constraints / Notes |
|---|---|---|
| `id` | `UUID` | Primary key |
| `email` | `VARCHAR(320)` | Unique, indexed, normalized lowercase, not null |
| `password_hash` | `VARCHAR(255)` | Argon2id hash, not null |
| `display_name` | `VARCHAR(120)` | Nullable |
| `is_active` | `BOOLEAN` | Not null, default `true` |
| `created_at` | `TIMESTAMPTZ` | UTC, not null |
| `updated_at` | `TIMESTAMPTZ` | UTC, not null |

### `conversations`

| Column | Type | Constraints / Notes |
|---|---|---|
| `id` | `UUID` | Primary key |
| `user_id` | `UUID` | FK -> `users.id` (`ON DELETE CASCADE`), indexed, not null |
| `title` | `VARCHAR(200)` | Not null |
| `created_at` | `TIMESTAMPTZ` | UTC, not null |
| `updated_at` | `TIMESTAMPTZ` | UTC, not null |

Indexes:
- `ix_conversations_user_id` on `(user_id)`
- `ix_conversations_user_id_updated_at` on `(user_id, updated_at)` for fast user-scoped sorting by most recently updated.

### `messages`

| Column | Type | Constraints / Notes |
|---|---|---|
| `id` | `UUID` | Primary key |
| `conversation_id` | `UUID` | FK -> `conversations.id` (`ON DELETE CASCADE`), indexed, not null |
| `role` | `VARCHAR(20)` | Not null; `CHECK (role IN ('user', 'assistant'))` |
| `content` | `TEXT` | Not null; API enforces `MAX_MESSAGE_LENGTH` |
| `status` | `VARCHAR(20)` | Not null; default `'completed'`; `CHECK (status IN ('pending', 'completed', 'failed'))` |
| `provider` | `VARCHAR(64)` | Nullable non-secret provider ID (e.g. `openai_compatible`) |
| `model` | `VARCHAR(128)` | Nullable model ID returned or requested |
| `token_usage` | `JSON` | Nullable `{prompt_tokens, completion_tokens, total_tokens}` |
| `created_at` | `TIMESTAMPTZ` | UTC, not null |

Indexes:
- `ix_messages_conversation_id` on `(conversation_id)`
- `ix_messages_conversation_id_created_at` on `(conversation_id, created_at)` for chronological history and bounded context retrieval.

## Message Lifecycle States

- `pending`: User message persisted before invoking the AI provider.
- `completed`: User message whose generation succeeded, or completed assistant reply.
- `failed`: User message whose AI generation failed, timed out, or disconnected before completion. No assistant message is saved for failed attempts.

## Deletion Policy

- Deleting a `conversation` permanently deletes all child `messages` via `ON DELETE CASCADE` (enforced at both the database FK level and SQLAlchemy relationship configuration).
- Deleting a `user` cascades deletion to all owned `conversations` and their `messages`.
- For SQLite test databases, `PRAGMA foreign_keys=ON` is enabled on every connection so cascade behavior matches PostgreSQL.

## Privacy and Secrets

- Hidden system prompts, chain-of-thought reasoning, raw provider payloads, API keys, and plaintext passwords are **never** stored in the database.
