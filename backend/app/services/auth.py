"""Registration, login, token lifecycle, email verification, password reset."""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import BadRequestError, ConflictError, UnauthorizedError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_opaque_token,
    hash_opaque_token,
    hash_password,
    password_needs_rehash,
    user_id_from_payload,
    verify_dummy_password,
    verify_password,
)
from app.core.timeutils import is_expired, utcnow
from app.models.enums import VerificationPurpose
from app.models.user import RefreshToken, User, VerificationToken
from app.schemas.auth import TokenPair, UserOut
from app.services.email import send_password_reset_email, send_verification_email

logger = logging.getLogger(__name__)


class AuthService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    # --- lookups ---------------------------------------------------------
    async def get_user_by_email(self, email: str) -> User | None:
        result = await self.db.execute(select(User).where(User.email == email.lower().strip()))
        return result.scalar_one_or_none()

    async def get_user(self, user_id: uuid.UUID) -> User | None:
        return await self.db.get(User, user_id)

    # --- registration ----------------------------------------------------
    async def register(self, *, email: str, password: str, full_name: str) -> User:
        normalized = email.lower().strip()
        if await self.get_user_by_email(normalized) is not None:
            raise ConflictError("An account with that email already exists.")

        user = User(
            email=normalized,
            hashed_password=hash_password(password),
            full_name=full_name.strip(),
        )
        self.db.add(user)
        try:
            await self.db.commit()
        except IntegrityError as exc:
            # Lost a race with a concurrent registration for the same email.
            await self.db.rollback()
            raise ConflictError("An account with that email already exists.") from exc
        await self.db.refresh(user)

        raw_token = await self._issue_verification(user, VerificationPurpose.EMAIL_VERIFICATION)
        try:
            await send_verification_email(user.email, raw_token)
        except Exception:
            # A failed send must not fail the signup; the user can request
            # another link.
            logger.exception("verification_email_failed user_id=%s", user.id)
        return user

    # --- login -----------------------------------------------------------
    async def authenticate(self, *, email: str, password: str) -> User:
        user = await self.get_user_by_email(email)

        if user is None:
            # Same CPU cost as a real check so timing does not reveal whether
            # the address is registered.
            verify_dummy_password(password)
            raise UnauthorizedError("Incorrect email or password.")

        if not verify_password(password, user.hashed_password):
            raise UnauthorizedError("Incorrect email or password.")

        if not user.is_active:
            raise UnauthorizedError("This account has been deactivated.")

        if password_needs_rehash(user.hashed_password):
            user.hashed_password = hash_password(password)

        user.last_login_at = utcnow()
        await self.db.commit()
        await self.db.refresh(user)
        return user

    # --- tokens ----------------------------------------------------------
    async def issue_token_pair(self, user: User, *, user_agent: str | None = None) -> TokenPair:
        settings = get_settings()
        access_token, _ = create_access_token(user.id)
        refresh_token, jti, expires_at = create_refresh_token(user.id)

        self.db.add(
            RefreshToken(
                user_id=user.id,
                jti=jti,
                expires_at=expires_at,
                user_agent=(user_agent or "")[:255] or None,
            )
        )
        await self.db.commit()

        return TokenPair(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=settings.ACCESS_TOKEN_TTL_MINUTES * 60,
            user=UserOut.model_validate(user),
        )

    async def rotate_refresh_token(
        self, raw_token: str, *, user_agent: str | None = None
    ) -> TokenPair:
        payload = decode_token(raw_token, expected_type="refresh")
        user_id = user_id_from_payload(payload)
        jti = payload.get("jti")
        if not jti:
            raise UnauthorizedError("Invalid refresh token.")

        result = await self.db.execute(select(RefreshToken).where(RefreshToken.jti == jti))
        stored = result.scalar_one_or_none()

        if stored is None:
            raise UnauthorizedError("Invalid refresh token.")

        if stored.revoked_at is not None:
            # Replay of an already-rotated token: treat as compromise and
            # invalidate every session for this user.
            logger.warning("refresh_token_reuse_detected user_id=%s jti=%s", user_id, jti)
            await self._revoke_all_for_user(user_id)
            raise UnauthorizedError("This session is no longer valid. Please sign in again.")

        if is_expired(stored.expires_at):
            raise UnauthorizedError("Your session has expired. Please sign in again.")

        user = await self.get_user(user_id)
        if user is None or not user.is_active:
            raise UnauthorizedError("This account is no longer available.")

        access_token, _ = create_access_token(user.id)
        new_refresh, new_jti, new_expires = create_refresh_token(user.id)

        stored.revoked_at = utcnow()
        stored.replaced_by_jti = new_jti
        self.db.add(
            RefreshToken(
                user_id=user.id,
                jti=new_jti,
                expires_at=new_expires,
                user_agent=(user_agent or "")[:255] or None,
            )
        )
        await self.db.commit()

        settings = get_settings()
        return TokenPair(
            access_token=access_token,
            refresh_token=new_refresh,
            expires_in=settings.ACCESS_TOKEN_TTL_MINUTES * 60,
            user=UserOut.model_validate(user),
        )

    async def revoke_refresh_token(self, raw_token: str) -> None:
        """Idempotent logout: never reveals whether the token was valid."""
        try:
            payload = decode_token(raw_token, expected_type="refresh")
        except UnauthorizedError:
            return
        jti = payload.get("jti")
        if not jti:
            return
        await self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.jti == jti, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )
        await self.db.commit()

    async def _revoke_all_for_user(self, user_id: uuid.UUID) -> None:
        await self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )
        await self.db.commit()

    # --- email verification ---------------------------------------------
    async def _issue_verification(self, user: User, purpose: VerificationPurpose) -> str:
        settings = get_settings()
        raw, hashed = generate_opaque_token()
        ttl = (
            timedelta(hours=settings.EMAIL_VERIFICATION_TTL_HOURS)
            if purpose == VerificationPurpose.EMAIL_VERIFICATION
            else timedelta(minutes=settings.PASSWORD_RESET_TTL_MINUTES)
        )

        # Only the newest link for a purpose should work.
        await self.db.execute(
            update(VerificationToken)
            .where(
                VerificationToken.user_id == user.id,
                VerificationToken.purpose == purpose,
                VerificationToken.used_at.is_(None),
            )
            .values(used_at=utcnow())
        )
        self.db.add(
            VerificationToken(
                user_id=user.id,
                token_hash=hashed,
                purpose=purpose,
                expires_at=utcnow() + ttl,
            )
        )
        await self.db.commit()
        return raw

    async def _consume_verification(self, raw: str, purpose: VerificationPurpose) -> User:
        hashed = hash_opaque_token(raw)
        result = await self.db.execute(
            select(VerificationToken).where(
                VerificationToken.token_hash == hashed,
                VerificationToken.purpose == purpose,
            )
        )
        token = result.scalar_one_or_none()

        if token is None or not token.is_usable or is_expired(token.expires_at):
            raise BadRequestError("This link is invalid or has expired.")

        user = await self.get_user(token.user_id)
        if user is None:
            raise BadRequestError("This link is invalid or has expired.")

        token.used_at = utcnow()
        return user

    async def verify_email(self, raw_token: str) -> User:
        user = await self._consume_verification(raw_token, VerificationPurpose.EMAIL_VERIFICATION)
        user.is_verified = True
        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def resend_verification(self, email: str) -> None:
        """Always silent: never reveals whether an account exists."""
        user = await self.get_user_by_email(email)
        if user is None or user.is_verified:
            return
        raw = await self._issue_verification(user, VerificationPurpose.EMAIL_VERIFICATION)
        await send_verification_email(user.email, raw)

    # --- password reset ---------------------------------------------------
    async def request_password_reset(self, email: str) -> None:
        """Always silent, so the endpoint cannot be used to enumerate accounts."""
        user = await self.get_user_by_email(email)
        if user is None or not user.is_active:
            return
        raw = await self._issue_verification(user, VerificationPurpose.PASSWORD_RESET)
        await send_password_reset_email(user.email, raw)

    async def reset_password(self, raw_token: str, new_password: str) -> User:
        user = await self._consume_verification(raw_token, VerificationPurpose.PASSWORD_RESET)
        user.hashed_password = hash_password(new_password)
        # A password reset must invalidate every existing session.
        await self._revoke_all_for_user(user.id)
        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def change_password(
        self, user: User, *, current_password: str, new_password: str
    ) -> None:
        if not verify_password(current_password, user.hashed_password):
            raise BadRequestError("Your current password is incorrect.")
        user.hashed_password = hash_password(new_password)
        await self._revoke_all_for_user(user.id)
        await self.db.commit()

    async def update_profile(self, user: User, *, full_name: str) -> User:
        user.full_name = full_name.strip()
        await self.db.commit()
        await self.db.refresh(user)
        return user
