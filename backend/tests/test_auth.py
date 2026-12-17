"""Registration, login, token lifecycle, verification and password reset."""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import select

from app.core.security import create_access_token, hash_opaque_token
from app.models.user import RefreshToken, User, VerificationToken
from tests.helpers import VALID_PASSWORD, auth_header, login, register, unique_email

GENERIC_LOGIN_ERROR = "Incorrect email or password."


# --- registration ---------------------------------------------------------
def test_register_creates_account_and_sends_verification(client, email_sender):
    email = unique_email()
    response = register(client, email=email)
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == email
    assert body["is_verified"] is False
    assert "password" not in body
    assert "hashed_password" not in body
    assert len(email_sender.messages) == 1
    assert email_sender.messages[0].to == email


def test_register_never_returns_the_password(client):
    body = register(client, email=unique_email()).json()
    assert VALID_PASSWORD not in str(body)


def test_register_rejects_duplicate_email(client):
    email = unique_email()
    assert register(client, email=email).status_code == 201
    duplicate = register(client, email=email)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "conflict"


def test_register_normalises_email_case(client):
    email = unique_email()
    assert register(client, email=email.upper()).status_code == 201
    assert register(client, email=email.lower()).status_code == 409


def test_register_rejects_invalid_email(client):
    response = client.post(
        "/api/v1/auth/register", json={"email": "not-an-email", "password": VALID_PASSWORD}
    )
    assert response.status_code == 422


def test_register_rejects_short_password(client):
    response = register(client, email=unique_email(), password="short")
    assert response.status_code == 422


def test_register_rejects_all_digit_password(client):
    response = register(client, email=unique_email(), password="1234567890123")
    assert response.status_code == 422


def test_register_rejects_common_password(client):
    response = register(client, email=unique_email(), password="password123")
    assert response.status_code == 422


async def test_password_is_stored_hashed(client, db_session):
    email = unique_email()
    assert register(client, email=email).status_code == 201
    result = await db_session.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    assert user.hashed_password != VALID_PASSWORD
    assert user.hashed_password.startswith("$argon2id$")


# --- login ----------------------------------------------------------------
def test_login_returns_tokens_and_user(client):
    email = unique_email()
    register(client, email=email)
    response = login(client, email=email)
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"] and body["refresh_token"]
    assert body["expires_in"] > 0
    assert body["user"]["email"] == email


def test_login_wrong_password_is_generic(client):
    email = unique_email()
    register(client, email=email)
    response = login(client, email=email, password="Wrong-Password-123")
    assert response.status_code == 401
    assert response.json()["error"]["message"] == GENERIC_LOGIN_ERROR


def test_login_unknown_email_is_indistinguishable(client):
    """No user enumeration: identical status and message for unknown addresses."""
    email = unique_email()
    register(client, email=email)
    wrong_password = login(client, email=email, password="Wrong-Password-123")
    unknown_user = login(client, email=unique_email(), password="Wrong-Password-123")

    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.json()["error"]["message"] == unknown_user.json()["error"]["message"]


async def test_login_updates_last_login(client, db_session):
    email = unique_email()
    register(client, email=email)
    assert login(client, email=email).status_code == 200

    result = await db_session.execute(select(User).where(User.email == email))
    assert result.scalar_one().last_login_at is not None


# --- current user ---------------------------------------------------------
def test_me_requires_auth(client):
    assert client.get("/api/v1/auth/me").status_code == 401


def test_me_returns_current_user(client, auth):
    response = client.get("/api/v1/auth/me", headers=auth_header(auth["access"]))
    assert response.status_code == 200
    assert response.json()["email"] == auth["email"]


def test_update_profile(client, auth):
    response = client.patch(
        "/api/v1/auth/me",
        json={"full_name": "Ada Lovelace"},
        headers=auth_header(auth["access"]),
    )
    assert response.status_code == 200
    assert response.json()["full_name"] == "Ada Lovelace"


# --- token lifecycle ------------------------------------------------------
def test_refresh_rotates_and_invalidates_previous_token(client, auth):
    first = client.post("/api/v1/auth/refresh", json={"refresh_token": auth["refresh"]})
    assert first.status_code == 200
    new_refresh = first.json()["refresh_token"]
    assert new_refresh != auth["refresh"]

    # Replaying the consumed token is treated as compromise: 401.
    replay = client.post("/api/v1/auth/refresh", json={"refresh_token": auth["refresh"]})
    assert replay.status_code == 401


def test_refresh_reuse_revokes_the_whole_session_family(client, auth):
    rotated = client.post("/api/v1/auth/refresh", json={"refresh_token": auth["refresh"]})
    new_refresh = rotated.json()["refresh_token"]

    # Replay the old token -> triggers reuse detection.
    assert (
        client.post("/api/v1/auth/refresh", json={"refresh_token": auth["refresh"]}).status_code
        == 401
    )

    # The token issued by the rotation is now revoked too.
    assert (
        client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh}).status_code == 401
    )


def test_logout_revokes_refresh_token(client, auth):
    assert (
        client.post("/api/v1/auth/logout", json={"refresh_token": auth["refresh"]}).status_code
        == 200
    )
    assert (
        client.post("/api/v1/auth/refresh", json={"refresh_token": auth["refresh"]}).status_code
        == 401
    )


def test_logout_is_idempotent_for_garbage_tokens(client):
    assert (
        client.post("/api/v1/auth/logout", json={"refresh_token": "garbage-token"}).status_code
        == 200
    )


def test_access_token_cannot_be_used_as_refresh(client, auth):
    response = client.post("/api/v1/auth/refresh", json={"refresh_token": auth["access"]})
    assert response.status_code == 401


