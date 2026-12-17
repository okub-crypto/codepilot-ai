"""Subscription lifecycle, entitlements and quota enforcement.

Quotas are enforced against usage already recorded for the current calendar
month (UTC). Checking *before* a request means a user can slightly overshoot on
their final request rather than being blocked mid-stream; the overshoot is
bounded by one request, which is the normal trade-off for metered APIs.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import BadRequestError, QuotaExceededError
from app.models.billing import BillingEvent, Invoice, Subscription
from app.models.enums import (
    BillingEventStatus,
    InvoiceStatus,
    PlanTier,
    SubscriptionStatus,
    UsageKind,
)
from app.models.project import Project
from app.models.usage import UsageRecord
from app.models.user import User
from app.services.billing.plans import Plan, get_plan
from app.services.billing.provider import CheckoutSession, get_payment_provider

ACTIVE_STATUSES = (SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIALING)


def month_start(now: datetime | None = None) -> datetime:
    current = now or datetime.now(UTC)
    return current.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


@dataclass(slots=True)
class Entitlements:
    plan: Plan
    subscription: Subscription
    tokens_used: int
    requests_used: int
    executions_used: int
    period_start: datetime

    @property
    def tokens_remaining(self) -> int:
        return max(0, self.plan.monthly_tokens - self.tokens_used)

    @property
    def requests_remaining(self) -> int:
        return max(0, self.plan.monthly_requests - self.requests_used)

    @property
    def executions_remaining(self) -> int:
        return max(0, self.plan.monthly_executions - self.executions_used)

    @property
    def quota_exhausted(self) -> bool:
        return self.tokens_remaining == 0 or self.requests_remaining == 0


async def current_subscription(db: AsyncSession, user: User) -> Subscription:
    """Return the user's subscription row, creating a free one if absent."""
    result = await db.execute(select(Subscription).where(Subscription.user_id == user.id))
    subscription = result.scalar_one_or_none()
    if subscription is not None:
        return subscription

    subscription = Subscription(
        user_id=user.id,
        plan=user.plan,
        status=SubscriptionStatus.ACTIVE,
        provider="none",
    )
    db.add(subscription)
    try:
        await db.commit()
    except IntegrityError:
        # Another request created it first; use theirs.
        await db.rollback()
        result = await db.execute(select(Subscription).where(Subscription.user_id == user.id))
        return result.scalar_one()
    await db.refresh(subscription)
    return subscription


async def _month_usage(db: AsyncSession, user: User) -> tuple[int, int, int]:
    start = month_start()
    totals = await db.execute(
        select(
            func.coalesce(func.sum(UsageRecord.total_tokens), 0),
            func.count(UsageRecord.id),
        ).where(UsageRecord.user_id == user.id, UsageRecord.created_at >= start)
    )
    tokens, requests = totals.one()
    executions = await db.execute(
        select(func.count(UsageRecord.id)).where(
            UsageRecord.user_id == user.id,
            UsageRecord.created_at >= start,
            UsageRecord.kind == UsageKind.EXECUTION,
        )
    )
    return int(tokens or 0), int(requests or 0), int(executions.scalar_one() or 0)


async def entitlements(db: AsyncSession, user: User) -> Entitlements:
    subscription = await current_subscription(db, user)
    tokens, requests, executions = await _month_usage(db, user)
    return Entitlements(
        plan=get_plan(subscription.plan),
        subscription=subscription,
        tokens_used=tokens,
        requests_used=requests,
        executions_used=executions,
        period_start=month_start(),
    )


async def enforce_quota(db: AsyncSession, user: User, resource: str) -> None:
    """Raise 402 when the plan limit for `resource` is already reached."""
    ent = await entitlements(db, user)

    if resource == "chat":
        if ent.requests_used >= ent.plan.monthly_requests:
            raise QuotaExceededError(
                f"Monthly request limit reached ({ent.plan.monthly_requests}).",
                details={"resource": "requests", "limit": ent.plan.monthly_requests},
            )
        if ent.tokens_used >= ent.plan.monthly_tokens:
            raise QuotaExceededError(
                f"Monthly token limit reached ({ent.plan.monthly_tokens}).",
                details={"resource": "tokens", "limit": ent.plan.monthly_tokens},
            )
    elif resource == "execution":
        if ent.executions_used >= ent.plan.monthly_executions:
            raise QuotaExceededError(
                f"Monthly execution limit reached ({ent.plan.monthly_executions}).",
                details={"resource": "executions", "limit": ent.plan.monthly_executions},
            )
    elif resource == "project":
        owned = await db.execute(select(func.count(Project.id)).where(Project.owner_id == user.id))
        count = int(owned.scalar_one() or 0)
        if count >= ent.plan.max_projects:
            raise QuotaExceededError(
                f"Your plan allows {ent.plan.max_projects} projects.",
                details={"resource": "projects", "limit": ent.plan.max_projects},
            )
    else:  # pragma: no cover - programming error
        raise ValueError(f"Unknown quota resource: {resource}")


