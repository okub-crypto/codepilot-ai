"""Chat orchestration: prompt assembly, context budgeting, streaming, persistence."""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError, BadRequestError
from app.models.conversation import Conversation, Message
from app.models.enums import MessageRole, UsageKind
from app.models.project import Project
from app.models.user import User
from app.services.context import ContextBudget, fit_history
from app.services.conversations import ConversationService
from app.services.llm.base import ChatMessage, Completion, LLMProvider, Usage, estimate_tokens
from app.services.llm.prompts import AssistTask, build_project_context, build_system_prompt
from app.services.repo_index import retrieve_project_context
from app.services.usage import record_usage

logger = logging.getLogger(__name__)


def sse(event: str, data: dict) -> str:
    """Format one Server-Sent Event frame."""
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


@dataclass(slots=True)
class PreparedTurn:
    messages: list[ChatMessage]
    model: str
    history_truncated: bool = False
    context_files: list[str] = field(default_factory=list)


async def prepare_turn(
    db: AsyncSession,
    *,
    conversation: Conversation,
    user: User,
    content: str,
    task: AssistTask,
    model: str,
    use_project_context: bool = True,
) -> PreparedTurn:
    """Build the full message list for one turn."""
    settings = get_settings()
    service = ConversationService(db)

    history = await service.history(conversation)
    # The new user message has not been persisted yet when called from the
    # non-streaming path, so append it here; callers that already persisted it
    # pass the same content and we avoid duplicating it.
    if not history or history[-1].content != content or history[-1].role != "user":
        history = [*history, ChatMessage(role="user", content=content)]

    context_files: list[str] = []
    project_context = ""
    if use_project_context and conversation.project_id is not None:
        retrieved = await retrieve_project_context(
            db, project_id=conversation.project_id, query=content
        )
        if retrieved:
            project = await db.get(Project, conversation.project_id)
            project_context = build_project_context(
                project_name=project.name if project else "project",
                language=project.language if project else "",
                files=retrieved,
            )
            context_files = [item["path"] for item in retrieved]

    system_prompt = build_system_prompt(task, project_context=project_context)
    reserved = estimate_tokens(system_prompt)

    # History is trimmed to whichever is smaller: the model's context window
    # or the configured history budget plus room for the reply. Providers can
    # enforce a per-request cap (e.g. a tokens-per-minute quota) that is far
    # below the context window, so the budget must be configurable.
    budget = ContextBudget(
        max_tokens=min(
            settings.LLM_CONTEXT_WINDOW_TOKENS,
            settings.LLM_HISTORY_TOKEN_BUDGET + settings.LLM_MAX_OUTPUT_TOKENS,
        ),
        reserve_for_output=settings.LLM_MAX_OUTPUT_TOKENS,
    )
    fitted, truncated = fit_history(history, budget=budget, reserved_tokens=reserved)

    return PreparedTurn(
        messages=[ChatMessage(role="system", content=system_prompt), *fitted],
        model=model,
        history_truncated=truncated,
        context_files=context_files,
    )


async def complete_turn(
    db: AsyncSession,
    *,
    provider: LLMProvider,
    prepared: PreparedTurn,
    user: User,
    conversation: Conversation,
) -> tuple[Message, Completion]:
    """Non-streaming turn: get the reply, persist it, record usage."""
    settings = get_settings()
    completion = await provider.complete(
        prepared.messages,
        model=prepared.model,
        temperature=settings.LLM_TEMPERATURE,
        max_tokens=settings.LLM_MAX_OUTPUT_TOKENS,
    )

    message = await ConversationService(db).append_message(
        conversation,
        role=MessageRole.ASSISTANT,
        content=completion.content,
        model=completion.model,
        finish_reason=completion.finish_reason,
        token_count=completion.usage.completion_tokens or estimate_tokens(completion.content),
    )
    await record_usage(
        db,
        user_id=user.id,
        usage=completion.usage,
        model=completion.model,
        conversation_id=conversation.id,
        kind=UsageKind.COMPLETION,
    )
    return message, completion


