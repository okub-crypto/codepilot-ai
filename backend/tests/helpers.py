"""Helpers shared across API tests."""

from __future__ import annotations

import itertools
import uuid

_counter = itertools.count(1)

VALID_PASSWORD = "Str0ng-Passphrase-42"


def unique_email(prefix: str = "user") -> str:
    return f"{prefix}-{next(_counter)}-{uuid.uuid4().hex[:8]}@example.com"


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def register(
    client,
    *,
    email: str | None = None,
    password: str = VALID_PASSWORD,
    full_name: str = "Test User",
):
    return client.post(
        "/api/v1/auth/register",
        json={"email": email or unique_email(), "password": password, "full_name": full_name},
    )


def login(client, *, email: str, password: str = VALID_PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def register_and_login(client, *, email: str | None = None, password: str = VALID_PASSWORD) -> dict:
    """Returns {"email", "password", "access", "refresh", "user"}."""
    address = email or unique_email()
    assert register(client, email=address, password=password).status_code == 201
    response = login(client, email=address, password=password)
    assert response.status_code == 200, response.text
    body = response.json()
    return {
        "email": address,
        "password": password,
        "access": body["access_token"],
        "refresh": body["refresh_token"],
        "user": body["user"],
    }
