"""FastAPI application factory and ASGI entrypoint."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.ai.base import AIProvider
from app.ai.factory import build_ai_provider
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import ErrorCode, build_error_payload, register_exception_handlers
from app.core.logging import configure_logging, request_id_ctx
from app.db.session import create_engine_from_settings, create_session_factory

logger = logging.getLogger(__name__)

_API_DESCRIPTION = """
Production-ready AI Chatbot backend built with **FastAPI**, **SQLAlchemy 2.x async**,
**PostgreSQL**, and **Server-Sent Events (SSE)** streaming.

### Key features
- JWT bearer authentication with Argon2 password hashing
- Strict per-user ownership isolation for conversations and messages
- Replaceable AI provider abstraction with OpenAI-compatible adapter
- Safe failure semantics (no fabricated assistant messages on provider error)
- Consistent JSON error envelope across all endpoints
""".strip()


def create_app(
    *,
    settings: Settings | None = None,
    ai_provider: AIProvider | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()
    configure_logging(
        level=resolved_settings.log_level,
        json_logs=resolved_settings.log_json,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine_from_settings(resolved_settings)
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)
        app.state.settings = resolved_settings
        app.state.ai_provider = ai_provider or build_ai_provider(resolved_settings)

        logger.info(
            "Application started",
            extra={
                "app_env": resolved_settings.app_env,
                "ai_provider": app.state.ai_provider.provider_name,
                "ai_configured": app.state.ai_provider.is_configured,
            },
        )
        try:
            yield
        finally:
            await engine.dispose()
            logger.info("Application shut down")

    docs_url = "/docs" if resolved_settings.docs_enabled else None
    redoc_url = "/redoc" if resolved_settings.docs_enabled else None
    openapi_url = "/openapi.json" if resolved_settings.docs_enabled else None

    app = FastAPI(
        title=resolved_settings.app_name,
        version=__version__,
        description=_API_DESCRIPTION,
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
        lifespan=lifespan,
    )

    # Pre-populate state for direct TestClient/ASGI inspection before lifespan completes.
    app.state.settings = resolved_settings
    app.state.ai_provider = ai_provider or build_ai_provider(resolved_settings)

    cors_origins = resolved_settings.parsed_cors_origins
    if cors_origins:
        allow_credentials = "*" not in cors_origins
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_credentials=allow_credentials,
            allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        )

    @app.middleware("http")
    async def request_context_and_limits_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        incoming_id = request.headers.get("X-Request-ID", "").strip()
        request_id = incoming_id[:64] if incoming_id else str(uuid.uuid4())
        token = request_id_ctx.set(request_id)
        start = time.perf_counter()

        try:
            content_length = request.headers.get("content-length")
            if content_length is not None:
                try:
                    parsed_length = int(content_length)
                except ValueError:
                    return JSONResponse(
                        status_code=400,
                        content=build_error_payload(
                            code=ErrorCode.BAD_REQUEST,
                            message="Invalid Content-Length header.",
                            request_id=request_id,
                        ),
                        headers={"X-Request-ID": request_id},
                    )
                if parsed_length > resolved_settings.max_request_body_bytes:
                    return JSONResponse(
                        status_code=422,
                        content=build_error_payload(
                            code=ErrorCode.VALIDATION_ERROR,
                            message="Request body exceeds the maximum allowed size.",
                            request_id=request_id,
                        ),
                        headers={"X-Request-ID": request_id},
                    )

            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.info(
                "HTTP request completed",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                },
            )
            return response
        finally:
            request_id_ctx.reset(token)

    register_exception_handlers(app)
    app.include_router(api_router, prefix=resolved_settings.api_v1_prefix)
    return app


app = create_app()
