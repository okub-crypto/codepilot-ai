"""Stateless single-shot completion.

Conversations are the primary interface (see `conversations.py`); this endpoint
exists for quick one-off prompts and for integrations that do not want history.
"""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.api.deps import DbSession, VerifiedUser, rate_limit
from app.core.config import get_settings
from app.models.enums import UsageKind
from app.schemas.chat import ChatRequest, ChatResponse, UsageOut
from app.services.billing import service as billing
from app.services.chat import validate_model
from app.services.llm.base import ChatMessage
from app.services.llm.prompts import AssistTask, build_system_prompt
from app.services.llm.registry import get_provider
from app.services.usage import record_usage

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=ChatResponse, summary="One-shot prompt (no history)")
async def chat(
    payload: ChatRequest, request: Request, user: VerifiedUser, db: DbSession
) -> ChatResponse:
    settings = get_settings()
    await rate_limit(request, scope="chat", limit=settings.RATE_LIMIT_CHAT_PER_MINUTE)
    await billing.enforce_quota(db, user, "chat")

    provider = get_provider()
    model = payload.model or settings.LLM_DEFAULT_MODEL
    validate_model(provider, model)

    messages = [
        ChatMessage(role="system", content=build_system_prompt(AssistTask(payload.task))),
        ChatMessage(role="user", content=payload.message),
    ]

    completion = await provider.complete(
        messages,
        model=model,
        temperature=settings.LLM_TEMPERATURE,
        max_tokens=settings.LLM_MAX_OUTPUT_TOKENS,
    )

    await record_usage(
        db,
        user_id=user.id,
        usage=completion.usage,
        model=completion.model,
        kind=UsageKind.COMPLETION,
    )

    return ChatResponse(
        reply=completion.content,
        model=completion.model,
        finish_reason=completion.finish_reason,
        truncated=completion.finish_reason == "length",
        usage=UsageOut(
            prompt_tokens=completion.usage.prompt_tokens,
            completion_tokens=completion.usage.completion_tokens,
            total_tokens=completion.usage.total_tokens,
        ),
    )
