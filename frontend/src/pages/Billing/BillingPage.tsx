import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";

import billingApi from "../../api/billing";
import { normalizeError } from "../../api/errors";
import UsageMeter from "../../components/billing/UsageMeter";
import Sidebar from "../../components/layout/Sidebar";
import TopBar from "../../components/layout/TopBar";
import Alert from "../../components/ui/Alert";
import Button from "../../components/ui/Button";
import type { Entitlements, Invoice, Plan, PlanTier } from "../../types/api";

function priceLabel(plan: Plan): string {
  if (plan.price_cents === 0) return "Free";
  const amount = (plan.price_cents / 100).toFixed(2);
  return `$${amount} / ${plan.interval}`;
}

function formatDate(value: string | null): string {
  if (!value) return "—";
  return new Date(value).toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export default function BillingPage() {
  const [params] = useSearchParams();
  const [entitlements, setEntitlements] = useState<Entitlements | null>(null);
  const [plans, setPlans] = useState<Plan[]>([]);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [manualNotice, setManualNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState<PlanTier | "cancel" | "reactivate" | null>(null);

  const load = useCallback(async () => {
    try {
      const [ent, catalogue, history] = await Promise.all([
        billingApi.subscription(),
        billingApi.plans(),
        billingApi.invoices(),
      ]);
      setEntitlements(ent);
      setPlans(catalogue);
      setInvoices(history);
      setError(null);
    } catch (caught) {
      setError(normalizeError(caught).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void (async () => {
      await load();
    })();
  }, [load]);

  // The provider redirects back here after checkout, so the banner is derived
  // from the URL rather than stored.
  const checkoutStatus = params.get("status");
  const notice =
    checkoutStatus === "success"
      ? "Payment received. Your plan updates as soon as the provider confirms it."
      : checkoutStatus === "cancelled"
        ? "Checkout cancelled — your plan is unchanged."
        : manualNotice;

  useEffect(() => {
    if (checkoutStatus !== "success") return;
    void (async () => {
      await load();
    })();
  }, [checkoutStatus, load]);

  const upgrade = useCallback(async (tier: PlanTier) => {
    setBusy(tier);
    setError(null);
    setManualNotice(null);
    try {
      const session = await billingApi.checkout(tier);
      window.location.assign(session.url);
    } catch (caught) {
      const normalized = normalizeError(caught);
      setError(
        normalized.code === "provider_not_configured"
          ? "Online billing is not enabled on this deployment yet. Contact the operator to upgrade."
          : normalized.message,
      );
    } finally {
      setBusy(null);
    }
  }, []);

  const cancel = useCallback(async () => {
    setBusy("cancel");
    setError(null);
    try {
      await billingApi.cancel();
      setManualNotice("Your plan stays active until the end of the current period.");
      await load();
    } catch (caught) {
      setError(normalizeError(caught).message);
    } finally {
      setBusy(null);
    }
  }, [load]);

  const reactivate = useCallback(async () => {
    setBusy("reactivate");
    setError(null);
    try {
      await billingApi.reactivate();
      setManualNotice("Cancellation withdrawn.");
      await load();
    } catch (caught) {
      setError(normalizeError(caught).message);
    } finally {
      setBusy(null);
    }
  }, [load]);

  const currentTier = entitlements?.plan.tier;

  return (
    <div className="flex min-h-screen bg-slate-950">
      <Sidebar />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar title="Billing" />

        <main className="flex-1 space-y-8 p-4 sm:p-8">
          {error && <Alert variant="error">{error}</Alert>}
          {notice && <Alert variant="success">{notice}</Alert>}

          {loading && <p className="text-sm text-slate-400">Loading your plan…</p>}

          {entitlements && (
            <section aria-labelledby="current-plan">
              <h2 id="current-plan" className="text-lg font-semibold text-white">
                Current plan: {entitlements.plan.name}
              </h2>
              <p className="mt-1 text-sm text-slate-400">
                {entitlements.plan.description}
                {entitlements.subscription.cancel_at_period_end &&
                  ` Cancels on ${formatDate(entitlements.subscription.current_period_end)}.`}
              </p>

              <div className="mt-6 grid gap-6 rounded-xl border border-slate-800 bg-slate-900 p-6 sm:grid-cols-3">
                <UsageMeter
                  label="AI tokens"
                  used={entitlements.usage.tokens_used}
                  limit={entitlements.usage.tokens_limit}
                  unit="tokens"
                />
                <UsageMeter
                  label="AI requests"
                  used={entitlements.usage.requests_used}
                  limit={entitlements.usage.requests_limit}
                  unit="requests"
                />
                <UsageMeter
                  label="Sandbox runs"
                  used={entitlements.usage.executions_used}
                  limit={entitlements.usage.executions_limit}
                  unit="runs"
                />
              </div>

              <p className="mt-3 text-xs text-slate-500">
                Usage resets on the first of each month. Current period started{" "}
                {formatDate(entitlements.usage.period_start)}.
              </p>

              {currentTier !== "free" && (
                <div className="mt-4 flex flex-wrap gap-3">
                  {entitlements.subscription.cancel_at_period_end ? (
                    <Button
                      variant="secondary"
                      onClick={() => void reactivate()}
                      loading={busy === "reactivate"}
                    >
                      Keep my subscription
                    </Button>
                  ) : (
                    <Button
                      variant="ghost"
                      onClick={() => void cancel()}
                      loading={busy === "cancel"}
                    >
                      Cancel subscription
                    </Button>
                  )}
                </div>
              )}
            </section>
          )}

          <section aria-labelledby="plans">
            <h2 id="plans" className="text-lg font-semibold text-white">
              Plans
            </h2>

            <div className="mt-4 grid gap-4 md:grid-cols-3">
              {plans.map((plan) => {
                const isCurrent = plan.tier === currentTier;
                return (
                  <article
                    key={plan.tier}
                    className={`flex flex-col rounded-xl border p-6 ${
                      isCurrent
                        ? "border-cyan-500/60 bg-slate-900"
                        : "border-slate-800 bg-slate-900/60"
                    }`}
                  >
                    <h3 className="text-lg font-semibold text-white">{plan.name}</h3>
                    <p className="mt-1 text-2xl font-bold text-cyan-400">{priceLabel(plan)}</p>
                    <p className="mt-2 text-sm text-slate-400">{plan.description}</p>

                    <ul className="mt-4 flex-1 space-y-2 text-sm text-slate-300">
                      {plan.features.map((feature) => (
                        <li key={feature} className="flex gap-2">
                          <span aria-hidden="true" className="text-cyan-400">
                            ✓
                          </span>
                          {feature}
                        </li>
                      ))}
                    </ul>

                    <div className="mt-6">
                      {isCurrent ? (
                        <Button variant="secondary" disabled className="w-full">
                          Current plan
                        </Button>
                      ) : (
                        <Button
                          className="w-full"
                          disabled={plan.tier === "free"}
                          loading={busy === plan.tier}
                          onClick={() => void upgrade(plan.tier)}
                        >
                          {plan.tier === "free" ? "Included" : `Upgrade to ${plan.name}`}
                        </Button>
                      )}
                    </div>
                  </article>
                );
              })}
            </div>
          </section>

          <section aria-labelledby="invoices">
            <h2 id="invoices" className="text-lg font-semibold text-white">
              Billing history
            </h2>

            {invoices.length === 0 ? (
              <p className="mt-3 rounded-xl border border-slate-800 bg-slate-900 p-6 text-sm text-slate-400">
                No invoices yet. They appear here after a payment is confirmed by the provider.
              </p>
            ) : (
              <div className="mt-3 overflow-x-auto rounded-xl border border-slate-800">
                <table className="w-full text-left text-sm">
                  <thead className="bg-slate-900 text-xs uppercase tracking-wide text-slate-400">
                    <tr>
                      <th scope="col" className="px-4 py-3">
                        Date
                      </th>
                      <th scope="col" className="px-4 py-3">
                        Plan
                      </th>
                      <th scope="col" className="px-4 py-3">
                        Amount
                      </th>
                      <th scope="col" className="px-4 py-3">
                        Status
                      </th>
                      <th scope="col" className="px-4 py-3">
                        Invoice
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800 bg-slate-950">
                    {invoices.map((invoice) => (
                      <tr key={invoice.id}>
                        <td className="px-4 py-3 text-slate-300">
                          {formatDate(invoice.paid_at ?? invoice.created_at)}
                        </td>
                        <td className="px-4 py-3 text-slate-300">{invoice.plan ?? "—"}</td>
                        <td className="px-4 py-3 tabular-nums text-slate-300">
                          {(invoice.amount_cents / 100).toFixed(2)} {invoice.currency.toUpperCase()}
                        </td>
                        <td className="px-4 py-3 text-slate-300">{invoice.status}</td>
                        <td className="px-4 py-3">
                          {invoice.hosted_invoice_url ? (
                            <a
                              className="text-cyan-400 underline underline-offset-2 hover:text-cyan-300"
                              href={invoice.hosted_invoice_url}
                              target="_blank"
                              rel="noreferrer noopener"
                            >
                              View
                            </a>
                          ) : (
                            <span className="text-slate-500">—</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </main>
      </div>
    </div>
  );
}
