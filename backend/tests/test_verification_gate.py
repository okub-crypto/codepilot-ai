"""Unverified accounts must not reach features that cost provider tokens."""

from __future__ import annotations

import pytest

from app.core.config import get_settings
from tests.helpers import auth_header


@pytest.fixture
def require_verification(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "REQUIRE_EMAIL_VERIFICATION", True)
    return settings


def _unverified_token(client, email="unverified@example.com"):
    client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Str0ng-Passw0rd!", "full_name": "Unverified"},
    )
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "Str0ng-Passw0rd!"}
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def test_default_requires_verification():
    # Guards the secure default: flipping it back would silently reopen the gate.
    from app.core.config import Settings

    assert Settings.model_fields["REQUIRE_EMAIL_VERIFICATION"].default is True


def test_unverified_cannot_create_project(client, require_verification):
    token = _unverified_token(client)
    response = client.post("/api/v1/projects", json={"name": "Sneaky"}, headers=auth_header(token))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


def test_unverified_cannot_upload(client, require_verification, tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path)
    token = _unverified_token(client, "unverified2@example.com")

    response = client.post(
        "/api/v1/projects/00000000-0000-0000-0000-000000000000/files",
        files={"file": ("a.py", b"print(1)", "text/x-python")},
        headers=auth_header(token),
    )
    assert response.status_code == 403


def test_unverified_cannot_chat(client, require_verification):
    token = _unverified_token(client, "unverified3@example.com")
    response = client.post("/api/v1/chat", json={"message": "hello"}, headers=auth_header(token))
    assert response.status_code == 403


def test_unverified_can_still_read_own_account(client, require_verification):
    token = _unverified_token(client, "unverified4@example.com")
    assert client.get("/api/v1/auth/me", headers=auth_header(token)).status_code == 200
