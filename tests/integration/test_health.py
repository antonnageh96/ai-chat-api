"""Integration tests for health, readiness, and error envelope."""

from __future__ import annotations

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine


async def test_liveness_endpoint(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "x-request-id" in response.headers


async def test_readiness_endpoint_ok(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "ok"}


async def test_readiness_endpoint_unavailable(
    client: AsyncClient,
    engine: AsyncEngine,
) -> None:
    await engine.dispose()
    # Replace execute on a failing session factory via monkeypatching app state
    from fastapi import FastAPI

    assert isinstance(client._transport.app, FastAPI)  # type: ignore[attr-defined]
    app: FastAPI = client._transport.app  # type: ignore[attr-defined]

    class _BrokenSession:
        async def __aenter__(self) -> _BrokenSession:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def execute(self, *_args: object, **_kwargs: object) -> None:
            raise RuntimeError("db down")

    app.state.session_factory = lambda: _BrokenSession()
    response = await client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "database": "unavailable"}


async def test_error_response_shape_on_unknown_route(client: AsyncClient) -> None:
    response = await client.get("/api/v1/does-not-exist", headers={"X-Request-ID": "req-123"})
    assert response.status_code == 404
    body = response.json()
    assert "error" in body
    assert body["error"]["code"] == "NOT_FOUND"
    assert isinstance(body["error"]["message"], str)
    assert isinstance(body["error"]["details"], list)
    assert body["error"]["request_id"] == "req-123"
