"""Shared route dependencies."""

from __future__ import annotations

from fastapi import Request

from app.core.config import get_settings
from app.core.rate_limit import enforce as enforce_rate_limit


def client_ip(request: Request) -> str:
    """Best-effort client identity for rate limiting.

    Only trusts `X-Forwarded-For` when a proxy is explicitly configured, because
    the header is trivially spoofable otherwise.
    """
    if getattr(request.app.state, "trust_proxy_headers", False):
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def rate_limit(
    request: Request,
    *,
    scope: str,
    limit: int | None = None,
    window_seconds: int = 60,
) -> None:
    """Apply the configured limit, keyed by user when authenticated."""
    settings = get_settings()
    if not settings.RATE_LIMIT_ENABLED:
        return

    if limit is None:
        limit = settings.RATE_LIMIT_DEFAULT_PER_MINUTE

    user = getattr(request.state, "user", None)
    key = f"user:{user.id}" if user is not None else f"ip:{client_ip(request)}"
    await enforce_rate_limit(key, limit, window_seconds=window_seconds, scope=scope)
