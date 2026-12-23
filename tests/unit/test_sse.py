"""Unit tests for SSE event framing helpers."""

from __future__ import annotations

import json

from app.utils.sse import format_sse_event


def test_format_sse_event_produces_valid_frame() -> None:
    frame = format_sse_event("token", {"text": "Hello"})
    assert frame.startswith("event: token\ndata: ")
    assert frame.endswith("\n\n")
    data_line = frame.splitlines()[1]
    assert json.loads(data_line[6:]) == {"text": "Hello"}
