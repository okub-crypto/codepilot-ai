"""Plans, subscription management, billing history and payment webhooks."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Query, Request, Response, status

from app.api.deps import AdminUser, CurrentUser, DbSession
from app.core.errors import NotFoundError
from app.models.enums import SubscriptionStatus
from app.schemas.billing import (
    AdminActivateRequest,
    CheckoutOut,
    CheckoutRequest,
    EntitlementsOut,
    InvoiceOut,
    PlanOut,
    SubscriptionOut,
    UsageLimitsOut,
)
from app.services.billing import service as billing
from app.services.billing.plans import plan_catalogue
from app.services.billing.provider import get_payment_provider

router = APIRouter(prefix="/billing", tags=["billing"])


def _plan_out(plan) -> PlanOut:
    return PlanOut(
        tier=plan.tier,
        name=plan.name,
        description=plan.description,
        price_cents=plan.price_cents,
        currency=plan.currency,
        interval=plan.interval,
        monthly_tokens=plan.monthly_tokens,
        monthly_requests=plan.monthly_requests,
        monthly_executions=plan.monthly_executions,
        max_projects=plan.max_projects,
        max_context_files=plan.max_context_files,
        features=list(plan.features),
    )


@router.get(
    "/plans",
    response_model=list[PlanOut],
    summary="Available plans (public)",
    description="Static pricing information; no account required.",
)
async def list_plans() -> list[PlanOut]:
    return [_plan_out(plan) for plan in plan_catalogue()]


@router.get(
    "/subscription", response_model=EntitlementsOut, summary="Your plan and this month's usage"
)
async def get_subscription(user: CurrentUser, db: DbSession) -> EntitlementsOut:
    ent = await billing.entitlements(db, user)
    return EntitlementsOut(
        plan=_plan_out(ent.plan),
        subscription=SubscriptionOut.model_validate(ent.subscription),
        usage=UsageLimitsOut(
            tokens_used=ent.tokens_used,
            tokens_limit=ent.plan.monthly_tokens,
            tokens_remaining=ent.tokens_remaining,
            requests_used=ent.requests_used,
            requests_limit=ent.plan.monthly_requests,
            requests_remaining=ent.requests_remaining,
            executions_used=ent.executions_used,
            executions_limit=ent.plan.monthly_executions,
            executions_remaining=ent.executions_remaining,
            period_start=ent.period_start,
            quota_exhausted=ent.quota_exhausted,
        ),
    )


@router.post("/checkout", response_model=CheckoutOut, summary="Start a subscription checkout")
async def create_checkout(
    payload: CheckoutRequest, user: CurrentUser, db: DbSession
) -> CheckoutOut:
    session = await billing.start_checkout(db, user, payload.tier)
    return CheckoutOut(url=session.url, provider=session.provider)


@router.post("/cancel", response_model=SubscriptionOut, summary="Cancel at period end")
async def cancel_subscription(user: CurrentUser, db: DbSession) -> SubscriptionOut:
    subscription = await billing.cancel(db, user)
    return SubscriptionOut.model_validate(subscription)


@router.post("/reactivate", response_model=SubscriptionOut, summary="Undo a cancellation")
async def reactivate_subscription(user: CurrentUser, db: DbSession) -> SubscriptionOut:
    subscription = await billing.reactivate(db, user)
    return SubscriptionOut.model_validate(subscription)


@router.get("/invoices", response_model=list[InvoiceOut], summary="Billing history")
async def list_invoices(
    user: CurrentUser, db: DbSession, limit: int = Query(default=50, ge=1, le=200)
) -> list[InvoiceOut]:
    invoices = await billing.list_invoices(db, user, limit=limit)
    return [InvoiceOut.model_validate(invoice) for invoice in invoices]


@router.post(
    "/webhook",
    status_code=status.HTTP_200_OK,
    include_in_schema=True,
    summary="Payment provider webhook (signature verified)",
)
async def payment_webhook(request: Request, db: DbSession) -> Response:
    """No bearer token: the provider authenticates with its signature."""
    provider = get_payment_provider()
    payload = await request.body()
    event = provider.verify_webhook(payload, request.headers.get("stripe-signature"))
    record = await billing.apply_webhook(db, provider=provider.name, event=event)
    return Response(
        content=f'{{"received":true,"status":"{record.status.value}"}}',
        media_type="application/json",
    )


@router.post(
    "/admin/activate",
    response_model=SubscriptionOut,
    summary="Activate a plan manually (admin, offline payment or grant)",
)
async def admin_activate(
    payload: AdminActivateRequest, admin: AdminUser, db: DbSession
) -> SubscriptionOut:
    from sqlalchemy import select

    from app.models.user import User

    result = await db.execute(select(User).where(User.email == payload.email.lower()))
    target = result.scalar_one_or_none()
    if target is None:
        raise NotFoundError("No account with that email.")

    subscription = await billing.set_plan(
        db,
        target,
        payload.tier,
        provider="manual",
        period_end=datetime.now(UTC) + timedelta(days=payload.days),
        status=SubscriptionStatus.ACTIVE,
    )
    return SubscriptionOut.model_validate(subscription)
