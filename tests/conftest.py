"""Shared pytest fixtures for isolated async database and HTTP client testing."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
)

from app.ai.providers.unconfigured import UnconfiguredAIProvider
from app.core.config import Settings
from app.db.base import Base
from app.db.models import Conversation, Message, User  # noqa: F401
from app.db.session import create_engine_from_settings, create_session_factory
from app.main import create_app
from tests.fakes import FakeAIProvider


def build_test_settings(database_url: str, **overrides: object) -> Settings:
    """Create deterministic Settings isolated from developer `.env` files."""
    defaults: dict[str, object] = {
        "app_name": "AI Chat API Test",
        "app_env": "test",
        "debug": False,
        "api_v1_prefix": "/api/v1",
        "secret_key": "test-secret-key-at-least-32-characters-long",
        "jwt_algorithm": "HS256",
        "access_token_expire_minutes": 60,
        "database_url": database_url,
        "ai_provider": "openai_compatible",
        "ai_api_key": None,
        "default_ai_model": "test-model",
        "ai_request_timeout_seconds": 5.0,
        "ai_temperature": 0.5,
        "max_message_length": 500,
        "max_context_messages": 6,
        "cors_origins": "http://localhost:3000",
        "log_level": "WARNING",
        "log_json": False,
    }
    defaults.update(overrides)
    return Settings(**defaults, _env_file=None)  # type: ignore[call-arg]


@pytest_asyncio.fixture
async def db_url(tmp_path: Path) -> str:
    """Return an isolated per-test database URL (SQLite by default, PostgreSQL via env)."""
    external = os.environ.get("TEST_DATABASE_URL")
    if external:
        return external
    db_file = tmp_path / "test_ai_chat.db"
    return f"sqlite+aiosqlite:///{db_file}"


@pytest_asyncio.fixture
async def test_settings(db_url: str) -> Settings:
    return build_test_settings(db_url)


@pytest_asyncio.fixture
async def fake_ai() -> FakeAIProvider:
    return FakeAIProvider()


@pytest_asyncio.fixture
async def engine(test_settings: Settings) -> AsyncIterator[AsyncEngine]:
    eng = create_engine_from_settings(test_settings)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await eng.dispose()


@pytest_asyncio.fixture
async def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return create_session_factory(engine)


@pytest_asyncio.fixture
async def db_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    async with session_factory() as session:
        yield session


@pytest_asyncio.fixture
async def app(
    test_settings: Settings,
    engine: AsyncEngine,
    session_factory: async_sessionmaker[AsyncSession],
    fake_ai: FakeAIProvider,
) -> FastAPI:
    application = create_app(settings=test_settings, ai_provider=fake_ai)
    application.state.engine = engine
    application.state.session_factory = session_factory
    application.state.settings = test_settings
    application.state.ai_provider = fake_ai
    return application


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client


@pytest_asyncio.fixture
async def unconfigured_client(
    test_settings: Settings,
    engine: AsyncEngine,
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncClient]:
    application = create_app(
        settings=test_settings,
        ai_provider=UnconfiguredAIProvider(),
    )
    application.state.engine = engine
    application.state.session_factory = session_factory
    application.state.settings = test_settings
    transport = ASGITransport(app=application)
    async with AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client


@pytest.fixture
def register_and_login():
    """Return an async helper that registers a user and returns auth headers + user info."""

    async def _helper(
        client: AsyncClient,
        *,
        email: str = "alice@example.com",
        password: str = "strong-password-123",
        display_name: str | None = "Alice",
    ) -> dict[str, object]:
        reg_resp = await client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password, "display_name": display_name},
        )
        assert reg_resp.status_code == 201, reg_resp.text
        user_data = reg_resp.json()

        login_resp = await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        assert login_resp.status_code == 200, login_resp.text
        token_data = login_resp.json()
        return {
            "user": user_data,
            "token": token_data["access_token"],
            "headers": {"Authorization": f"Bearer {token_data['access_token']}"},
        }

    return _helper
