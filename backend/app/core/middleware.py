"""ASGI middleware: request correlation, access logging, body limits, headers."""

from __future__ import annotations

import logging
import time
import uuid

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import PayloadTooLargeError
from app.core.logging import request_id_var, user_id_var

logger = logging.getLogger("app.access")

_REQUEST_ID_HEADER = "X-Request-ID"


class RequestContextMiddleware:
    """Assigns a request id, logs one access line, and sets security headers."""

    def __init__(self, app: ASGIApp, *, secure_headers: bool = True) -> None:
        self.app = app
        self.secure_headers = secure_headers

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = Headers(scope=scope).get(_REQUEST_ID_HEADER)
        # Only trust an inbound id if it looks like one; never echo arbitrary input.
        request_id = incoming if incoming and len(incoming) <= 64 else uuid.uuid4().hex
        scope.setdefault("state", {})
        scope["state"]["request_id"] = request_id
        token = request_id_var.set(request_id)
        user_token = user_id_var.set(None)
        started = time.perf_counter()

        response_status: dict[str, int] = {}

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                response_status["code"] = message["status"]
                headers = MutableHeaders(scope=message)
                headers[_REQUEST_ID_HEADER] = request_id
                if self.secure_headers:
                    headers.setdefault("X-Content-Type-Options", "nosniff")
                    headers.setdefault("X-Frame-Options", "DENY")
                    headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
                    headers.setdefault(
                        "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
                    )
                    headers.setdefault("Cross-Origin-Resource-Policy", "same-site")
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            logger.info(
                "request method=%s path=%s status=%s duration_ms=%s",
                scope.get("method"),
                scope.get("path"),
                response_status.get("code", "-"),
                duration_ms,
            )
            request_id_var.reset(token)
            user_id_var.reset(user_token)


class BodySizeLimitMiddleware:
    """Rejects oversized request bodies.

    Checks `Content-Length` first (cheap) and also counts streamed bytes so a
    chunked request cannot bypass the limit.
    """

    def __init__(self, app: ASGIApp, *, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        declared = Headers(scope=scope).get("content-length")
        if declared is not None:
            try:
                if int(declared) > self.max_bytes:
                    await self._reject(scope, receive, send)
                    return
            except ValueError:
                pass

        received = 0
        too_large = False

        async def receive_wrapper() -> Message:
            nonlocal received, too_large
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    too_large = True
                    # Stop feeding the app; it will fail to parse a truncated body,
                    # which the outer handler converts into a 413 below.
                    return {"type": "http.disconnect"}
            return message

        async def send_wrapper(message: Message) -> None:
            if too_large and message["type"] == "http.response.start":
                message["status"] = 413
            await send(message)

        try:
            await self.app(scope, receive_wrapper, send_wrapper)
        except PayloadTooLargeError:
            await self._reject(scope, receive, send)

    async def _reject(self, scope: Scope, receive: Receive, send: Send) -> None:
        request_id = scope.get("state", {}).get("request_id")
        response = JSONResponse(
            status_code=413,
            content={
                "error": {
                    "code": "payload_too_large",
                    "message": f"Request body exceeds the {self.max_bytes} byte limit.",
                    "details": None,
                    "request_id": request_id,
                }
            },
        )
        await response(scope, receive, send)

