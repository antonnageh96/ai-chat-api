# Security Notes

## Threat Model & Mitigations

| Threat | Mitigation |
|---|---|
| Credential stuffing / password database leak | Passwords hashed with **Argon2id** (`argon2-cffi`) with automatic rehash check on login |
| User enumeration on login | Identical `401 UNAUTHORIZED` message for unknown email, wrong password, and inactive accounts; dummy Argon2 verification balances timing for unknown emails |
| Broken object-level authorization (IDOR) | Every conversation/message query filters by authenticated `user_id` inside the repository/service layer; non-owned resources return `404 NOT_FOUND` |
| Weak production JWT secrets | `Settings` validator rejects placeholder/short (<32 chars) `SECRET_KEY`, `DEBUG=true`, and wildcard CORS in `production`/`staging` |
| Role / prompt injection via request body | `MessageCreateRequest` sets `extra="forbid"` so clients cannot send `role`, system prompts, or provider options; system prompt is server-controlled |
| Privilege escalation via profile update | `UserUpdateRequest` sets `extra="forbid"` and allows only `display_name` |
| Oversized payload / denial of service | Middleware enforces `MAX_REQUEST_BODY_BYTES`, schema/service enforces `MAX_MESSAGE_LENGTH`, and pagination caps `limit` at 100 |
| Secret leakage in errors or logs | Validation errors strip raw input values; provider adapter translates upstream errors without forwarding raw bodies/keys; logs never emit passwords, tokens, API keys, or message bodies |
| Cross-origin misuse | CORS is restricted to explicit `CORS_ORIGINS`; credentials are automatically disabled if `*` is present |
| SQL injection | All queries use SQLAlchemy parameterized statements |
| Container privilege escalation | Dockerfile runs Uvicorn as non-root `appuser` (UID 10001) |

## Authentication & Tokens

- Access tokens are signed JWTs containing `sub` (user UUID), `type="access"`, `iat`, and `exp`.
- Token verification requires `sub`, `iat`, and `exp`, validates the configured algorithm explicitly (`HS256` by default), and rejects tokens with any `type` other than `"access"`.
- Refresh tokens are intentionally not implemented in v1 to avoid partial or insecure rotation logic.

## Secrets Management

- Never commit `.env` files or real credentials. `.env.example` contains safe placeholders only.
- In production, inject `SECRET_KEY`, `DATABASE_URL`, and `AI_API_KEY` through a secret manager or orchestrator environment variables.
- Docker images do not include `.env` files (excluded via `.dockerignore`).

## Logging Hygiene

- Logs record `request_id`, HTTP method, path, status code, duration, and safe error classifications.
- Passwords, `Authorization` headers, API keys, and full message contents are not logged by default.
- Set `LOG_JSON=true` in production for structured log ingestion.

## Missing Protections / Production Hardening Checklist

The following items should be configured in production outside this repository (or added in a future release):

1. **Rate limiting**: In-app distributed rate limiting is not implemented in v1. Enforce per-IP and per-user limits on `/auth/*` and `/conversations/*/messages*` at your reverse proxy or API gateway (e.g., Nginx, Envoy, Cloudflare, Kong) to prevent brute-force login attempts and AI cost abuse.
2. **TLS termination**: Serve traffic exclusively over HTTPS terminated at a reverse proxy/load balancer.
3. **Database network isolation**: Do not expose PostgreSQL port `5432` to the public internet.
4. **Security headers**: Add HSTS, `X-Content-Type-Options: nosniff`, and strict framing headers at the edge proxy.
5. **Account lifecycle**: Email verification, password reset flows, and token revocation lists can be added as future enhancements.
