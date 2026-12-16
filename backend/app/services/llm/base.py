"""Provider-agnostic LLM interface.

Everything above this layer speaks `ChatMessage`/`Completion`/`StreamDelta`, so
swapping Groq for another provider means adding one class, not touching routes.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Literal

Role = Literal["system", "user", "assistant"]


@dataclass(slots=True)
class ChatMessage:
    role: Role
    content: str

    def as_dict(self) -> dict[str, str]:
        return {"role": self.role, "content": self.content}


@dataclass(slots=True)
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

    def __add__(self, other: Usage) -> Usage:
        return Usage(
            prompt_tokens=self.prompt_tokens + other.prompt_tokens,
            completion_tokens=self.completion_tokens + other.completion_tokens,
            total_tokens=self.total_tokens + other.total_tokens,
        )


@dataclass(slots=True)
class Completion:
    content: str
    model: str
    finish_reason: str | None = None
    usage: Usage = field(default_factory=Usage)

    @property
    def truncated(self) -> bool:
        """True when generation stopped at the token cap rather than naturally."""
        return self.finish_reason == "length"


@dataclass(slots=True)
class StreamDelta:
    text: str = ""
    finish_reason: str | None = None
    usage: Usage | None = None


class LLMProvider(ABC):
    """A chat-completion backend."""

    name: str = "base"

    @abstractmethod
    def supports_model(self, model: str) -> bool:
        """Whether this provider can serve `model`."""

    @abstractmethod
    async def complete(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> Completion:
        """Return the full completion in one call."""

    @abstractmethod
    def stream(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> AsyncIterator[StreamDelta]:
        """Yield incremental deltas. Callers must consume or `aclose()` it."""

    async def aclose(self) -> None:
        """Release provider resources. Safe to call more than once."""
        return None


def estimate_tokens(text: str) -> int:
    """Rough token count (~4 characters per token).

    Deliberately approximate: this is used for context budgeting, never for
    billing. Actual usage comes from the provider's reported numbers.
    """
    if not text:
        return 0
    return max(1, len(text) // 4)
