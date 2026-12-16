"""The plan catalogue.

Limits are defined in code rather than the database so that pricing changes are
reviewable, versioned and testable. Existing subscriptions keep their tier; the
limits for that tier change with a deploy, which is the intended behaviour for
a metered product.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.models.enums import BillingInterval, PlanTier


@dataclass(frozen=True, slots=True)
class Plan:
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
    features: tuple[str, ...]

    @property
    def is_free(self) -> bool:
        return self.price_cents == 0


PLANS: dict[PlanTier, Plan] = {
    PlanTier.FREE: Plan(
        tier=PlanTier.FREE,
        name="Free",
        description="Enough to evaluate CodePilot on a small project.",
        price_cents=0,
        currency="usd",
        interval=BillingInterval.MONTH,
        monthly_tokens=50_000,
        monthly_requests=200,
        monthly_executions=20,
        max_projects=3,
        max_context_files=20,
        features=(
            "50k AI tokens per month",
            "3 projects",
            "20 sandbox runs per month",
            "All task modes (explain, generate, debug, refactor, test)",
        ),
    ),
    PlanTier.PRO: Plan(
        tier=PlanTier.PRO,
        name="Pro",
        description="For individual developers working on real repositories.",
        price_cents=1900,
        currency="usd",
        interval=BillingInterval.MONTH,
        monthly_tokens=2_000_000,
        monthly_requests=5_000,
        monthly_executions=1_000,
        max_projects=50,
        max_context_files=100,
        features=(
            "2M AI tokens per month",
            "50 projects",
            "1,000 sandbox runs per month",
            "Unified diffs with review before applying",
            "Priority streaming",
        ),
    ),
    PlanTier.BUSINESS: Plan(
        tier=PlanTier.BUSINESS,
        name="Business",
        description="For teams that need higher throughput.",
        price_cents=7900,
        currency="usd",
        interval=BillingInterval.MONTH,
        monthly_tokens=10_000_000,
        monthly_requests=25_000,
        monthly_executions=10_000,
        max_projects=500,
        max_context_files=250,
        features=(
            "10M AI tokens per month",
            "500 projects",
            "10,000 sandbox runs per month",
            "Highest streaming throughput",
            "Email support",
        ),
    ),
}


def get_plan(tier: PlanTier) -> Plan:
    return PLANS[tier]


def plan_catalogue() -> list[Plan]:
    return list(PLANS.values())