async def start_checkout(db: AsyncSession, user: User, tier: PlanTier) -> CheckoutSession:
    plan = get_plan(tier)
    if plan.is_free:
        raise BadRequestError("The free plan cannot be purchased.")
    return await get_payment_provider().create_checkout(user=user, tier=tier)


async def cancel(db: AsyncSession, user: User) -> Subscription:
    subscription = await current_subscription(db, user)
    if subscription.plan == PlanTier.FREE:
        raise BadRequestError("There is no paid subscription to cancel.")

    if subscription.provider_subscription_id and subscription.provider == "stripe":
        await get_payment_provider().cancel_subscription(subscription.provider_subscription_id)

    subscription.cancel_at_period_end = True
    subscription.canceled_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(subscription)
    return subscription


async def reactivate(db: AsyncSession, user: User) -> Subscription:
    subscription = await current_subscription(db, user)
    if subscription.status == SubscriptionStatus.CANCELED:
        raise BadRequestError("This subscription has ended. Start a new checkout instead.")
    subscription.cancel_at_period_end = False
    subscription.canceled_at = None
    await db.commit()
    await db.refresh(subscription)
    return subscription


async def set_plan(
    db: AsyncSession,
    user: User,
    tier: PlanTier,
    *,
    provider: str = "manual",
    provider_customer_id: str | None = None,
    provider_subscription_id: str | None = None,
    period_end: datetime | None = None,
    status: SubscriptionStatus = SubscriptionStatus.ACTIVE,
) -> Subscription:
    """Apply a plan change. Only reachable after verified payment or by an admin."""
    subscription = await current_subscription(db, user)
    subscription.plan = tier
    subscription.status = status
    subscription.provider = provider
    if provider_customer_id:
        subscription.provider_customer_id = provider_customer_id
    if provider_subscription_id:
        subscription.provider_subscription_id = provider_subscription_id
    subscription.current_period_start = datetime.now(UTC)
    subscription.current_period_end = period_end or (datetime.now(UTC) + timedelta(days=30))
    subscription.cancel_at_period_end = False
    subscription.canceled_at = None

    user.plan = tier
    await db.commit()
    await db.refresh(subscription)
    return subscription


async def record_event(
    db: AsyncSession, *, provider: str, event_id: str, event_type: str, payload: dict
) -> tuple[BillingEvent, bool]:
    """Insert the event, or return the existing row. Second value is "is new"."""
    existing = await db.execute(
        select(BillingEvent).where(
            BillingEvent.provider == provider, BillingEvent.event_id == event_id
        )
    )
    row = existing.scalar_one_or_none()
    if row is not None:
        return row, False

    event = BillingEvent(
        provider=provider, event_id=event_id, event_type=event_type, payload=payload
    )
    db.add(event)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        existing = await db.execute(
            select(BillingEvent).where(
                BillingEvent.provider == provider, BillingEvent.event_id == event_id
            )
        )
        return existing.scalar_one(), False
    await db.refresh(event)
    return event, True


def _user_id_from(event: dict) -> uuid.UUID | None:
    data = event.get("data", {}).get("object", {}) or {}
    metadata = data.get("metadata") or {}
    raw = metadata.get("user_id") or data.get("client_reference_id")
    if not raw:
        return None
    try:
        return uuid.UUID(str(raw))
    except ValueError:
        return None


def _parse_ts(value: object) -> datetime | None:
    if isinstance(value, int | float):
        return datetime.fromtimestamp(float(value), UTC)
    return None


