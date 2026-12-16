"""Health, readiness and metadata endpoints."""

from __future__ import annotations


def test_liveness_is_cheap_and_unauthenticated(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_reports_database(client):
    response = client.get("/api/v1/readyz")
    assert response.status_code == 200
    body = response.json()
    assert body["database"] == "ok"
    assert body["status"] == "ready"


def test_meta_never_leaks_secrets(client):
    response = client.get("/api/v1/meta")
    assert response.status_code == 200
    body = response.json()
    assert "secret" not in str(body).lower()
    assert "api_key" not in str(body).lower()
    assert body["name"] == "CodePilot AI"
    assert isinstance(body["models"], list)


def test_root_advertises_api_prefix(client):
    body = client.get("/").json()
    assert body["api"] == "/api/v1"
