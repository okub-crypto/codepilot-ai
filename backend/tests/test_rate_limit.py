"""Unit tests for the sliding-window rate limiter."""

from __future__ import annotations

import pytest

from app.core.errors import RateLimitedError
from app.core.rate_limit import InMemoryRateLimitStore, enforce, set_rate_limit_store


async def test_allows_up_to_limit_then_blocks():
    store = InMemoryRateLimitStore()
    for _ in range(3):
        result = await store.hit("k", limit=3, window_seconds=60)
        assert result.allowed
    blocked = await store.hit("k", limit=3, window_seconds=60)
    assert not blocked.allowed
    assert blocked.remaining == 0
    assert blocked.retry_after > 0


async def test_keys_are_independent():
    store = InMemoryRateLimitStore()
    for _ in range(3):
        await store.hit("a", limit=3, window_seconds=60)
    assert (await store.hit("b", limit=3, window_seconds=60)).allowed


async def test_window_expiry_frees_capacity():
    store = InMemoryRateLimitStore()
    await store.hit("k", limit=1, window_seconds=0)
    # A zero-length window expires immediately.
    assert (await store.hit("k", limit=1, window_seconds=0)).allowed


async def test_enforce_raises_rate_limited_error():
    set_rate_limit_store(InMemoryRateLimitStore())
    await enforce("user:1", 1, scope="test")
    with pytest.raises(RateLimitedError) as exc_info:
        await enforce("user:1", 1, scope="test")
    assert exc_info.value.status_code == 429
    assert exc_info.value.details["retry_after"] >= 0


async def test_zero_limit_means_unlimited():
    await enforce("user:1", 0, scope="test")
    await enforce("user:1", 0, scope="test")
