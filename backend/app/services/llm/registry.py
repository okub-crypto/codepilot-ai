"""Provider selection, lazily constructed.

Building the client lazily (instead of at import time) means a missing API key
produces a clean 503 on the chat route rather than crashing the whole process.
"""

from __future__ import annotations

import threading

from app.core.config import get_settings
from app.core.errors import ProviderNotConfiguredError
from app.services.llm.base import LLMProvider
from app.services.llm.groq_provider import GroqProvider

_override: LLMProvider | None = None
_cached: LLMProvider | None = None
_lock = threading.Lock()


def build_provider() -> LLMProvider:
    settings = get_settings()
    provider = settings.LLM_PROVIDER.lower()

    if provider == "groq":
        api_key = settings.GROQ_API_KEY.get_secret_value() if settings.GROQ_API_KEY else None
        if not api_key:
            raise ProviderNotConfiguredError(
                "GROQ_API_KEY is not set, so the AI assistant is unavailable."
            )
        return GroqProvider(
            api_key,
            allowed_models=settings.LLM_ALLOWED_MODELS,
            timeout_seconds=settings.LLM_REQUEST_TIMEOUT_SECONDS,
            max_retries=settings.LLM_MAX_RETRIES,
        )

    raise ProviderNotConfiguredError(f"Unsupported LLM provider: {settings.LLM_PROVIDER!r}")


def get_provider() -> LLMProvider:
    global _cached
    if _override is not None:
        return _override
    with _lock:
        if _cached is None:
            _cached = build_provider()
        return _cached


def set_provider_override(provider: LLMProvider | None) -> None:
    """Test hook: inject a provider, or pass None to restore lazy construction."""
    global _override, _cached
    _override = provider
    if provider is None:
        _cached = None


async def reset_provider() -> None:
    global _cached, _override
    provider = _cached
    _cached = None
    _override = None
    if provider is not None:
        await provider.aclose()
