"""Test doubles for the external AI provider boundary.

The provider is the one place where a real network call would happen. Faking it
lets the tests exercise every other layer (routing, validation, error mapping,
persistence, quota enforcement) against real code.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from app.core.errors import ProviderError, ProviderTimeoutError
from app.services.llm.base import ChatMessage, Completion, LLMProvider, StreamDelta, Usage


class FakeProvider(LLMProvider):
    name = "fake"

    def __init__(
        self,
        *,
        reply: str = "Hello from the fake provider.",
        chunks: list[str] | None = None,
        fail_with: str | None = None,
        finish_reason: str = "stop",
        usage: Usage | None = None,
        models: list[str] | None = None,
    ) -> None:
        self.reply = reply
        self.chunks = chunks if chunks is not None else [reply]
        self.fail_with = fail_with
        self.finish_reason = finish_reason
        self.usage = usage or Usage(prompt_tokens=10, completion_tokens=20, total_tokens=30)
        self.models = models
        self.calls: list[list[ChatMessage]] = []
        self.stream_calls: list[list[ChatMessage]] = []
        self.closed = False

    def supports_model(self, model: str) -> bool:
        return self.models is None or model in self.models

    def _maybe_fail(self) -> None:
        if self.fail_with == "timeout":
            raise ProviderTimeoutError()
        if self.fail_with:
            raise ProviderError()

    async def complete(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> Completion:
        self.calls.append(list(messages))
        self._maybe_fail()
        return Completion(
            content=self.reply,
            model=model,
            finish_reason=self.finish_reason,
            usage=self.usage,
        )

    async def stream(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> AsyncIterator[StreamDelta]:
        self.stream_calls.append(list(messages))
        self._maybe_fail()
        for index, chunk in enumerate(self.chunks):
            last = index == len(self.chunks) - 1
            yield StreamDelta(
                text=chunk,
                finish_reason=self.finish_reason if last else None,
                usage=self.usage if last else None,
            )

    async def aclose(self) -> None:
        self.closed = True
