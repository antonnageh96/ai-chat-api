"""Server-Sent Events (SSE) formatting helpers."""

from __future__ import annotations

import json
from typing import Any


def format_sse_event(event: str, data: dict[str, Any]) -> str:
    """Format a named SSE event with a single-line JSON data payload.

    Each emitted block complies with the EventSource framing specification:
    ``event: <name>\\ndata: <json>\\n\\n``.
    """
    serialized = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\ndata: {serialized}\n\n"
