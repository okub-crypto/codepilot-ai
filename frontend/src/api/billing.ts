import client from "./client";
import type { Entitlements, Invoice, Plan, PlanTier, Subscription } from "../types/api";

export const billingApi = {
  /** Public: the plan catalogue renders on the marketing page too. */
  async plans(): Promise<Plan[]> {
    const { data } = await client.get<Plan[]>("/api/v1/billing/plans");
    return data;
  },

  async subscription(): Promise<Entitlements> {
    const { data } = await client.get<Entitlements>("/api/v1/billing/subscription");
    return data;
  },

  async checkout(tier: PlanTier): Promise<{ url: string; provider: string }> {
    const { data } = await client.post<{ url: string; provider: string }>(
      "/api/v1/billing/checkout",
      { tier },
    );
    return data;
  },

  async cancel(): Promise<Subscription> {
    const { data } = await client.post<Subscription>("/api/v1/billing/cancel");
    return data;
  },

  async reactivate(): Promise<Subscription> {
    const { data } = await client.post<Subscription>("/api/v1/billing/reactivate");
    return data;
  },

  async invoices(): Promise<Invoice[]> {
    const { data } = await client.get<Invoice[]>("/api/v1/billing/invoices");
    return data;
  },
};

export default billingApi;
