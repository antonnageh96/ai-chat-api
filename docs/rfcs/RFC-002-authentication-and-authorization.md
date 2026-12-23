# RFC-002: Authentication and Authorization

- **Status**: Accepted
- **Date**: 2026-12-23

## Context and Problem

The API exposes private conversations and messages for multiple users. It must authenticate callers securely, store credentials safely, and guarantee strict tenant/user isolation without leaking resource existence.

## Decision

1. Hash passwords using **Argon2id** via `argon2-cffi` with automatic rehash detection on login.
2. Issue signed **JWT bearer access tokens** via `PyJWT` (`HS256` by default) containing `sub`, `type="access"`, `iat`, and `exp`. Require strong `SECRET_KEY` (>=32 chars) in `staging`/`production`.
3. Defer refresh tokens in v1 rather than shipping a partially secure rotation/revocation mechanism.
4. Return a single generic `401 UNAUTHORIZED` error message for unknown emails, wrong passwords, and inactive accounts, running a dummy Argon2 verification on unknown emails to reduce timing discrepancy.
5. Enforce ownership inside the repository/service layer on every conversation and message query (`WHERE id = :id AND user_id = :user_id`), returning **`404 NOT_FOUND`** for missing or non-owned resources so attackers cannot enumerate IDs.
6. Set `extra="forbid"` on profile update and auth schemas to reject unexpected or privileged fields.

## Alternatives Considered

- **Returning `403 FORBIDDEN` for non-owned conversations**: Rejected because it reveals that a conversation UUID exists to unauthorized callers.
- **`python-jose` for JWT**: Rejected in favor of actively maintained `PyJWT`.
- **Stateless refresh tokens without a database table**: Rejected because unrevocable long-lived refresh tokens weaken security.

## Consequences and Trade-offs

- Access tokens remain valid until expiry unless the signing key is rotated or the user is deactivated (`is_active=false`, checked on every request).
- Full logout/token revocation and refresh-token rotation remain future enhancements.

## Implementation References

- `app/core/security.py`
- `app/api/deps.py`
- `app/services/auth.py`
- `app/repositories/conversation.py`
