"""Health and readiness response schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class LivenessResponse(BaseModel):
    """Process liveness response."""

    status: Literal["ok"] = "ok"


class ReadinessResponse(BaseModel):
    """Dependency readiness response."""

    status: Literal["ready", "not_ready"]
    database: Literal["ok", "unavailable"]
