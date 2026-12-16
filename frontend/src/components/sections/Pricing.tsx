import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import billingApi from "../../api/billing";
import type { Plan } from "../../types/api";

function priceLabel(plan: Plan): string {
  if (plan.price_cents === 0) return "Free";
  return `$${(plan.price_cents / 100).toFixed(0)}/mo`;
}

/**
 * Renders the plan catalogue the API actually enforces, so the marketing page
 * cannot drift from what a subscription buys.
 */
function Pricing() {
  const [plans, setPlans] = useState<Plan[]>([]);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const catalogue = await billingApi.plans();
        if (!cancelled) setPlans(catalogue);
      } catch {
        if (!cancelled) setFailed(true);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <section id="pricing" className="bg-slate-950 py-24">
      <div className="mx-auto max-w-7xl px-6">
        <div className="text-center">
          <h2 className="text-4xl font-bold text-white">Simple, transparent pricing</h2>
          <p className="mt-4 text-lg text-gray-400">
            Every plan includes all eight task modes, streaming replies and repository context.
          </p>
        </div>

        {failed && (
          <p className="mt-10 text-center text-sm text-gray-400">
            Pricing is unavailable right now. See the app after signing in.
          </p>
        )}

        <div className="mt-16 grid gap-8 md:grid-cols-3">
          {plans.map((plan) => (
            <div
              key={plan.tier}
              className={`rounded-2xl border p-8 ${
                plan.tier === "pro"
                  ? "border-cyan-500 bg-slate-900"
                  : "border-slate-800 bg-slate-900/60"
              }`}
            >
              <h3 className="text-2xl font-bold text-white">{plan.name}</h3>

              <p className="mt-4 text-4xl font-bold text-cyan-400">{priceLabel(plan)}</p>

              <p className="mt-4 text-gray-400">{plan.description}</p>

              <ul className="mt-8 space-y-3 text-gray-300">
                {plan.features.map((feature) => (
                  <li key={feature}>✔ {feature}</li>
                ))}
              </ul>

              <Link
                to="/register"
                className={`mt-10 block w-full rounded-lg py-3 text-center font-semibold ${
                  plan.tier === "pro"
                    ? "bg-cyan-500 text-slate-950 hover:bg-cyan-400"
                    : "border border-cyan-500 text-cyan-400 hover:bg-cyan-500 hover:text-slate-950"
                }`}
              >
                {plan.price_cents === 0 ? "Start free" : `Choose ${plan.name}`}
              </Link>
            </div>
          ))}
        </div>

        <p className="mt-10 text-center text-sm text-gray-500">
          Paid plans are billed monthly and can be cancelled at any time. Online card payment may
          not be enabled on this deployment yet — you will be told before being charged.
        </p>
      </div>
    </section>
  );
}

export default Pricing;