async def apply_webhook(db: AsyncSession, *, provider: str, event: dict) -> BillingEvent:
    """Verify-then-apply. Callers must have verified the signature already."""
    event_id = str(event.get("id") or "")
    event_type = str(event.get("type") or "")
    if not event_id or not event_type:
        raise BadRequestError("Webhook payload is missing an id or type.")

    record, is_new = await record_event(
        db, provider=provider, event_id=event_id, event_type=event_type, payload=event
    )
    if not is_new:
        return record

    data = event.get("data", {}).get("object", {}) or {}
    try:
        if event_type == "checkout.session.completed":
            user_id = _user_id_from(event)
            if user_id is None:
                record.status = BillingEventStatus.IGNORED
            else:
                user = await db.get(User, user_id)
                tier = _tier_from(event)
                if user is None or tier is None:
                    record.status = BillingEventStatus.IGNORED
                else:
                    await set_plan(
                        db,
                        user,
                        tier,
                        provider=provider,
                        provider_customer_id=data.get("customer"),
                        provider_subscription_id=data.get("subscription"),
                    )
                    record.status = BillingEventStatus.PROCESSED

        elif event_type in ("customer.subscription.updated", "customer.subscription.created"):
            user_id = _user_id_from(event)
            user = await db.get(User, user_id) if user_id else None
            tier = _tier_from(event)
            if user is None:
                record.status = BillingEventStatus.IGNORED
            else:
                subscription = await current_subscription(db, user)
                subscription.status = _map_status(str(data.get("status") or "active"))
                subscription.cancel_at_period_end = bool(data.get("cancel_at_period_end"))
                subscription.provider = provider
                subscription.provider_customer_id = data.get("customer")
                subscription.provider_subscription_id = data.get("id")
                subscription.current_period_start = _parse_ts(data.get("current_period_start"))
                subscription.current_period_end = _parse_ts(data.get("current_period_end"))
                if tier is not None:
                    subscription.plan = tier
                    user.plan = tier
                await db.commit()
                record.status = BillingEventStatus.PROCESSED

        elif event_type == "customer.subscription.deleted":
            user_id = _user_id_from(event)
            user = await db.get(User, user_id) if user_id else None
            if user is None:
                record.status = BillingEventStatus.IGNORED
            else:
                subscription = await current_subscription(db, user)
                subscription.status = SubscriptionStatus.CANCELED
                subscription.plan = PlanTier.FREE
                subscription.canceled_at = datetime.now(UTC)
                user.plan = PlanTier.FREE
                await db.commit()
                record.status = BillingEventStatus.PROCESSED

        elif event_type == "invoice.paid":
            await _record_invoice(db, provider, data)
            record.status = BillingEventStatus.PROCESSED

        else:
            record.status = BillingEventStatus.IGNORED
    except Exception as exc:  # keep the row so the failure is visible
        record.status = BillingEventStatus.FAILED
        record.error = str(exc)[:500]

    record.processed_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(record)
    return record


def _tier_from(event: dict) -> PlanTier | None:
    data = event.get("data", {}).get("object", {}) or {}
    metadata = data.get("metadata") or {}
    raw = metadata.get("plan")
    if not raw:
        return None
    try:
        tier = PlanTier(str(raw))
    except ValueError:
        return None
    return tier if tier != PlanTier.FREE else None


def _map_status(value: str) -> SubscriptionStatus:
    try:
        return SubscriptionStatus(value)
    except ValueError:
        return SubscriptionStatus.INCOMPLETE


async def _record_invoice(db: AsyncSession, provider: str, data: dict) -> None:
    customer = data.get("customer")
    if not customer:
        return
    result = await db.execute(
        select(Subscription).where(Subscription.provider_customer_id == str(customer))
    )
    subscription = result.scalar_one_or_none()
    if subscription is None:
        return

    invoice_id = str(data.get("id") or "")
    if not invoice_id:
        return
    existing = await db.execute(
        select(Invoice).where(
            Invoice.provider == provider, Invoice.provider_invoice_id == invoice_id
        )
    )
    if existing.scalar_one_or_none() is not None:
        return

    db.add(
        Invoice(
            user_id=subscription.user_id,
            provider=provider,
            provider_invoice_id=invoice_id,
            amount_cents=int(data.get("amount_paid") or 0),
            currency=str(data.get("currency") or "usd"),
            status=InvoiceStatus.PAID,
            plan=subscription.plan,
            hosted_invoice_url=data.get("hosted_invoice_url"),
            paid_at=datetime.now(UTC),
        )
    )
    await db.commit()


async def list_invoices(db: AsyncSession, user: User, limit: int = 50) -> list[Invoice]:
    result = await db.execute(
        select(Invoice)
        .where(Invoice.user_id == user.id)
        .order_by(Invoice.created_at.desc())
        .limit(limit)
    )
    return list(result.scalars())