def test_refresh_token_cannot_be_used_as_access(client, auth):
    response = client.get("/api/v1/auth/me", headers=auth_header(auth["refresh"]))
    assert response.status_code == 401


def test_tampered_token_rejected(client, auth):
    tampered = auth["access"][:-4] + "aaaa"
    response = client.get("/api/v1/auth/me", headers=auth_header(tampered))
    assert response.status_code == 401


def test_expired_access_token_rejected(client, auth):
    short, _ = create_access_token(uuid.UUID(auth["user"]["id"]), expires_in=timedelta(seconds=-1))
    response = client.get("/api/v1/auth/me", headers=auth_header(short))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


async def test_refresh_tokens_are_tracked_not_stored_raw(client, auth, db_session):
    result = await db_session.execute(select(RefreshToken))
    rows = result.scalars().all()
    assert len(rows) >= 1
    assert all(row.jti != auth["refresh"] for row in rows)


# --- email verification ---------------------------------------------------
def test_email_verification_flow(client, email_sender):
    email = unique_email()
    register(client, email=email)
    token = email_sender.last_token()

    response = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert response.status_code == 200

    tokens = login(client, email=email).json()
    me = client.get("/api/v1/auth/me", headers=auth_header(tokens["access_token"]))
    assert me.json()["is_verified"] is True


def test_verification_token_is_single_use(client, email_sender):
    register(client, email=unique_email())
    token = email_sender.last_token()
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 400


def test_verification_rejects_unknown_token(client):
    response = client.post("/api/v1/auth/verify-email", json={"token": "x" * 40})
    assert response.status_code == 400


async def test_verification_token_stored_hashed(client, email_sender, db_session):
    register(client, email=unique_email())
    raw = email_sender.last_token()
    result = await db_session.execute(select(VerificationToken))
    row = result.scalars().first()
    assert row.token_hash == hash_opaque_token(raw)
    assert row.token_hash != raw


def test_resend_verification_is_silent_for_unknown_email(client, email_sender):
    before = len(email_sender.messages)
    response = client.post("/api/v1/auth/resend-verification", json={"email": unique_email()})
    assert response.status_code == 200
    assert len(email_sender.messages) == before


# --- password reset -------------------------------------------------------
def test_forgot_password_is_silent_for_unknown_email(client, email_sender):
    before = len(email_sender.messages)
    response = client.post("/api/v1/auth/forgot-password", json={"email": unique_email()})
    assert response.status_code == 202
    assert len(email_sender.messages) == before


def test_password_reset_flow(client, email_sender):
    email = unique_email()
    register(client, email=email)
    email_sender.messages.clear()

    assert client.post("/api/v1/auth/forgot-password", json={"email": email}).status_code == 202
    token = email_sender.last_token()

    new_password = "Brand-New-Passphrase-99"
    response = client.post(
        "/api/v1/auth/reset-password", json={"token": token, "new_password": new_password}
    )
    assert response.status_code == 200

    assert login(client, email=email, password=new_password).status_code == 200
    assert login(client, email=email, password=VALID_PASSWORD).status_code == 401


def test_password_reset_revokes_existing_sessions(client, email_sender, auth):
    email_sender.messages.clear()
    client.post("/api/v1/auth/forgot-password", json={"email": auth["email"]})
    token = email_sender.last_token()

    client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "Another-Passphrase-77"},
    )

    # The session issued before the reset must no longer work.
    assert (
        client.post("/api/v1/auth/refresh", json={"refresh_token": auth["refresh"]}).status_code
        == 401
    )


def test_reset_token_is_single_use(client, email_sender):
    email = unique_email()
    register(client, email=email)
    email_sender.messages.clear()
    client.post("/api/v1/auth/forgot-password", json={"email": email})
    token = email_sender.last_token()

    payload = {"token": token, "new_password": "First-Reset-Pass-11"}
    assert client.post("/api/v1/auth/reset-password", json=payload).status_code == 200
    second = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "Second-Reset-Pass-22"},
    )
    assert second.status_code == 400


def test_requesting_a_new_reset_link_invalidates_the_old_one(client, email_sender):
    email = unique_email()
    register(client, email=email)
    email_sender.messages.clear()

    client.post("/api/v1/auth/forgot-password", json={"email": email})
    first_token = email_sender.last_token()
    client.post("/api/v1/auth/forgot-password", json={"email": email})
    second_token = email_sender.last_token()

    assert first_token != second_token
    stale = client.post(
        "/api/v1/auth/reset-password",
        json={"token": first_token, "new_password": "Stale-Token-Pass-33"},
    )
    assert stale.status_code == 400


# --- change password ------------------------------------------------------
def test_change_password(client, auth):
    new_password = "Changed-Passphrase-55"
    response = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": auth["password"], "new_password": new_password},
        headers=auth_header(auth["access"]),
    )
    assert response.status_code == 200
    assert login(client, email=auth["email"], password=new_password).status_code == 200


def test_change_password_requires_correct_current(client, auth):
    response = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "Wrong-Current-123", "new_password": "Whatever-Pass-88"},
        headers=auth_header(auth["access"]),
    )
    assert response.status_code == 400


def test_change_password_revokes_other_sessions(client, auth):
    client.post(
        "/api/v1/auth/change-password",
        json={"current_password": auth["password"], "new_password": "Changed-Pass-6644"},
        headers=auth_header(auth["access"]),
    )
    assert (
        client.post("/api/v1/auth/refresh", json={"refresh_token": auth["refresh"]}).status_code
        == 401
    )
