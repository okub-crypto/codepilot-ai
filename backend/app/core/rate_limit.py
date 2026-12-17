"""Pluggable rate limiting.

The default store is an in-process sliding window, which is correct for a
single instance and for tests. A multi-instance deployment should swap in a
Redis-backed store implementing the same `RateLimitStore` protocol.
"""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Protocol

from app.core.errors import RateLimitedError

# Keep memory bounded on a long-lived process.
_MAX_TRACKED_KEYS = 20_000


@dataclass(frozen=True, slots=True)
class RateLimitResult:
    allowed: bool
    limit: int
    remaining: int
    retry_after: float


class RateLimitStore(Protocol):
    async def hit(self, key: str, limit: int, window_seconds: int) -> RateLimitResult: ...


class InMemoryRateLimitStore:
    """Sliding-window log. Exact, but memory grows with distinct keys."""

    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def hit(self, key: str, limit: int, window_seconds: int) -> RateLimitResult:
        now = time.monotonic()
        cutoff = now - window_seconds
        async with self._lock:
            events = self._events[key]
            while events and events[0] <= cutoff:
                events.popleft()

            if len(events) >= limit:
                retry_after = max(events[0] + window_seconds - now, 0.0)
                return RateLimitResult(False, limit, 0, retry_after)

            events.append(now)
            self._maybe_sweep(now, window_seconds)
            return RateLimitResult(True, limit, limit - len(events), 0.0)

    def _maybe_sweep(self, now: float, window_seconds: int) -> None:
        if len(self._events) <= _MAX_TRACKED_KEYS:
            return
        cutoff = now - window_seconds
        stale = [k for k, v in self._events.items() if not v or v[-1] <= cutoff]
        for key in stale:
            del self._events[key]

    def reset(self) -> None:
        self._events.clear()


_store: RateLimitStore = InMemoryRateLimitStore()


def get_rate_limit_store() -> RateLimitStore:
    return _store


def set_rate_limit_store(store: RateLimitStore) -> None:
    """Test/deployment hook for swapping the backing store."""
    global _store
    _store = store


async def enforce(key: str, limit: int, *, window_seconds: int = 60, scope: str = "") -> None:
    """Raise RateLimitedError when `key` exceeds `limit` hits per window."""
    if limit <= 0:
        return
    result = await _store.hit(f"{scope}:{key}", limit, window_seconds)
    if not result.allowed:
        raise RateLimitedError(
            details={
                "limit": result.limit,
                "retry_after": round(result.retry_after, 2),
                "scope": scope or "default",
            }
        )
