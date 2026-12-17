"""Conversation and message persistence."""

from __future__ import annotations

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.core.timeutils import utcnow
from app.models.conversation import Conversation, Message
from app.models.enums import MessageRole
from app.models.user import User
from app.services.llm.base import ChatMessage, estimate_tokens

MAX_TITLE_LENGTH = 80


def derive_title(text: str) -> str:
    """A short, single-line title from the first user message."""
    cleaned = " ".join(text.split())
    if not cleaned:
        return "New chat"
    if len(cleaned) <= MAX_TITLE_LENGTH:
        return cleaned
    return cleaned[: MAX_TITLE_LENGTH - 1].rstrip() + "…"


class ConversationService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_owned(self, user: User, conversation_id: uuid.UUID) -> Conversation:
        """Fetch a conversation, enforcing ownership with a 404 for outsiders."""
        conversation = await self.db.get(Conversation, conversation_id)
        if conversation is None or conversation.user_id != user.id:
            raise NotFoundError("Conversation not found.")
        return conversation

    async def list_for_user(
        self,
        user: User,
        *,
        project_id: uuid.UUID | None = None,
        search: str | None = None,
        include_archived: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Conversation]:
        stmt = select(Conversation).where(Conversation.user_id == user.id)
        if project_id is not None:
            stmt = stmt.where(Conversation.project_id == project_id)
        if not include_archived:
            stmt = stmt.where(Conversation.archived.is_(False))
        if search:
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    Conversation.title.ilike(pattern),
                    Conversation.id.in_(
                        select(Message.conversation_id).where(Message.content.ilike(pattern))
                    ),
                )
            )
        stmt = (
            stmt.order_by(
                func.coalesce(Conversation.last_message_at, Conversation.created_at).desc()
            )
            .limit(min(limit, 100))
            .offset(offset)
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def create(
        self,
        user: User,
        *,
        title: str | None = None,
        project_id: uuid.UUID | None = None,
        model: str,
    ) -> Conversation:
        conversation = Conversation(
            user_id=user.id,
            project_id=project_id,
            title=(title or "New chat")[:200],
            model=model,
        )
        self.db.add(conversation)
        await self.db.commit()
        await self.db.refresh(conversation)
        return conversation

    async def rename(self, conversation: Conversation, title: str) -> Conversation:
        conversation.title = title.strip()[:200] or conversation.title
        await self.db.commit()
        await self.db.refresh(conversation)
        return conversation

    async def set_archived(self, conversation: Conversation, archived: bool) -> Conversation:
        conversation.archived = archived
        await self.db.commit()
        await self.db.refresh(conversation)
        return conversation

    async def delete(self, conversation: Conversation) -> None:
        await self.db.delete(conversation)
        await self.db.commit()

    async def messages(self, conversation: Conversation) -> list[Message]:
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.sequence, Message.created_at)
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def _next_sequence(self, conversation_id: uuid.UUID) -> int:
        stmt = select(func.coalesce(func.max(Message.sequence), 0)).where(
            Message.conversation_id == conversation_id
        )
        return int((await self.db.execute(stmt)).scalar_one()) + 1

    async def append_message(
        self,
        conversation: Conversation,
        *,
        role: MessageRole,
        content: str,
        model: str | None = None,
        finish_reason: str | None = None,
        token_count: int | None = None,
    ) -> Message:
        message = Message(
            conversation_id=conversation.id,
            role=role,
            content=content,
            sequence=await self._next_sequence(conversation.id),
            model=model,
            finish_reason=finish_reason,
            token_count=token_count if token_count is not None else estimate_tokens(content),
        )
        self.db.add(message)
        conversation.last_message_at = utcnow()
        if role == MessageRole.USER and conversation.title == "New chat":
            conversation.title = derive_title(content)
        await self.db.commit()
        await self.db.refresh(message)
        return message

    async def delete_message(self, conversation: Conversation, message_id: uuid.UUID) -> None:
        message = await self.db.get(Message, message_id)
        if message is None or message.conversation_id != conversation.id:
            raise NotFoundError("Message not found.")
        await self.db.delete(message)
        await self.db.commit()

    async def delete_messages_from(self, conversation: Conversation, sequence: int) -> None:
        """Used by regenerate: drop everything at or after `sequence`."""
        stmt = select(Message).where(
            Message.conversation_id == conversation.id, Message.sequence >= sequence
        )
        for message in (await self.db.execute(stmt)).scalars().all():
            await self.db.delete(message)
        await self.db.commit()

    async def history(self, conversation: Conversation) -> list[ChatMessage]:
        """Full transcript as provider-agnostic messages."""
        rows = await self.messages(conversation)
        return [
            ChatMessage(role=row.role.value, content=row.content)
            for row in rows
            if row.role != MessageRole.SYSTEM
        ]
