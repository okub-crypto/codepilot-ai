import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import billingApi from "../../api/billing";
import { normalizeError } from "../../api/errors";
import { projectsApi } from "../../api/projects";
import UsageMeter from "../../components/billing/UsageMeter";
import Sidebar from "../../components/layout/Sidebar";
import TopBar from "../../components/layout/TopBar";
import Alert from "../../components/ui/Alert";
import { useAuth } from "../../context/AuthContext";
import type { Entitlements, Project } from "../../types/api";

export default function DashboardPage() {
  const { user } = useAuth();
  const firstName = user?.full_name?.trim().split(" ")[0] || "there";

  const [entitlements, setEntitlements] = useState<Entitlements | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [ent, list] = await Promise.all([billingApi.subscription(), projectsApi.list()]);
      setEntitlements(ent);
      setProjects(list);
      setError(null);
    } catch (caught) {
      setError(normalizeError(caught).message);
    }
  }, []);

  useEffect(() => {
    void (async () => {
      await load();
    })();
  }, [load]);

  return (
    <div className="flex min-h-screen bg-slate-950">
      <Sidebar />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar title="Dashboard" />

        <main className="flex-1 space-y-6 p-4 sm:p-8">
          <div>
            <h2 className="text-2xl font-bold text-white sm:text-3xl">Welcome, {firstName}</h2>
            <p className="mt-2 text-slate-400">
              Your AI development workspace. Create a project to give the assistant repository
              context, or start a chat right away.
            </p>
          </div>

          {error && <Alert variant="error">{error}</Alert>}

          {!user?.is_verified && (
            <Alert variant="warning">
              Your email is not verified yet. Verify it to create projects, upload files and run
              code.
            </Alert>
          )}

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <Link
              to="/projects"
              className="rounded-xl border border-slate-800 bg-slate-900 p-6 transition hover:border-cyan-500/60"
            >
              <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-400">
                Projects
              </h3>
              <p className="mt-3 text-4xl font-bold text-white">{projects.length}</p>
              <p className="mt-2 text-xs text-slate-500">
                {entitlements
                  ? `${entitlements.plan.max_projects} allowed on ${entitlements.plan.name}`
                  : "Loading plan…"}
              </p>
            </Link>

            <Link
              to="/billing"
              className="rounded-xl border border-slate-800 bg-slate-900 p-6 transition hover:border-cyan-500/60"
            >
              <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-400">
                Plan
              </h3>
              <p className="mt-3 text-2xl font-bold text-white">
                {entitlements?.plan.name ?? user?.plan ?? "free"}
              </p>
              <p className="mt-2 text-xs text-slate-500">
                {entitlements?.subscription.status ?? "active"}
                {entitlements?.subscription.current_period_end
                  ? ` · renews ${new Date(
                      entitlements.subscription.current_period_end,
                    ).toLocaleDateString()}`
                  : ""}
              </p>
            </Link>

            <div className="rounded-xl border border-slate-800 bg-slate-900 p-6">
              <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-400">
                Account
              </h3>
              <p className="mt-3 text-2xl font-bold text-white">
                {user?.is_verified ? "Verified" : "Unverified"}
              </p>
              <p className="mt-2 truncate text-xs text-slate-500">{user?.email}</p>
            </div>
          </div>

          {entitlements && (
            <section
              aria-labelledby="usage-heading"
              className="rounded-xl border border-slate-800 bg-slate-900 p-6"
            >
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h3
                  id="usage-heading"
                  className="text-sm font-semibold uppercase tracking-wide text-slate-400"
                >
                  This month&apos;s usage
                </h3>
                <Link to="/billing" className="text-xs text-cyan-400 hover:text-cyan-300">
                  Manage plan →
                </Link>
              </div>

              <div className="mt-5 grid gap-6 sm:grid-cols-3">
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
            </section>
          )}

          {projects.length === 0 && (
            <div className="rounded-xl border border-dashed border-slate-700 p-8 text-center">
              <p className="text-slate-300">No projects yet.</p>
              <p className="mt-1 text-sm text-slate-500">
                A project holds files and tasks that the assistant can read as context.
              </p>
              <Link
                to="/projects"
                className="mt-4 inline-block rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400"
              >
                Create your first project
              </Link>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
