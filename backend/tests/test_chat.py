"""Chat endpoint behaviour with a working (faked) provider."""

from __future__ import annotations

from tests.helpers import auth_header


def test_chat_requires_authentication(client):
    """Regression: /chat used to be a public, unmetered LLM proxy."""
    response = client.post("/api/v1/chat", json={"message": "hello"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_chat_rejects_invalid_token(client):
    response = client.post(
        "/api/v1/chat", json={"message": "hello"}, headers=auth_header("not-a-token")
    )
    assert response.status_code == 401


def test_chat_returns_reply_and_usage(client, auth, fake_provider):
    response = client.post(
        "/api/v1/chat",
        json={"message": "Explain decorators"},
        headers=auth_header(auth["access"]),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["reply"] == "Hello from the fake provider."
    assert body["usage"]["total_tokens"] == 30
    assert body["truncated"] is False
    messages = fake_provider.calls[0]
    assert messages[0].role == "system"
    assert "CodePilot AI" in messages[0].content
    assert messages[-1].role == "user"
    assert messages[-1].content == "Explain decorators"


def test_truncation_is_reported(client, auth, fake_provider):
    fake_provider.finish_reason = "length"
    body = client.post(
        "/api/v1/chat", json={"message": "long task"}, headers=auth_header(auth["access"])
    ).json()
    assert body["truncated"] is True
    assert body["finish_reason"] == "length"


def test_unknown_model_rejected(client, auth, fake_provider):
    fake_provider.models = ["only-this-model"]
    response = client.post(
        "/api/v1/chat",
        json={"message": "hi", "model": "gpt-4"},
        headers=auth_header(auth["access"]),
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_request"


def test_allowed_model_override_is_used(client, auth, fake_provider):
    fake_provider.models = ["custom-model"]
    response = client.post(
        "/api/v1/chat",
        json={"message": "hi", "model": "custom-model"},
        headers=auth_header(auth["access"]),
    )
    assert response.status_code == 200
    assert response.json()["model"] == "custom-model"


def test_rate_limit_returns_429_with_retry_after(client, auth, fake_provider, settings):
    original = settings.RATE_LIMIT_CHAT_PER_MINUTE
    settings.RATE_LIMIT_CHAT_PER_MINUTE = 2
    headers = auth_header(auth["access"])
    try:
        assert (
            client.post("/api/v1/chat", json={"message": "1"}, headers=headers).status_code == 200
        )
        assert (
            client.post("/api/v1/chat", json={"message": "2"}, headers=headers).status_code == 200
        )
        response = client.post("/api/v1/chat", json={"message": "3"}, headers=headers)
        assert response.status_code == 429
        assert response.json()["error"]["code"] == "rate_limited"
        assert "Retry-After" in response.headers
    finally:
        settings.RATE_LIMIT_CHAT_PER_MINUTE = original
