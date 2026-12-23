"""Shared API response schemas (pagination and error envelopes)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, PlainSerializer

from app.utils.time import format_utc_iso

UTCDatetime = Annotated[datetime, PlainSerializer(format_utc_iso, return_type=str)]


class PaginationMeta(BaseModel):
    """Pagination metadata returned with list responses."""

    limit: int
    offset: int
    total: int


class ErrorDetail(BaseModel):
    """Individual validation or field-level error detail."""

    field: str | None = None
    type: str
    message: str


class ErrorBody(BaseModel):
    """Structured error payload inside the standard envelope."""

    code: str
    message: str
    details: list[dict[str, Any]] = []
    request_id: str | None = None


class ErrorResponse(BaseModel):
    """Top-level error response shape returned by all endpoints."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "The request is invalid.",
                    "details": [],
                    "request_id": "8e4f9a7f-4a4c-4d5e-b53e-1f6d9e7c2b10",
                }
            }
        }
    )

    error: ErrorBody
