"""Payment-provider boundary.

Only two things are asked of a provider: create a hosted checkout session, and
verify an inbound webhook. Card data never reaches this application — the user
pays on the provider's hosted page, which is what keeps us out of PCI scope.

The provider is swappable because eligibility varies by country: Stripe is not
available to businesses registered in Kenya, while Paddle, Paystack,
Flutterwave and Lemon Squeezy are options there. Any of them can be added by
implementing this protocol. See docs/BILLING.md.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from app.core.config import get_settings
from app.core.errors import BadRequestError, ProviderNotConfiguredError
from app.models.enums import PlanTier
from app.models.user import User
from app.services.billing.plans import get_plan

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class CheckoutSession:
    url: str
    provider: str


class PaymentProvider(Protocol):
    name: str

    def is_configured(self) -> bool: ...

    async def create_checkout(self, *, user: User, tier: PlanTier) -> CheckoutSession: ...

    async def cancel_subscription(self, provider_subscription_id: str) -> None: ...

    def verify_webhook(self, payload: bytes, signature_header: str | None) -> dict[str, Any]: ...


class DisabledProvider:
    """Default. Every billing action reports that billing is not configured."""

    name = "disabled"

    def is_configured(self) -> bool:
        return False

    async def create_checkout(self, *, user: User, tier: PlanTier) -> CheckoutSession:
        raise ProviderNotConfiguredError(
            "Billing is not configured on this deployment. Contact the operator."
        )

    async def cancel_subscription(self, provider_subscription_id: str) -> None:
        raise ProviderNotConfiguredError("Billing is not configured on this deployment.")

    def verify_webhook(self, payload: bytes, signature_header: str | None) -> dict[str, Any]:
        raise ProviderNotConfiguredError("Billing is not configured on this deployment.")


class StripeProvider:
    """Stripe Checkout + webhooks over the REST API (no SDK dependency)."""

    name = "stripe"
    _api = "https://api.stripe.com/v1"

    def __init__(
        self,
        *,
        secret_key: str | None,
        webhook_secret: str | None,
        price_pro: str | None,
        price_business: str | None,
        tolerance_seconds: int,
    ) -> None:
        self._secret_key = secret_key
        self._webhook_secret = webhook_secret
        self._prices = {PlanTier.PRO: price_pro, PlanTier.BUSINESS: price_business}
        self._tolerance = tolerance_seconds

    def is_configured(self) -> bool:
        return bool(self._secret_key)

    def price_id(self, tier: PlanTier) -> str | None:
        return self._prices.get(tier)

    async def create_checkout(self, *, user: User, tier: PlanTier) -> CheckoutSession:
        if not self.is_configured():
            raise ProviderNotConfiguredError("Stripe is not configured.")
        price = self.price_id(tier)
        if not price:
            raise ProviderNotConfiguredError(f"No Stripe price is configured for {tier.value}.")

        settings = get_settings()
        plan = get_plan(tier)
        form = {
            "mode": "subscription",
            "line_items[0][price]": price,
            "line_items[0][quantity]": "1",
            "success_url": settings.BILLING_SUCCESS_URL,
            "cancel_url": settings.BILLING_CANCEL_URL,
            "client_reference_id": str(user.id),
            "customer_email": user.email,
            "metadata[user_id]": str(user.id),
            "metadata[plan]": tier.value,
            "subscription_data[metadata][user_id]": str(user.id),
            "subscription_data[metadata][plan]": tier.value,
        }
        if plan.is_free:
            raise BadRequestError("The free plan does not require checkout.")

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{self._api}/checkout/sessions",
                data=form,
                auth=(self._secret_key or "", ""),
                headers={"Stripe-Version": "2024-06-20"},
            )
        if response.status_code >= 400:
            logger.warning("stripe_checkout_failed status=%s", response.status_code)
            raise ProviderNotConfiguredError("The payment provider rejected the request.")
        return CheckoutSession(url=response.json()["url"], provider=self.name)

    async def cancel_subscription(self, provider_subscription_id: str) -> None:
        if not self.is_configured():
            raise ProviderNotConfiguredError("Stripe is not configured.")
        async with httpx.AsyncClient(timeout=30.0) as client:
            await client.delete(
                f"{self._api}/subscriptions/{provider_subscription_id}",
                auth=(self._secret_key or "", ""),
            )

    def verify_webhook(self, payload: bytes, signature_header: str | None) -> dict[str, Any]:
        """Verify `Stripe-Signature` and return the parsed event.

        The header is `t=<timestamp>,v1=<hmac>,...`; the signed payload is
        `<timestamp>.<body>`. A stale timestamp is rejected to blunt replay
        attacks even though event ids are also deduplicated.
        """
        if not self._webhook_secret:
            raise ProviderNotConfiguredError("The Stripe webhook secret is not configured.")
        if not signature_header:
            raise BadRequestError("Missing Stripe-Signature header.")

        parts = dict(item.split("=", 1) for item in signature_header.split(",") if "=" in item)
        timestamp = parts.get("t")
        signature = parts.get("v1")
        if not timestamp or not signature:
            raise BadRequestError("Malformed Stripe-Signature header.")

        try:
            age = abs(time.time() - int(timestamp))
        except ValueError as exc:
            raise BadRequestError("Malformed Stripe-Signature timestamp.") from exc
        if age > self._tolerance:
            raise BadRequestError("Webhook timestamp is outside the tolerance window.")

        expected = hmac.new(
            self._webhook_secret.encode(),
            f"{timestamp}.".encode() + payload,
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected, signature):
            raise BadRequestError("Invalid webhook signature.")

        try:
            return json.loads(payload)
        except json.JSONDecodeError as exc:
            raise BadRequestError("Webhook body is not valid JSON.") from exc


_provider_override: PaymentProvider | None = None


def set_provider_override(provider: PaymentProvider | None) -> None:
    """Test hook."""
    global _provider_override
    _provider_override = provider


def get_payment_provider() -> PaymentProvider:
    if _provider_override is not None:
        return _provider_override

    settings = get_settings()
    if settings.BILLING_PROVIDER == "stripe":
        return StripeProvider(
            secret_key=settings.STRIPE_SECRET_KEY.get_secret_value()
            if settings.STRIPE_SECRET_KEY
            else None,
            webhook_secret=settings.STRIPE_WEBHOOK_SECRET.get_secret_value()
            if settings.STRIPE_WEBHOOK_SECRET
            else None,
            price_pro=settings.STRIPE_PRICE_PRO,
            price_business=settings.STRIPE_PRICE_BUSINESS,
            tolerance_seconds=settings.BILLING_WEBHOOK_TOLERANCE_SECONDS,
        )
    return DisabledProvider()
