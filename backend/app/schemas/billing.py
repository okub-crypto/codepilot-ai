"""Billing request/response models."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import BillingInterval, PlanTier, SubscriptionStatus


class PlanOut(BaseModel):
    tier: PlanTier
    name: str
    description: str
    price_cents: int
    currency: str
    interval: BillingInterval
    monthly_tokens: int
    monthly_requests: int
    monthly_executions: int
    max_projects: int
    max_context_files: int
    features: list[str]


class SubscriptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    plan: PlanTier
    status: SubscriptionStatus
    provider: str
    current_period_start: datetime | None = None
    current_period_end: datetime | None = None
    cancel_at_period_end: bool = False
    canceled_at: datetime | None = None


class UsageLimitsOut(BaseModel):
    tokens_used: int
    tokens_limit: int
    tokens_remaining: int
    requests_used: int
    requests_limit: int
    requests_remaining: int
    executions_used: int
    executions_limit: int
    executions_remaining: int
    period_start: datetime
    quota_exhausted: bool


class EntitlementsOut(BaseModel):
    plan: PlanOut
    subscription: SubscriptionOut
    usage: UsageLimitsOut


class CheckoutRequest(BaseModel):
    tier: PlanTier


class CheckoutOut(BaseModel):
    url: str
    provider: str


class InvoiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider: str
    amount_cents: int
    currency: str
    status: str
    plan: PlanTier | None = None
    hosted_invoice_url: str | None = None
    paid_at: datetime | None = None
    created_at: datetime


class AdminActivateRequest(BaseModel):
    """Offline payment, invoice or grant. Recorded as a manual activation."""

    email: str
    tier: PlanTier
    days: int = Field(default=30, ge=1, le=366)
