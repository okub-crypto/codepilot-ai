"""Conversation CRUD, message history and AI replies (streaming and not)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, Request, status
from fastapi.responses import StreamingResponse

from app.api.deps import CurrentUser, DbSession, VerifiedUser, rate_limit
from app.core.config import get_settings
from app.db.session import get_session_factory
from app.models.enums import MessageRole
from app.schemas.conversation import (
    ChatReply,
    ConversationCreate,
    ConversationDetail,
    ConversationOut,
    ConversationUpdate,
    MessageOut,
    SendMessageRequest,
    UsageOut2,
)
from app.services.billing import service as billing
from app.services.chat import (
    complete_turn,
    drop_trailing_assistant_messages,
    prepare_turn,
    stream_turn,
    validate_model,
)
from app.services.conversations import ConversationService
from app.services.llm.registry import get_provider

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.get("", response_model=list[ConversationOut], summary="List conversations")
async def list_conversations(
    user: CurrentUser,
    db: DbSession,
    project_id: uuid.UUID | None = None,
    search: str | None = Query(default=None, max_length=200),
    include_archived: bool = False,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[ConversationOut]:
    conversations = await ConversationService(db).list_for_user(
        user,
        project_id=project_id,
        search=search,
        include_archived=include_archived,
        limit=limit,
        offset=offset,
    )
    return [ConversationOut.model_validate(item) for item in conversations]


@router.post(
    "",
    response_model=ConversationOut,
    status_code=status.HTTP_201_CREATED,
    summary="Start a conversation",
)
async def create_conversation(
    payload: ConversationCreate, user: VerifiedUser, db: DbSession
) -> ConversationOut:
    settings = get_settings()
    conversation = await ConversationService(db).create(
        user,
        title=payload.title,
        project_id=payload.project_id,
        model=payload.model or settings.LLM_DEFAULT_MODEL,
    )
    return ConversationOut.model_validate(conversation)


@router.get("/{conversation_id}", response_model=ConversationDetail, summary="Get a conversation")
async def get_conversation(
    conversation_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> ConversationDetail:
    service = ConversationService(db)
    conversation = await service.get_owned(user, conversation_id)
    messages = await service.messages(conversation)
    base = ConversationOut.model_validate(conversation)
    return ConversationDetail(
        **base.model_dump(),
        messages=[MessageOut.model_validate(message) for message in messages],
    )


@router.patch("/{conversation_id}", response_model=ConversationOut, summary="Rename or archive")
async def update_conversation(
    conversation_id: uuid.UUID,
    payload: ConversationUpdate,
    user: CurrentUser,
    db: DbSession,
) -> ConversationOut:
    service = ConversationService(db)
    conversation = await service.get_owned(user, conversation_id)

    if payload.title is not None:
        conversation = await service.rename(conversation, payload.title)
    if payload.archived is not None:
        conversation = await service.set_archived(conversation, payload.archived)
    return ConversationOut.model_validate(conversation)


@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Delete a conversation",
)
async def delete_conversation(conversation_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    service = ConversationService(db)
    conversation = await service.get_owned(user, conversation_id)
    await service.delete(conversation)


@router.get(
    "/{conversation_id}/messages",
    response_model=list[MessageOut],
    summary="Message history",
)
async def list_messages(
    conversation_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> list[MessageOut]:
    service = ConversationService(db)
    conversation = await service.get_owned(user, conversation_id)
    return [MessageOut.model_validate(m) for m in await service.messages(conversation)]


@router.delete(
    "/{conversation_id}/messages/{message_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Delete one message",
)
async def delete_message(
    conversation_id: uuid.UUID, message_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> None:
    service = ConversationService(db)
    conversation = await service.get_owned(user, conversation_id)
    await service.delete_message(conversation, message_id)


@router.post(
    "/{conversation_id}/messages",
    response_model=ChatReply,
    summary="Send a message and wait for the full reply",
)
async def send_message(
    conversation_id: uuid.UUID,
    payload: SendMessageRequest,
    request: Request,
    user: VerifiedUser,
    db: DbSession,
) -> ChatReply:
    settings = get_settings()
    await rate_limit(request, scope="chat", limit=settings.RATE_LIMIT_CHAT_PER_MINUTE)
    await billing.enforce_quota(db, user, "chat")

    provider = get_provider()
    service = ConversationService(db)
    conversation = await service.get_owned(user, conversation_id)
    model = payload.model or conversation.model or settings.LLM_DEFAULT_MODEL
    validate_model(provider, model)

    if payload.regenerate:
        await drop_trailing_assistant_messages(db, conversation)

    user_message = await service.append_message(
        conversation, role=MessageRole.USER, content=payload.content
    )

    prepared = await prepare_turn(
        db,
        conversation=conversation,
        user=user,
        content=payload.content,
        task=payload.task,
        model=model,
        use_project_context=payload.use_project_context,
    )
    assistant_message, completion = await complete_turn(
        db, provider=provider, prepared=prepared, user=user, conversation=conversation
    )

    return ChatReply(
        conversation_id=conversation.id,
        user_message=MessageOut.model_validate(user_message),
        assistant_message=MessageOut.model_validate(assistant_message),
        usage=UsageOut2(
            prompt_tokens=completion.usage.prompt_tokens,
            completion_tokens=completion.usage.completion_tokens,
            total_tokens=completion.usage.total_tokens,
        ),
        model=completion.model,
        history_truncated=prepared.history_truncated,
        context_files=prepared.context_files,
    )


@router.post(
    "/{conversation_id}/messages/stream",
    summary="Send a message and stream the reply as Server-Sent Events",
    response_class=StreamingResponse,
)
async def stream_message(
    conversation_id: uuid.UUID,
    payload: SendMessageRequest,
    request: Request,
    user: VerifiedUser,
    db: DbSession,
) -> StreamingResponse:
    """Stream tokens as SSE frames: meta, delta, usage, done (or error).

    The user message is persisted before streaming starts so it survives a
    disconnect. The assistant reply is persisted by the generator itself.
    """
    settings = get_settings()
    await rate_limit(request, scope="chat", limit=settings.RATE_LIMIT_CHAT_PER_MINUTE)
    await billing.enforce_quota(db, user, "chat")

    provider = get_provider()
    service = ConversationService(db)
    conversation = await service.get_owned(user, conversation_id)
    model = payload.model or conversation.model or settings.LLM_DEFAULT_MODEL
    validate_model(provider, model)

    if payload.regenerate:
        await drop_trailing_assistant_messages(db, conversation)
        # The prompt being regenerated is already the last row; appending it
        # again would show the question twice and waste the token budget.
        rows = await service.messages(conversation)
        already_stored = (
            bool(rows)
            and rows[-1].role == MessageRole.USER
            and rows[-1].content == payload.content
        )
        if not already_stored:
            await service.append_message(
                conversation, role=MessageRole.USER, content=payload.content
            )
    else:
        await service.append_message(
            conversation, role=MessageRole.USER, content=payload.content
        )

    prepared = await prepare_turn(
        db,
        conversation=conversation,
        user=user,
        content=payload.content,
        task=payload.task,
        model=model,
        use_project_context=payload.use_project_context,
    )

    return StreamingResponse(
        stream_turn(
            session_factory=get_session_factory(),
            provider=provider,
            prepared=prepared,
            user_id=user.id,
            conversation_id=conversation.id,
            is_disconnected=request.is_disconnected,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            # Stop nginx from buffering the stream.
            "X-Accel-Buffering": "no",
        },
    )
