"""Shared test fixtures.

Environment is configured before any app module is imported so settings and the
lazy database engine pick up the test values.
"""

from __future__ import annotations

import os
import secrets

os.environ["ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["AUTO_CREATE_TABLES"] = "false"
os.environ["SECRET_KEY"] = secrets.token_urlsafe(48)
os.environ["LOG_JSON"] = "false"
os.environ["LOG_LEVEL"] = "WARNING"
os.environ["RATE_LIMIT_ENABLED"] = "true"
os.environ.pop("GROQ_API_KEY", None)

from collections.abc import AsyncIterator, Iterator  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.rate_limit import InMemoryRateLimitStore, set_rate_limit_store  # noqa: E402
from app.db.session import create_all, get_session_factory  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
from app.services.llm.registry import set_provider_override  # noqa: E402
from tests.fakes import FakeProvider  # noqa: E402


@pytest.fixture(autouse=True)
async def _create_schema() -> AsyncIterator[None]:
    """Idempotent: the in-memory SQLite database persists for the whole process."""
    await create_all()
    yield


@pytest.fixture(autouse=True)
def _reset_state() -> Iterator[None]:
    """Isolate tests: fresh rate-limit store and no provider override."""
    set_rate_limit_store(InMemoryRateLimitStore())
    set_provider_override(None)
    yield
    set_rate_limit_store(InMemoryRateLimitStore())
    set_provider_override(None)


@pytest.fixture
def settings():
    return get_settings()


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(fastapi_app) as test_client:
        yield test_client


@pytest.fixture
def fake_provider() -> FakeProvider:
    provider = FakeProvider()
    set_provider_override(provider)
    return provider


@pytest.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    factory = get_session_factory()
    async with factory() as session:
        yield session
        await session.rollback()
