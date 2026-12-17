# Billing

CodePilot meters three things per account: AI tokens, AI requests and sandbox
runs. Plans are defined in `backend/app/services/billing/plans.py` — in code,
not in the database, so pricing changes are reviewable and testable.

| Plan | Price | Tokens / mo | Requests / mo | Runs / mo | Projects |
| --- | --- | --- | --- | --- | --- |
| Free | $0 | 50,000 | 200 | 20 | 3 |
| Pro | $19 | 2,000,000 | 5,000 | 1,000 | 50 |
| Business | $79 | 10,000,000 | 25,000 | 10,000 | 500 |

Usage resets on the first of each month (UTC). Limits are checked *before* a
request starts, so a user can overshoot by at most one request rather than
being cut off mid-stream.

## Default state: disabled

`BILLING_PROVIDER` defaults to `disabled`. In that mode:

* `/billing/checkout` returns `503 provider_not_configured`.
* Paid plans cannot be bought, granted by webhook, or self-assigned.
* Everything else (usage metering, quotas, the plan catalogue) works.

This is deliberate. Charging money requires a verified merchant account, and
this repository should never imply a payment path exists when it does not.

## What is implemented

* Plan catalogue, entitlement and usage reporting (`/billing/*`).
* Quota enforcement on chat, sandbox runs and project creation (HTTP 402 with a
  machine-readable `resource` field).
* Subscription state: active, trialing, past due, canceled, incomplete.
* Cancel at period end, and reactivate before the period ends.
* Invoice history.
* Webhook intake with HMAC-SHA256 signature verification, a 300-second
  timestamp tolerance and event-id deduplication.
* Admin activation for offline payment or grants
  (`POST /billing/admin/activate`, admin role only).

## What is not implemented

Do not assume these exist:

* **Proration and plan changes mid-period.** Upgrading creates a new checkout;
  the provider decides what to charge. Downgrades are not modelled.
* **Dunning.** A `past_due` subscription keeps its plan until the provider sends
  `customer.subscription.deleted`. There is no grace-period job.
* **Tax, VAT and invoicing compliance.** The provider's hosted invoices are
  surfaced, but no tax logic lives here.
* **Refunds and credit notes.**
* **Usage-based overage billing.** Limits hard-stop instead of billing overage.

## Provider options

Eligibility depends on where the business is registered and how it can receive
payments. Verify current terms with each provider before committing — this
table reflects general availability, not a signed agreement:

| Provider | Notes |
| --- | --- |
| Stripe | Not available to businesses incorporated in Kenya. Implemented here. |
| Paddle | Merchant of record; handles tax. Wider country coverage than Stripe. |
| Lemon Squeezy | Merchant of record; similar model to Paddle. |
| Paystack | Strong in Nigeria, Ghana, Kenya, South Africa. |
| Flutterwave | Broad African coverage, multi-currency. |
| Manual / offline | Already supported via admin activation (M-Pesa, bank transfer). |

Because of that spread, payments go through a small protocol in
`app/services/billing/provider.py`:

```python
class PaymentProvider(Protocol):
    name: str
    def is_configured(self) -> bool: ...
    async def create_checkout(self, *, user, tier) -> CheckoutSession: ...
    async def cancel_subscription(self, provider_subscription_id: str) -> None: ...
    def verify_webhook(self, payload: bytes, signature_header: str | None) -> dict: ...
```

Adding Paystack or Paddle means one class plus a `BILLING_PROVIDER` branch. The
rest of the system — quotas, entitlements, invoices, the UI — is unchanged.

## Enabling Stripe

1. Create the two recurring prices in the Stripe dashboard.
2. Set the environment:

```bash
BILLING_PROVIDER=stripe
STRIPE_SECRET_KEY=sk_live_...
STRIPE_WEBHOOK_SECRET=whsec_...
STRIPE_PRICE_PRO=price_...
STRIPE_PRICE_BUSINESS=price_...
BILLING_SUCCESS_URL=https://app.example.com/billing?status=success
BILLING_CANCEL_URL=https://app.example.com/billing?status=cancelled
```

3. Point a Stripe webhook at `POST /api/v1/billing/webhook` and subscribe to
   `checkout.session.completed`, `customer.subscription.created`,
   `customer.subscription.updated`, `customer.subscription.deleted` and
   `invoice.paid`.

The webhook route is intentionally unauthenticated: Stripe cannot present a
bearer token. It authenticates by signing the raw body. A request with a
missing, malformed, stale or mismatched signature is rejected with 400 before
any database write.

## Card data

Card details never reach this application. The user is redirected to the
provider's hosted checkout page, which keeps the deployment out of PCI DSS
scope. Do not add a card form to this frontend.

## Testing billing

`backend/tests/test_billing.py` signs webhook payloads with a known secret and
asserts: bad signature rejected, stale timestamp rejected, missing signature
rejected, replay is idempotent, downgrade works, invoices are recorded once,
and each quota path returns 402. No network calls are made.
