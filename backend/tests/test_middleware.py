"""Request correlation, security headers and body-size enforcement."""

from __future__ import annotations


def test_request_id_is_generated(client):
    response = client.get("/healthz")
    assert response.headers.get("X-Request-ID")


def test_client_supplied_request_id_is_echoed(client):
    response = client.get("/healthz", headers={"X-Request-ID": "abc123"})
    assert response.headers["X-Request-ID"] == "abc123"


def test_absurdly_long_request_id_is_replaced(client):
    response = client.get("/healthz", headers={"X-Request-ID": "z" * 500})
    assert response.headers["X-Request-ID"] != "z" * 500


def test_security_headers_present(client):
    headers = client.get("/healthz").headers
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["Referrer-Policy"] == "strict-origin-when-cross-origin"


def test_oversized_body_rejected_with_413(client):
    payload = '{"message":"' + "a" * 3_000_000 + '"}'
    response = client.post(
        "/api/v1/chat", content=payload, headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"
