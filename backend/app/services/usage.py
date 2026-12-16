"""Token usage recording and aggregation."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.timeutils import utcnow
from app.models.enums import UsageKind
from app.models.usage import UsageRecord
from app.services.llm.base import Usage


async def record_usage(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    usage: Usage,
    model: str,
    provider: str = "groq",
    conversation_id: uuid.UUID | None = None,
    kind: UsageKind = UsageKind.CHAT,
) -> UsageRecord:
    record = UsageRecord(
        user_id=user_id,
        conversation_id=conversation_id,
        kind=kind,
        provider=provider,
        model=model,
        prompt_tokens=usage.prompt_tokens,
        completion_tokens=usage.completion_tokens,
        total_tokens=usage.total_tokens,
    )
    db.add(record)
    await db.commit()
    return record


@dataclass(slots=True)
class UsageSummary:
    total_tokens: int
    prompt_tokens: int
    completion_tokens: int
    requests: int
    window_start: datetime


async def summarise_usage(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    window: timedelta | None = None,
) -> UsageSummary:
    """Aggregate a user's usage, optionally limited to a rolling window."""
    stmt = select(
        func.coalesce(func.sum(UsageRecord.total_tokens), 0),
        func.coalesce(func.sum(UsageRecord.prompt_tokens), 0),
        func.coalesce(func.sum(UsageRecord.completion_tokens), 0),
        func.count(UsageRecord.id),
    ).where(UsageRecord.user_id == user_id)

    window_start = utcnow() - window if window else utcnow() - timedelta(days=365 * 100)
    if window is not None:
        stmt = stmt.where(UsageRecord.created_at >= window_start)

    row = (await db.execute(stmt)).one()
    return UsageSummary(
        total_tokens=int(row[0] or 0),
        prompt_tokens=int(row[1] or 0),
        completion_tokens=int(row[2] or 0),
        requests=int(row[3] or 0),
        window_start=window_start,
    )
