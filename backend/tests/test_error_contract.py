"""Every error must use the same envelope and a truthful status code."""

from __future__ import annotations

from tests.helpers import auth_header


def _assert_envelope(response, code: str) -> None:
    body = response.json()
    assert "error" in body, body
    assert body["error"]["code"] == code
    assert body["error"]["message"]
    assert body["error"]["request_id"]


def test_unknown_route_returns_enveloped_404(client):
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    _assert_envelope(response, "not_found")


def test_validation_error_is_422_with_details(client, auth):
    response = client.post("/api/v1/chat", json={}, headers=auth_header(auth["access"]))
    assert response.status_code == 422
    _assert_envelope(response, "validation_error")
    assert isinstance(response.json()["error"]["details"], list)


def test_blank_message_rejected(client, auth):
    response = client.post(
        "/api/v1/chat", json={"message": "   "}, headers=auth_header(auth["access"])
    )
    assert response.status_code == 422


def test_oversized_message_rejected(client, auth, settings):
    response = client.post(
        "/api/v1/chat",
        json={"message": "x" * (settings.MAX_MESSAGE_CHARS + 1)},
        headers=auth_header(auth["access"]),
    )
    assert response.status_code == 422


def test_missing_provider_key_returns_503_not_200(client, auth):
    """Regression: a provider failure must never be a 200 with an error string."""
    response = client.post(
        "/api/v1/chat", json={"message": "hello"}, headers=auth_header(auth["access"])
    )
    assert response.status_code == 503
    _assert_envelope(response, "provider_not_configured")


def test_provider_failure_returns_502_without_internal_details(client, auth, fake_provider):
    fake_provider.fail_with = "boom"
    response = client.post(
        "/api/v1/chat", json={"message": "hello"}, headers=auth_header(auth["access"])
    )
    assert response.status_code == 502
    body = response.json()
    assert body["error"]["code"] == "provider_error"
    assert "groq" not in body["error"]["message"].lower()
    assert "traceback" not in str(body).lower()


def test_provider_timeout_returns_504(client, auth, fake_provider):
    fake_provider.fail_with = "timeout"
    response = client.post(
        "/api/v1/chat", json={"message": "hello"}, headers=auth_header(auth["access"])
    )
    assert response.status_code == 504
    assert response.json()["error"]["code"] == "provider_timeout"
