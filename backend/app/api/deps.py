"""Shared route dependencies: identity, authorization and rate limiting."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ForbiddenError, NotFoundError, UnauthorizedError
from app.core.logging import user_id_var
from app.core.rate_limit import enforce as enforce_rate_limit
from app.core.security import decode_token, user_id_from_payload
from app.db.session import get_db
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False, description="JWT access token")

DbSession = Annotated[AsyncSession, Depends(get_db)]


def client_ip(request: Request) -> str:
    """Best-effort client identity for rate limiting.

    Only trusts `X-Forwarded-For` when a trusted proxy is explicitly configured,
    because the header is trivially spoofable otherwise.
    """
    if getattr(request.app.state, "trust_proxy_headers", False):
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def rate_limit(
    request: Request,
    *,
    scope: str,
    limit: int | None = None,
    window_seconds: int = 60,
) -> None:
    """Apply the configured limit, keyed by user when authenticated."""
    settings = get_settings()
    if not settings.RATE_LIMIT_ENABLED:
        return

    if limit is None:
        limit = settings.RATE_LIMIT_DEFAULT_PER_MINUTE

    user = getattr(request.state, "user", None)
    key = f"user:{user.id}" if user is not None else f"ip:{client_ip(request)}"
    await enforce_rate_limit(key, limit, window_seconds=window_seconds, scope=scope)


async def get_current_user(
    request: Request,
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
) -> User:
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError("Authentication required.")

    payload = decode_token(credentials.credentials, expected_type="access")
    user_id = user_id_from_payload(payload)
    user = await db.get(User, user_id)

    if user is None or not user.is_active:
        raise UnauthorizedError("Authentication required.")

    # Expose identity to the rate limiter and the logging context.
    request.state.user = user
    user_id_var.set(str(user.id))
    return user


async def get_current_verified_user(
    user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Use on AI endpoints when the deployment requires a verified email."""
    settings = get_settings()
    if settings.REQUIRE_EMAIL_VERIFICATION and not user.is_verified:
        raise ForbiddenError("Please verify your email address to use the AI assistant.")
    return user


async def get_admin_user(user: Annotated[User, Depends(get_current_user)]) -> User:
    if not user.is_admin:
        raise ForbiddenError("Administrator access required.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
VerifiedUser = Annotated[User, Depends(get_current_verified_user)]
AdminUser = Annotated[User, Depends(get_admin_user)]


def ensure_owner(resource_owner_id: uuid.UUID, user: User) -> None:
    """Ownership check.

    Deliberately raises 404 rather than 403 for another user's resource so the
    API cannot be used to probe which IDs exist.
    """
    if resource_owner_id != user.id and not user.is_admin:
        raise NotFoundError()
