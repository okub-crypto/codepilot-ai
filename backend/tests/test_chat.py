"""Chat endpoint behaviour with a working (faked) provider."""

from __future__ import annotations


def test_chat_returns_reply_and_usage(client, fake_provider):
    response = client.post("/api/v1/chat", json={"message": "Explain decorators"})
    assert response.status_code == 200
    body = response.json()
    assert body["reply"] == "Hello from the fake provider."
    assert body["usage"]["total_tokens"] == 30
    assert body["truncated"] is False
    assert fake_provider.calls[0][0].content == "Explain decorators"


def test_truncation_is_reported(client, fake_provider):
    fake_provider.finish_reason = "length"
    body = client.post("/api/v1/chat", json={"message": "long task"}).json()
    assert body["truncated"] is True
    assert body["finish_reason"] == "length"


def test_unknown_model_rejected(client, fake_provider):
    fake_provider.models = ["only-this-model"]
    response = client.post("/api/v1/chat", json={"message": "hi", "model": "gpt-4"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_request"


def test_allowed_model_override_is_used(client, fake_provider):
    fake_provider.models = ["custom-model"]
    response = client.post("/api/v1/chat", json={"message": "hi", "model": "custom-model"})
    assert response.status_code == 200
    assert response.json()["model"] == "custom-model"


def test_rate_limit_returns_429_with_retry_after(client, fake_provider, settings):
    original = settings.RATE_LIMIT_CHAT_PER_MINUTE
    settings.RATE_LIMIT_CHAT_PER_MINUTE = 2
    try:
        assert client.post("/api/v1/chat", json={"message": "1"}).status_code == 200
        assert client.post("/api/v1/chat", json={"message": "2"}).status_code == 200
        response = client.post("/api/v1/chat", json={"message": "3"})
        assert response.status_code == 429
        assert response.json()["error"]["code"] == "rate_limited"
        assert "Retry-After" in response.headers
    finally:
        settings.RATE_LIMIT_CHAT_PER_MINUTE = original
