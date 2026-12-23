"""Health and readiness probe endpoints."""

from __future__ import annotations

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.api.deps import DBSession
from app.schemas.health import LivenessResponse, ReadinessResponse
from app.services.health import check_database_readiness

router = APIRouter(prefix="/health", tags=["Health"])


@router.get(
    "/live",
    response_model=LivenessResponse,
    summary="Process liveness check",
    description="Returns HTTP 200 when the API process is alive and accepting requests.",
)
async def liveness() -> LivenessResponse:
    return LivenessResponse(status="ok")


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ReadinessResponse,
            "description": "One or more required dependencies are unavailable.",
        }
    },
    summary="Dependency readiness check",
    description="Verifies required runtime dependencies such as the database.",
)
async def readiness(session: DBSession) -> ReadinessResponse | JSONResponse:
    db_ok = await check_database_readiness(session)
    if db_ok:
        return ReadinessResponse(status="ready", database="ok")
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content=ReadinessResponse(status="not_ready", database="unavailable").model_dump(),
    )
