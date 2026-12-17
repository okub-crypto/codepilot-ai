"""Datetime helpers.

SQLite returns naive datetimes for timezone-aware columns, PostgreSQL returns
aware ones. Normalising before comparison keeps both working.
"""

from __future__ import annotations

from datetime import UTC, datetime


def utcnow() -> datetime:
    return datetime.now(UTC)


def ensure_aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def is_expired(value: datetime | None, *, now: datetime | None = None) -> bool:
    normalized = ensure_aware(value)
    if normalized is None:
        return True
    return normalized <= (now or utcnow())
