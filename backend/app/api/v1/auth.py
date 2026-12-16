"""Authentication endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Request, status

from app.api.deps import CurrentUser, DbSession, rate_limit
from app.core.config import get_settings
from app.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    LogoutRequest,
    MessageResponse,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenPair,
    UpdateProfileRequest,
    UserOut,
    VerifyEmailRequest,
)
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])

_GENERIC_RESET_MESSAGE = (
    "If an account exists for that address, a reset link has been sent."
)
_GENERIC_VERIFY_MESSAGE = (
    "If that address needs verification, a new link has been sent."
)


async def _limit_auth(request: Request, scope: str) -> None:
    await rate_limit(request, scope=scope, limit=get_settings().RATE_LIMIT_AUTH_PER_MINUTE)


@router.post(
    "/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create an account",
)
async def register(payload: RegisterRequest, request: Request, db: DbSession) -> UserOut:
    await _limit_auth(request, "auth:register")
    user = await AuthService(db).register(
        email=payload.email, password=payload.password, full_name=payload.full_name
    )
    return UserOut.model_validate(user)


@router.post("/login", response_model=TokenPair, summary="Exchange credentials for tokens")
async def login(payload: LoginRequest, request: Request, db: DbSession) -> TokenPair:
    await _limit_auth(request, "auth:login")
    service = AuthService(db)
    user = await service.authenticate(email=payload.email, password=payload.password)
    return await service.issue_token_pair(user, user_agent=request.headers.get("user-agent"))


@router.post("/refresh", response_model=TokenPair, summary="Rotate a refresh token")
async def refresh(payload: RefreshRequest, request: Request, db: DbSession) -> TokenPair:
    await _limit_auth(request, "auth:refresh")
    return await AuthService(db).rotate_refresh_token(
        payload.refresh_token, user_agent=request.headers.get("user-agent")
    )


@router.post("/logout", response_model=MessageResponse, summary="Revoke a refresh token")
async def logout(payload: LogoutRequest, request: Request, db: DbSession) -> MessageResponse:
    await _limit_auth(request, "auth:logout")
    await AuthService(db).revoke_refresh_token(payload.refresh_token)
    return MessageResponse(message="Signed out.")


@router.get("/me", response_model=UserOut, summary="Current user")
async def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.patch("/me", response_model=UserOut, summary="Update the current user's profile")
async def update_me(payload: UpdateProfileRequest, user: CurrentUser, db: DbSession) -> UserOut:
    updated = await AuthService(db).update_profile(user, full_name=payload.full_name)
    return UserOut.model_validate(updated)


@router.post("/change-password", response_model=MessageResponse, summary="Change password")
async def change_password(
    payload: ChangePasswordRequest, request: Request, user: CurrentUser, db: DbSession
) -> MessageResponse:
    await rate_limit(request, scope="auth:change-password", limit=5)
    await AuthService(db).change_password(
        user, current_password=payload.current_password, new_password=payload.new_password
    )
    return MessageResponse(message="Password changed. Other sessions have been signed out.")


@router.post("/verify-email", response_model=MessageResponse, summary="Confirm an email address")
async def verify_email(payload: VerifyEmailRequest, request: Request, db: DbSession) -> MessageResponse:
    await _limit_auth(request, "auth:verify-email")
    await AuthService(db).verify_email(payload.token)
    return MessageResponse(message="Your email address is verified.")


@router.post(
    "/resend-verification",
    response_model=MessageResponse,
    summary="Resend the verification email",
)
async def resend_verification(
    payload: ForgotPasswordRequest, request: Request, db: DbSession
) -> MessageResponse:
    await _limit_auth(request, "auth:resend-verification")
    await AuthService(db).resend_verification(payload.email)
    return MessageResponse(message=_GENERIC_VERIFY_MESSAGE)


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Request a password reset link",
)
async def forgot_password(
    payload: ForgotPasswordRequest, request: Request, db: DbSession
) -> MessageResponse:
    await _limit_auth(request, "auth:forgot-password")
    await AuthService(db).request_password_reset(payload.email)
    return MessageResponse(message=_GENERIC_RESET_MESSAGE)


@router.post("/reset-password", response_model=MessageResponse, summary="Complete a password reset")
async def reset_password(
    payload: ResetPasswordRequest, request: Request, db: DbSession
) -> MessageResponse:
    await _limit_auth(request, "auth:reset-password")
    await AuthService(db).reset_password(payload.token, payload.new_password)
    return MessageResponse(message="Password reset. Please sign in with your new password.")
