"""Conversation and message schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.services.llm.prompts import AssistTask


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    project_id: uuid.UUID | None = None
    model: str | None = Field(default=None, max_length=80)


class ConversationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    archived: bool | None = None


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    content: str
    sequence: int
    model: str | None
    finish_reason: str | None
    token_count: int
    created_at: datetime


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    model: str
    project_id: uuid.UUID | None
    archived: bool
    created_at: datetime
    updated_at: datetime
    last_message_at: datetime | None


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]


class SendMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=32_000)
    model: str | None = Field(default=None, max_length=80)
    task: AssistTask = AssistTask.CHAT
    use_project_context: bool = True
    # Discard the last assistant reply and answer again.
    regenerate: bool = False

    @field_validator("content")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message must not be blank.")
        return value


class UsageOut2(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated: bool = False


class ChatReply(BaseModel):
    conversation_id: uuid.UUID
    user_message: MessageOut
    assistant_message: MessageOut
    usage: UsageOut2
    model: str
    history_truncated: bool = False
    context_files: list[str] = Field(default_factory=list)


class UsageSummaryOut(BaseModel):
    total_tokens: int
    prompt_tokens: int
    completion_tokens: int
    requests: int
