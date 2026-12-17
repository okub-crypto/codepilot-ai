"""Password hashing and JWT issuance/verification.

Passwords use Argon2id. Tokens are signed with HS256 and carry an explicit
`type` claim so an access token can never be replayed as a refresh token.
"""

from __future__ import annotations

import contextlib
import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings
from app.core.errors import UnauthorizedError

TokenType = Literal["access", "refresh"]

# OWASP-recommended Argon2id parameters (~64 MiB, 3 iterations).
_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4, hash_len=32, salt_len=16)

# Verified against this when a login email does not exist, so response timing
# does not reveal whether an account is registered.
_DUMMY_HASH = _hasher.hash("dummy-password-for-constant-time-comparison")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _hasher.verify(hashed, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def verify_dummy_password(password: str) -> None:
    """Burn the same CPU as a real verification, then discard the result."""
    with contextlib.suppress(VerifyMismatchError, VerificationError, InvalidHashError):
        _hasher.verify(_DUMMY_HASH, password)


def password_needs_rehash(hashed: str) -> bool:
    try:
        return _hasher.check_needs_rehash(hashed)
    except InvalidHashError:
        return True


def _now() -> datetime:
    return datetime.now(UTC)


def _encode(claims: dict[str, Any]) -> str:
    settings = get_settings()
    return jwt.encode(
        claims,
        settings.SECRET_KEY.get_secret_value(),
        algorithm=settings.JWT_ALGORITHM,
    )


def create_access_token(
    user_id: uuid.UUID, *, expires_in: timedelta | None = None
) -> tuple[str, datetime]:
    settings = get_settings()
    expires_at = _now() + (expires_in or timedelta(minutes=settings.ACCESS_TOKEN_TTL_MINUTES))
    issued_at = _now()
    token = _encode(
        {
            "sub": str(user_id),
            "type": "access",
            "iss": settings.JWT_ISSUER,
            "iat": int(issued_at.timestamp()),
            "exp": int(expires_at.timestamp()),
            "jti": uuid.uuid4().hex,
        }
    )
    return token, expires_at


def create_refresh_token(
    user_id: uuid.UUID, *, expires_in: timedelta | None = None
) -> tuple[str, str, datetime]:
    """Returns (token, jti, expires_at). The jti is persisted for revocation."""
    settings = get_settings()
    expires_at = _now() + (expires_in or timedelta(days=settings.REFRESH_TOKEN_TTL_DAYS))
    issued_at = _now()
    jti = uuid.uuid4().hex
    token = _encode(
        {
            "sub": str(user_id),
            "type": "refresh",
            "iss": settings.JWT_ISSUER,
            "iat": int(issued_at.timestamp()),
            "exp": int(expires_at.timestamp()),
            "jti": jti,
        }
    )
    return token, jti, expires_at


def decode_token(token: str, *, expected_type: TokenType) -> dict[str, Any]:
    """Verify signature/expiry/issuer and that the token is the expected type."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY.get_secret_value(),
            algorithms=[settings.JWT_ALGORITHM],
            issuer=settings.JWT_ISSUER,
            options={"require": ["exp", "iat", "sub", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Your session has expired. Please sign in again.") from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError("Invalid authentication token.") from exc

    if payload.get("type") != expected_type:
        raise UnauthorizedError("Invalid authentication token.")
    return payload


def user_id_from_payload(payload: dict[str, Any]) -> uuid.UUID:
    try:
        return uuid.UUID(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise UnauthorizedError("Invalid authentication token.") from exc


def generate_opaque_token() -> tuple[str, str]:
    """Returns (raw_token, sha256_hex). Only the hash is stored."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_opaque_token(raw)


def hash_opaque_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
