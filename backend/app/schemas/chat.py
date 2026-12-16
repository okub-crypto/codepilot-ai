"""Chat request/response schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field, model_validator

from app.core.config import get_settings
from app.services.llm.prompts import AssistTask


class ChatRequest(BaseModel):
    message: str = Field(
        min_length=1,
        description="The user's prompt.",
        examples=["Explain what a Python decorator does."],
    )
    model: str | None = Field(
        default=None,
        description="Override the default model. Must be in LLM_ALLOWED_MODELS.",
    )
    task: AssistTask = Field(
        default=AssistTask.CHAT,
        description="Shapes the system prompt: chat, explain, generate, debug, "
        "refactor, document, tests or review.",
    )

    @model_validator(mode="after")
    def _check_length(self) -> ChatRequest:
        max_chars = get_settings().MAX_MESSAGE_CHARS
        if len(self.message) > max_chars:
            raise ValueError(f"message must be at most {max_chars} characters")
        if not self.message.strip():
            raise ValueError("message must not be blank")
        return self


class UsageOut(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class ChatResponse(BaseModel):
    reply: str
    model: str
    finish_reason: str | None = None
    truncated: bool = False
    usage: UsageOut = Field(default_factory=UsageOut)
