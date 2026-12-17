"""Groq implementation of the LLM provider interface."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator

import groq
from groq import AsyncGroq

from app.core.errors import PayloadTooLargeError, ProviderError, ProviderTimeoutError
from app.services.llm.base import ChatMessage, Completion, LLMProvider, StreamDelta, Usage

logger = logging.getLogger(__name__)


class GroqProvider(LLMProvider):
    name = "groq"

    def __init__(
        self,
        api_key: str,
        *,
        allowed_models: list[str] | None = None,
        timeout_seconds: float = 60.0,
        max_retries: int = 2,
    ) -> None:
        if not api_key:
            # Raised at construction, which is inside the lazy provider factory,
            # never at import time.
            raise ProviderError("Groq API key is missing.")
        self._client = AsyncGroq(
            api_key=api_key,
            timeout=timeout_seconds,
            max_retries=max_retries,
        )
        self._allowed_models = set(allowed_models or [])

    def supports_model(self, model: str) -> bool:
        return not self._allowed_models or model in self._allowed_models

    async def complete(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> Completion:
        try:
            response = await self._client.chat.completions.create(
                model=model,
                messages=[m.as_dict() for m in messages],
                temperature=temperature,
                max_tokens=max_tokens,
            )
        except groq.APITimeoutError as exc:
            logger.warning("groq_timeout model=%s", model)
            raise ProviderTimeoutError() from exc
        except groq.AuthenticationError as exc:
            # Configuration fault on our side, not the caller's.
            logger.error("groq_auth_failed: check GROQ_API_KEY")
            raise ProviderError("The AI provider rejected our credentials.") from exc
        except groq.RateLimitError as exc:
            logger.warning("groq_rate_limited model=%s", model)
            raise ProviderError("The AI provider is rate limiting us. Try again shortly.") from exc
        except groq.APIStatusError as exc:
            if exc.status_code == 413:
                # Per-request token cap (e.g. a tokens-per-minute quota) hit.
                logger.warning("groq_request_too_large model=%s", model)
                raise PayloadTooLargeError(
                    "This conversation is too long for the current model limit. "
                    "Start a new chat or shorten your message."
                ) from exc
            logger.exception("groq_api_error model=%s", model)
            raise ProviderError() from exc
        except Exception as exc:  # network faults, DNS, TLS
            logger.exception("groq_unexpected_error model=%s", model)
            raise ProviderError() from exc

        choice = response.choices[0]
        usage = response.usage
        return Completion(
            content=choice.message.content or "",
            model=response.model or model,
            finish_reason=choice.finish_reason,
            usage=Usage(
                prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
                total_tokens=getattr(usage, "total_tokens", 0) or 0,
            ),
        )

    async def _create_stream(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        temperature: float,
        max_tokens: int,
    ):
        """Open a stream, requesting token usage when the provider supports it."""
        kwargs = {
            "model": model,
            "messages": [m.as_dict() for m in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        try:
            return await self._client.chat.completions.create(
                **kwargs, stream_options={"include_usage": True}
            )
        except groq.APIStatusError:
            # Older/limited deployments reject stream_options; usage is then
            # estimated by the caller.
            logger.info("groq_stream_usage_unsupported, retrying without stream_options")
            return await self._client.chat.completions.create(**kwargs)
        except TypeError as exc:
            # SDKs that predate the parameter (groq 0.13.x) raise TypeError
            # before any request is made, so it never reaches APIStatusError.
            if "stream_options" not in str(exc):
                raise
            logger.info("groq_sdk_lacks_stream_options, retrying without it")
            return await self._client.chat.completions.create(**kwargs)

    async def stream(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> AsyncIterator[StreamDelta]:
        try:
            stream = await self._create_stream(
                messages, model=model, temperature=temperature, max_tokens=max_tokens
            )
            async for chunk in stream:
                if not chunk.choices:
                    continue
                choice = chunk.choices[0]
                delta = choice.delta.content if choice.delta else None
                usage = None
                if getattr(chunk, "usage", None):
                    usage = Usage(
                        prompt_tokens=chunk.usage.prompt_tokens or 0,
                        completion_tokens=chunk.usage.completion_tokens or 0,
                        total_tokens=chunk.usage.total_tokens or 0,
                    )
                if delta or choice.finish_reason or usage:
                    yield StreamDelta(
                        text=delta or "",
                        finish_reason=choice.finish_reason,
                        usage=usage,
                    )
        except groq.APITimeoutError as exc:
            logger.warning("groq_stream_timeout model=%s", model)
            raise ProviderTimeoutError() from exc
        except groq.AuthenticationError as exc:
            logger.error("groq_stream_auth_failed: check GROQ_API_KEY")
            raise ProviderError("The AI provider rejected our credentials.") from exc
        except groq.APIStatusError as exc:
            if exc.status_code == 413:
                logger.warning("groq_stream_request_too_large model=%s", model)
                raise PayloadTooLargeError(
                    "This conversation is too long for the current model limit. "
                    "Start a new chat or shorten your message."
                ) from exc
            logger.exception("groq_stream_api_error model=%s", model)
            raise ProviderError() from exc
        except groq.APIError as exc:
            logger.exception("groq_stream_api_error model=%s", model)
            raise ProviderError() from exc
        except Exception as exc:
            logger.exception("groq_stream_unexpected_error model=%s", model)
            raise ProviderError() from exc

    async def aclose(self) -> None:
        await self._client.close()
