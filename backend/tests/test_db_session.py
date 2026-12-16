"""Engine/session bootstrap must work from a cold start.

Regression guard: the session factory used to take a non-reentrant lock and
then re-enter get_engine(), which deadlocked the event loop on the first
database request of a fresh process. The test suite did not catch it because
the fixtures pre-warm the engine.
"""

from __future__ import annotations

import threading

from app.db import session as db_session


def test_cold_start_session_factory_does_not_deadlock(monkeypatch):
    monkeypatch.setattr(db_session, "_engine", None)
    monkeypatch.setattr(db_session, "_session_factory", None)

    outcome: dict[str, object] = {}

    def build() -> None:
        outcome["factory"] = db_session.get_session_factory()

    worker = threading.Thread(target=build, daemon=True)
    worker.start()
    worker.join(timeout=5)

    assert not worker.is_alive(), "get_session_factory() deadlocked on a cold start"
    assert outcome["factory"] is not None


def test_cold_start_engine_is_shared(monkeypatch):
    monkeypatch.setattr(db_session, "_engine", None)
    monkeypatch.setattr(db_session, "_session_factory", None)

    first = db_session.get_engine()
    second = db_session.get_engine()
    factory = db_session.get_session_factory()

    assert first is second
    assert factory is db_session.get_session_factory()


def test_cold_start_check_database(monkeypatch):
    monkeypatch.setattr(db_session, "_engine", None)
    monkeypatch.setattr(db_session, "_session_factory", None)

    import asyncio

    assert asyncio.run(db_session.check_database()) is True
