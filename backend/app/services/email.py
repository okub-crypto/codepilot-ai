"""Outbound email.

`console` prints messages to the log, which is all a developer needs to click a
verification link. `smtp` sends for real. Both implement the same interface so
swapping them is a config change.
"""

from __future__ import annotations

import asyncio
import logging
import smtplib
from email.message import EmailMessage
from typing import Protocol

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class EmailSender(Protocol):
    async def send(self, *, to: str, subject: str, body: str) -> None: ...


class ConsoleEmailSender:
    async def send(self, *, to: str, subject: str, body: str) -> None:
        logger.info("EMAIL to=%s subject=%s\n%s", to, subject, body)


class SmtpEmailSender:
    def __init__(self) -> None:
        settings = get_settings()
        self._host = settings.SMTP_HOST
        self._port = settings.SMTP_PORT
        self._user = settings.SMTP_USER
        self._password = (
            settings.SMTP_PASSWORD.get_secret_value() if settings.SMTP_PASSWORD else None
        )
        self._from = settings.SMTP_FROM

    def _send_sync(self, message: EmailMessage) -> None:
        with smtplib.SMTP(self._host, self._port, timeout=20) as smtp:
            smtp.starttls()
            if self._user and self._password:
                smtp.login(self._user, self._password)
            smtp.send_message(message)

    async def send(self, *, to: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"] = self._from
        message["To"] = to
        message["Subject"] = subject
        message.set_content(body)
        # smtplib is blocking; keep it off the event loop.
        await asyncio.to_thread(self._send_sync, message)


_sender: EmailSender | None = None


def get_email_sender() -> EmailSender:
    global _sender
    if _sender is None:
        settings = get_settings()
        _sender = SmtpEmailSender() if settings.EMAIL_BACKEND == "smtp" else ConsoleEmailSender()
    return _sender


def set_email_sender(sender: EmailSender | None) -> None:
    """Test hook."""
    global _sender
    _sender = sender


def build_frontend_link(path: str, token: str) -> str:
    settings = get_settings()
    return f"{settings.FRONTEND_URL.rstrip('/')}{path}?token={token}"


async def send_verification_email(to: str, token: str) -> None:
    link = build_frontend_link("/verify-email", token)
    await get_email_sender().send(
        to=to,
        subject="Verify your CodePilot AI email",
        body=(
            "Welcome to CodePilot AI.\n\n"
            f"Confirm your email address to activate your account:\n{link}\n\n"
            "If you did not create this account, you can ignore this message."
        ),
    )


async def send_password_reset_email(to: str, token: str) -> None:
    link = build_frontend_link("/reset-password", token)
    await get_email_sender().send(
        to=to,
        subject="Reset your CodePilot AI password",
        body=(
            "We received a request to reset your CodePilot AI password.\n\n"
            f"Choose a new password here:\n{link}\n\n"
            "This link expires shortly. If you did not request it, no action is needed."
        ),
    )
