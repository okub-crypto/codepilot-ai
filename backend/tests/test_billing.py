"""Billing: plans, entitlements, quotas, webhook verification and idempotency."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid
from dataclasses import replace

import pytest
from sqlalchemy import func, select

from app.db.session import get_session_factory
from app.models.billing import BillingEvent, Invoice
from app.models.enums import PlanTier, UserRole
from app.models.user import User
from app.services.billing import plans as plan_module
from app.services.billing.provider import (
    DisabledProvider,
    StripeProvider,
    set_provider_override,
)
from tests.helpers import auth_header, register_and_login

WEBHOOK_SECRET = "whsec_test_secret"


@pytest.fixture
def stripe(monkeypatch):
    provider = StripeProvider(
        secret_key="sk_test_dummy",
        webhook_secret=WEBHOOK_SECRET,
        price_pro="price_pro_test",
        price_business="price_biz_test",
        tolerance_seconds=300,
    )
    set_provider_override(provider)
    yield provider
    set_provider_override(None)


@pytest.fixture
def disabled_provider():
    set_provider_override(DisabledProvider())
    yield
    set_provider_override(None)


def _sign(payload: bytes, *, timestamp: int | None = None, secret: str = WEBHOOK_SECRET) -> str:
    stamp = str(timestamp if timestamp is not None else int(time.time()))
    digest = hmac.new(secret.encode(), f"{stamp}.".encode() + payload, hashlib.sha256).hexdigest()
    return f"t={stamp},v1={digest}"


def _post_webhook(client, payload: dict, signature: str | None = None):
    body = json.dumps(payload).encode()
    return client.post(
        "/api/v1/billing/webhook",
        content=body,
        headers={"stripe-signature": signature or _sign(body)},
    )


def _checkout_event(user_id: str, *, plan: str = "pro", event_id: str | None = None) -> dict:
    return {
        "id": event_id or f"evt_{uuid.uuid4().hex[:12]}",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": "cs_test_1",
                "customer": "cus_test_1",
                "subscription": "sub_test_1",
                "client_reference_id": user_id,
                "metadata": {"user_id": user_id, "plan": plan},
            }
        },
    }


async def _make_admin(email: str) -> None:
    factory = get_session_factory()
    async with factory() as session:
        result = await session.execute(select(User).where(User.email == email))
        user = result.scalar_one()
        user.role = UserRole.ADMIN
        await session.commit()


def _tighten_free_plan(monkeypatch, **limits):
    original = plan_module.PLANS[PlanTier.FREE]
    monkeypatch.setitem(plan_module.PLANS, PlanTier.FREE, replace(original, **limits))


def test_plans_are_listed(client):
    auth = register_and_login(client)
    response = client.get("/api/v1/billing/plans", headers=auth_header(auth["access"]))
    assert response.status_code == 200
    tiers = [plan["tier"] for plan in response.json()]
    assert tiers == ["free", "pro", "business"]


def test_new_user_starts_on_the_free_plan(client):
    auth = register_and_login(client)
    body = client.get("/api/v1/billing/subscription", headers=auth_header(auth["access"])).json()
    assert body["plan"]["tier"] == "free"
    assert body["subscription"]["status"] == "active"
    assert body["usage"]["tokens_limit"] == 50_000
    assert body["usage"]["tokens_used"] == 0


def test_checkout_fails_when_billing_is_disabled(client, disabled_provider):
    auth = register_and_login(client)
    response = client.post(
        "/api/v1/billing/checkout", json={"tier": "pro"}, headers=auth_header(auth["access"])
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "provider_not_configured"


def test_free_plan_cannot_be_checked_out(client, stripe):
    auth = register_and_login(client)
    response = client.post(
        "/api/v1/billing/checkout", json={"tier": "free"}, headers=auth_header(auth["access"])
    )
    assert response.status_code == 400


def test_cancel_requires_a_paid_plan(client):
    auth = register_and_login(client)
    response = client.post("/api/v1/billing/cancel", headers=auth_header(auth["access"]))
    assert response.status_code == 400


def test_webhook_rejects_bad_signature(client, stripe):
    auth = register_and_login(client)
    body = json.dumps(_checkout_event(auth["user"]["id"])).encode()
    response = client.post(
        "/api/v1/billing/webhook",
        content=body,
        headers={"stripe-signature": _sign(body, secret="whsec_wrong")},
    )
    assert response.status_code == 400


def test_webhook_rejects_stale_timestamp(client, stripe):
    auth = register_and_login(client)
    body = json.dumps(_checkout_event(auth["user"]["id"])).encode()
    response = client.post(
        "/api/v1/billing/webhook",
        content=body,
        headers={"stripe-signature": _sign(body, timestamp=int(time.time()) - 10_000)},
    )
    assert response.status_code == 400


def test_webhook_rejects_missing_signature(client, stripe):
    body = json.dumps(_checkout_event(str(uuid.uuid4()))).encode()
    response = client.post("/api/v1/billing/webhook", content=body)
    assert response.status_code == 400


def test_checkout_webhook_activates_the_plan(client, stripe):
    auth = register_and_login(client)
    response = _post_webhook(client, _checkout_event(auth["user"]["id"]))
    assert response.status_code == 200

    body = client.get("/api/v1/billing/subscription", headers=auth_header(auth["access"])).json()
    assert body["plan"]["tier"] == "pro"
    assert body["subscription"]["provider"] == "stripe"
    assert body["usage"]["tokens_limit"] == 2_000_000


def test_webhook_is_idempotent(client, stripe):
    auth = register_and_login(client)
    event = _checkout_event(auth["user"]["id"])
    assert _post_webhook(client, event).status_code == 200
    assert _post_webhook(client, event).status_code == 200

    async def count_events() -> int:
        factory = get_session_factory()
        async with factory() as session:
            result = await session.execute(
                select(func.count(BillingEvent.id)).where(BillingEvent.event_id == event["id"])
            )
            return int(result.scalar_one())

    import asyncio

    assert asyncio.run(count_events()) == 1


def test_subscription_deleted_downgrades_to_free(client, stripe):
    auth = register_and_login(client)
    _post_webhook(client, _checkout_event(auth["user"]["id"]))

    event = {
        "id": f"evt_{uuid.uuid4().hex[:12]}",
        "type": "customer.subscription.deleted",
        "data": {
            "object": {
                "id": "sub_test_1",
                "customer": "cus_test_1",
                "metadata": {"user_id": auth["user"]["id"], "plan": "pro"},
            }
        },
    }
    assert _post_webhook(client, event).status_code == 200
    body = client.get("/api/v1/billing/subscription", headers=auth_header(auth["access"])).json()
    assert body["plan"]["tier"] == "free"
    assert body["subscription"]["status"] == "canceled"


def test_invoice_paid_is_recorded_once(client, stripe):
    auth = register_and_login(client)
    _post_webhook(client, _checkout_event(auth["user"]["id"]))

    invoice_event = {
        "id": f"evt_{uuid.uuid4().hex[:12]}",
        "type": "invoice.paid",
        "data": {
            "object": {
                "id": "in_test_1",
                "customer": "cus_test_1",
                "amount_paid": 1900,
                "currency": "usd",
                "status": "paid",
                "hosted_invoice_url": "https://invoice.stripe.test/in_test_1",
            }
        },
    }
    assert _post_webhook(client, invoice_event).status_code == 200
    assert _post_webhook(client, invoice_event).status_code == 200

    invoices = client.get("/api/v1/billing/invoices", headers=auth_header(auth["access"])).json()
    assert len(invoices) == 1
    assert invoices[0]["amount_cents"] == 1900
    assert invoices[0]["status"] == "paid"

    async def count() -> int:
        factory = get_session_factory()
        async with factory() as session:
            result = await session.execute(select(func.count(Invoice.id)))
            return int(result.scalar_one())

    import asyncio

    assert asyncio.run(count()) == 1


def test_admin_can_activate_a_plan_manually(client):
    admin_auth = register_and_login(client)
    target = register_and_login(client)
    import asyncio

    asyncio.run(_make_admin(admin_auth["email"]))

    response = client.post(
        "/api/v1/billing/admin/activate",
        json={"email": target["email"], "tier": "business", "days": 30},
        headers=auth_header(admin_auth["access"]),
    )
    assert response.status_code == 200, response.text
    assert response.json()["plan"] == "business"
    assert response.json()["provider"] == "manual"


def test_non_admin_cannot_activate_plans(client):
    auth = register_and_login(client)
    response = client.post(
        "/api/v1/billing/admin/activate",
        json={"email": auth["email"], "tier": "business"},
        headers=auth_header(auth["access"]),
    )
    assert response.status_code == 403


def test_chat_is_blocked_when_the_request_quota_is_exhausted(client, fake_provider, monkeypatch):
    _tighten_free_plan(monkeypatch, monthly_requests=0)
    auth = register_and_login(client)
    response = client.post(
        "/api/v1/chat",
        json={"message": "hello"},
        headers=auth_header(auth["access"]),
    )
    assert response.status_code == 402
    assert response.json()["error"]["code"] == "quota_exceeded"


def test_chat_is_blocked_when_the_token_quota_is_exhausted(client, fake_provider, monkeypatch):
    _tighten_free_plan(monkeypatch, monthly_tokens=0)
    auth = register_and_login(client)
    response = client.post(
        "/api/v1/chat",
        json={"message": "hello"},
        headers=auth_header(auth["access"]),
    )
    assert response.status_code == 402


def test_project_quota_is_enforced(client, monkeypatch):
    _tighten_free_plan(monkeypatch, max_projects=1)
    auth = register_and_login(client)
    first = client.post(
        "/api/v1/projects", json={"name": "one"}, headers=auth_header(auth["access"])
    )
    assert first.status_code == 201
    second = client.post(
        "/api/v1/projects", json={"name": "two"}, headers=auth_header(auth["access"])
    )
    assert second.status_code == 402


def test_execution_quota_is_enforced(client, monkeypatch, settings):
    from app.services.sandbox import service as sandbox_service
    from app.services.sandbox.types import SandboxResult

    class Runner:
        async def run(self, request):
            return SandboxResult(status="passed", exit_code=0, stdout="ok")

    monkeypatch.setattr(settings, "SANDBOX_ENABLED", True)
    sandbox_service.set_runner(Runner())
    _tighten_free_plan(monkeypatch, monthly_executions=0)
    try:
        auth = register_and_login(client)
        response = client.post(
            "/api/v1/sandbox/run",
            json={"language": "python", "files": {"main.py": "print(1)"}},
            headers=auth_header(auth["access"]),
        )
        assert response.status_code == 402
    finally:
        sandbox_service.set_runner(None)


def test_quota_resets_with_a_new_month(client, fake_provider, monkeypatch):
    """Usage from a previous month must not count against this month."""
    from datetime import UTC, datetime, timedelta

    from app.models.enums import UsageKind
    from app.models.usage import UsageRecord

    auth = register_and_login(client)
    _tighten_free_plan(monkeypatch, monthly_requests=1)

    async def seed_old_usage() -> None:
        factory = get_session_factory()
        async with factory() as session:
            result = await session.execute(select(User).where(User.email == auth["email"]))
            user = result.scalar_one()
            session.add(
                UsageRecord(
                    user_id=user.id,
                    kind=UsageKind.CHAT,
                    provider="fake",
                    model="m",
                    total_tokens=10,
                    created_at=datetime.now(UTC) - timedelta(days=40),
                )
            )
            await session.commit()

    import asyncio

    asyncio.run(seed_old_usage())

    response = client.post(
        "/api/v1/chat", json={"message": "hello"}, headers=auth_header(auth["access"])
    )
    assert response.status_code == 200
