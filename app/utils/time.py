"""Timezone-aware UTC timestamp helpers."""

from __future__ import annotations

from datetime import UTC, datetime


def utc_now() -> datetime:
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(UTC)


def ensure_utc(value: datetime) -> datetime:
    """Attach UTC tzinfo if naive, otherwise convert to UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def format_utc_iso(value: datetime) -> str:
    """Format a datetime as an ISO-8601 UTC string ending with ``Z``."""
    return ensure_utc(value).isoformat().replace("+00:00", "Z")