async def stream_turn(
    *,
    session_factory,
    provider: LLMProvider,
    prepared: PreparedTurn,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    is_disconnected: Callable[[], Awaitable[bool]],
) -> AsyncIterator[str]:
    """Yield SSE frames for a streaming turn.

    Opens its own database session because a StreamingResponse outlives the
    request-scoped dependency session. The partial reply is persisted even if
    the client disconnects mid-stream, so nothing the user paid for is lost.
    """
    settings = get_settings()

    yield sse(
        "meta",
        {
            "conversation_id": str(conversation_id),
            "model": prepared.model,
            "history_truncated": prepared.history_truncated,
            "context_files": prepared.context_files,
        },
    )

    chunks: list[str] = []
    finish_reason: str | None = None
    reported_usage: Usage | None = None
    disconnected = False

    try:
        async for delta in provider.stream(
            prepared.messages,
            model=prepared.model,
            temperature=settings.LLM_TEMPERATURE,
            max_tokens=settings.LLM_MAX_OUTPUT_TOKENS,
        ):
            if await is_disconnected():
                disconnected = True
                break
            if delta.text:
                chunks.append(delta.text)
                yield sse("delta", {"text": delta.text})
            if delta.finish_reason:
                finish_reason = delta.finish_reason
            if delta.usage:
                reported_usage = delta.usage
    except AppError as exc:
        yield sse("error", {"code": exc.code, "message": exc.message})
        await _persist_partial(
            session_factory,
            conversation_id=conversation_id,
            user_id=user_id,
            text="".join(chunks),
            model=prepared.model,
            finish_reason="error",
            usage=reported_usage,
        )
        return
    except Exception:
        logger.exception("stream_turn_failed conversation_id=%s", conversation_id)
        yield sse("error", {"code": "stream_failed", "message": "The response was interrupted."})
        await _persist_partial(
            session_factory,
            conversation_id=conversation_id,
            user_id=user_id,
            text="".join(chunks),
            model=prepared.model,
            finish_reason="error",
            usage=reported_usage,
        )
        return

    text = "".join(chunks)
    # Streaming providers often omit usage; estimate so billing is still bounded.
    estimated = reported_usage is None
    usage = reported_usage or Usage(
        prompt_tokens=sum(estimate_tokens(m.content) for m in prepared.messages),
        completion_tokens=estimate_tokens(text),
        total_tokens=0,
    )
    if usage.total_tokens == 0:
        usage = Usage(
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            total_tokens=usage.prompt_tokens + usage.completion_tokens,
        )

    message_id = await _persist_partial(
        session_factory,
        conversation_id=conversation_id,
        user_id=user_id,
        text=text,
        model=prepared.model,
        finish_reason="cancelled" if disconnected else finish_reason,
        usage=usage,
    )

    yield sse(
        "usage",
        {
            "prompt_tokens": usage.prompt_tokens,
            "completion_tokens": usage.completion_tokens,
            "total_tokens": usage.total_tokens,
            "estimated": estimated,
        },
    )
    yield sse(
        "done",
        {
            "message_id": message_id,
            "finish_reason": "cancelled" if disconnected else finish_reason,
            "cancelled": disconnected,
        },
    )


async def _persist_partial(
    session_factory,
    *,
    conversation_id: uuid.UUID,
    user_id: uuid.UUID,
    text: str,
    model: str,
    finish_reason: str | None,
    usage: Usage | None,
) -> str | None:
    """Save whatever the assistant produced, even a partial response."""
    if not text.strip():
        return None
    async with session_factory() as session:
        conversation = await session.get(Conversation, conversation_id)
        if conversation is None:
            return None
        message = await ConversationService(session).append_message(
            conversation,
            role=MessageRole.ASSISTANT,
            content=text,
            model=model,
            finish_reason=finish_reason,
            token_count=usage.completion_tokens if usage else None,
        )
        if usage is not None:
            await record_usage(
                session,
                user_id=user_id,
                usage=usage,
                model=model,
                conversation_id=conversation_id,
                kind=UsageKind.STREAM,
            )
        return str(message.id)


async def drop_trailing_assistant_messages(db: AsyncSession, conversation: Conversation) -> int:
    """Remove trailing assistant messages so a regenerate has something to redo."""
    rows = await ConversationService(db).messages(conversation)
    removed = 0
    for message in reversed(rows):
        if message.role != MessageRole.ASSISTANT:
            break
        await ConversationService(db).delete_message(conversation, message.id)
        removed += 1
    return removed


def validate_model(provider: LLMProvider, model: str) -> None:
    settings = get_settings()
    if not provider.supports_model(model):
        raise BadRequestError(
            f"Model {model!r} is not available. Choose one of: "
            f"{', '.join(settings.LLM_ALLOWED_MODELS)}"
        )
