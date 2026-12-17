"""Groq provider error mapping.

The provider is the only component that talks to Groq, so its error mapping is
tested by stubbing the transport call rather than the network.
"""

from __future__ import annotations

import groq
import httpx
import pytest

from app.core.errors import PayloadTooLargeError, ProviderError
from app.services.llm.base import ChatMessage
from app.services.llm.groq_provider import GroqProvider

MODEL = "openai/gpt-oss-120b"


def _status_error(status: int, message: str) -> groq.APIStatusError:
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    response = httpx.Response(status, request=request)
    return groq.APIStatusError(message, response=response, body={"error": {"message": message}})


def _provider() -> GroqProvider:
    return GroqProvider("gsk_test_key", allowed_models=[MODEL])


async def _collect(provider: GroqProvider) -> None:
    async for _ in provider.stream(
        [ChatMessage(role="user", content="hi")],
        model=MODEL,
        temperature=0.2,
        max_tokens=100,
    ):
        pass


async def test_stream_413_maps_to_payload_too_large(monkeypatch):
    """A per-request token cap must surface as an actionable 413, not a generic
    provider outage, or the client cannot tell the user what to do."""
    provider = _provider()

    async def too_large(*args, **kwargs):
        raise _status_error(413, "Request too large: tokens per minute limit exceeded")

    monkeypatch.setattr(provider, "_create_stream", too_large)

    with pytest.raises(PayloadTooLargeError) as caught:
        await _collect(provider)

    assert caught.value.status_code == 413
    assert "too long" in caught.value.message.lower()


async def test_stream_other_status_errors_stay_generic(monkeypatch):
    provider = _provider()

    async def server_error(*args, **kwargs):
        raise _status_error(500, "internal error")

    monkeypatch.setattr(provider, "_create_stream", server_error)

    with pytest.raises(ProviderError):
        await _collect(provider)
