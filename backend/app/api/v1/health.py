"""Liveness, readiness and deployment metadata endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from app.core.config import get_settings
from app.services.billing.provider import get_payment_provider

router = APIRouter(tags=["system"])


@router.get("/healthz", summary="Liveness probe")
async def liveness() -> dict[str, str]:
    """Cheap check that the process is up. Must not touch the database."""
    return {"status": "ok"}


@router.get("/readyz", summary="Readiness probe")
async def readiness(response: Response) -> dict[str, object]:
    """Checks dependencies the service needs before taking traffic."""
    settings = get_settings()
    checks: dict[str, object] = {"api": "ok"}
    healthy = True

    try:
        from app.db.session import check_database

        await check_database()
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "unavailable"
        healthy = False

    # The AI provider is reported but does not fail readiness: the app still
    # serves auth, projects and history when the provider is down.
    checks["llm_provider"] = settings.LLM_PROVIDER
    checks["llm_configured"] = (
        bool(settings.GROQ_API_KEY) if settings.LLM_PROVIDER == "groq" else False
    )

    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    checks["status"] = "ready" if healthy else "not_ready"
    return checks


@router.get("/meta", summary="Public deployment metadata")
async def meta() -> dict[str, object]:
    """Safe-to-expose configuration for the frontend to render its UI."""
    settings = get_settings()
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENV,
        "models": settings.LLM_ALLOWED_MODELS,
        "default_model": settings.LLM_DEFAULT_MODEL,
        "limits": {
            "max_message_chars": settings.MAX_MESSAGE_CHARS,
            "max_upload_bytes": settings.MAX_UPLOAD_BYTES,
            "max_attachments_per_message": settings.MAX_ATTACHMENTS_PER_MESSAGE,
        },
        "features": {
            "streaming": True,
            "sandbox": settings.SANDBOX_ENABLED,
            # Whether checkout can actually complete, not just whether a flag is set.
            "billing": get_payment_provider().is_configured(),
        },
    }
