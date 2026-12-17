"""Usage and quota reporting."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.schemas.conversation import UsageSummaryOut
from app.services.usage import summarise_usage

router = APIRouter(prefix="/usage", tags=["usage"])


@router.get("", response_model=UsageSummaryOut, summary="Token usage for the current user")
async def get_usage(
    user: CurrentUser,
    db: DbSession,
    days: int = Query(default=30, ge=1, le=365),
) -> UsageSummaryOut:
    from datetime import timedelta

    summary = await summarise_usage(db, user_id=user.id, window=timedelta(days=days))
    return UsageSummaryOut(
        total_tokens=summary.total_tokens,
        prompt_tokens=summary.prompt_tokens,
        completion_tokens=summary.completion_tokens,
        requests=summary.requests,
    )
