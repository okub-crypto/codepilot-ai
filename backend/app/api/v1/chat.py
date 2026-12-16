"""AI chat endpoint.

Phase 0: single-shot completion with a correct error contract. Conversation
persistence and SSE streaming are added in Phase 2.
"""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.api.deps import VerifiedUser, rate_limit
from app.core.config import get_settings
from app.core.errors import BadRequestError
from app.schemas.chat import ChatRequest, ChatResponse, UsageOut
from app.services.llm.base import ChatMessage
from app.services.llm.registry import get_provider

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=ChatResponse, summary="Send a prompt to the AI assistant")
async def chat(
    payload: ChatRequest, request: Request, user: VerifiedUser
) -> ChatResponse:
    settings = get_settings()
    await rate_limit(request, scope="chat", limit=settings.RATE_LIMIT_CHAT_PER_MINUTE)

    provider = get_provider()
    model = payload.model or settings.LLM_DEFAULT_MODEL
    if not provider.supports_model(model):
        raise BadRequestError(
            f"Model {model!r} is not available. Choose one of: {', '.join(settings.LLM_ALLOWED_MODELS)}"
        )

    completion = await provider.complete(
        [ChatMessage(role="user", content=payload.message)],
        model=model,
        temperature=settings.LLM_TEMPERATURE,
        max_tokens=settings.LLM_MAX_OUTPUT_TOKENS,
    )

    return ChatResponse(
        reply=completion.content,
        model=completion.model,
        finish_reason=completion.finish_reason,
        truncated=completion.truncated,
        usage=UsageOut(
            prompt_tokens=completion.usage.prompt_tokens,
            completion_tokens=completion.usage.completion_tokens,
            total_tokens=completion.usage.total_tokens,
        ),
    )
