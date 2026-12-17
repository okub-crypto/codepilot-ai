"""Shared test fixtures.

Environment is configured before any app module is imported so settings and the
lazy database engine pick up the test values.
"""

from __future__ import annotations

import os
import re
import secrets

os.environ["ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./_pytest.db"
os.environ["AUTO_CREATE_TABLES"] = "false"
os.environ["SECRET_KEY"] = secrets.token_urlsafe(48)
os.environ["LOG_JSON"] = "false"
os.environ["LOG_LEVEL"] = "WARNING"
os.environ["RATE_LIMIT_ENABLED"] = "true"
# Most tests focus on behaviour other than the verification gate; the gate
# itself is covered explicitly in test_verification_gate.py.
os.environ["REQUIRE_EMAIL_VERIFICATION"] = "false"
# An empty value outranks the .env file, which may hold a real key on a
# developer machine; tests assert the "not configured" contract explicitly.
os.environ["GROQ_API_KEY"] = ""

from collections.abc import AsyncIterator, Iterator  # noqa: E402
from dataclasses import dataclass, field  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.rate_limit import InMemoryRateLimitStore, set_rate_limit_store  # noqa: E402
from app.db.session import create_all, drop_all, get_session_factory  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
from app.services.email import set_email_sender  # noqa: E402
from app.services.llm.registry import set_provider_override  # noqa: E402
from tests.fakes import FakeProvider  # noqa: E402

_TOKEN_RE = re.compile(r"[?&]token=([A-Za-z0-9_\-]+)")


@dataclass
class RecordedEmail:
    to: str
    subject: str
    body: str


@dataclass
class RecordingEmailSender:
    """Captures outbound mail so tests can follow the link a user would click."""

    messages: list[RecordedEmail] = field(default_factory=list)

    async def send(self, *, to: str, subject: str, body: str) -> None:
        self.messages.append(RecordedEmail(to=to, subject=subject, body=body))

    def last_token(self) -> str:
        assert self.messages, "no email was sent"
        match = _TOKEN_RE.search(self.messages[-1].body)
        assert match, f"no token found in email body: {self.messages[-1].body!r}"
        return match.group(1)

    def tokens(self) -> list[str]:
        found = []
        for message in self.messages:
            match = _TOKEN_RE.search(message.body)
            if match:
                found.append(match.group(1))
        return found


@pytest.fixture(autouse=True)
async def _reset_database() -> AsyncIterator[None]:
    """Full isolation: every test starts from an empty schema."""
    await drop_all()
    await create_all()
    yield


@pytest.fixture(autouse=True)
def _reset_state(email_sender: RecordingEmailSender) -> Iterator[None]:
    set_rate_limit_store(InMemoryRateLimitStore())
    set_provider_override(None)
    yield
    set_rate_limit_store(InMemoryRateLimitStore())
    set_provider_override(None)
    set_email_sender(None)


@pytest.fixture
def email_sender() -> RecordingEmailSender:
    sender = RecordingEmailSender()
    set_email_sender(sender)
    return sender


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
def auth(client) -> dict:
    """A registered, logged-in user. Returns email/password/access/refresh/user."""
    from tests.helpers import register_and_login

    return register_and_login(client)


@pytest.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    factory = get_session_factory()
    async with factory() as session:
        yield session
        await session.rollback()
