import Sidebar from "../../components/layout/Sidebar";
import TopBar from "../../components/layout/TopBar";
import { useAuth } from "../../context/AuthContext";

export default function DashboardPage() {
  const { user } = useAuth();
  const firstName = user?.full_name?.trim().split(" ")[0] || "there";

  return (
    <div className="flex min-h-screen bg-slate-950">
      <Sidebar />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar title="Dashboard" />

        <main className="flex-1 p-4 sm:p-8">
          <h2 className="text-2xl font-bold text-white sm:text-3xl">Welcome, {firstName} 👋</h2>
          <p className="mt-2 text-slate-400">
            Your AI development workspace. Project and usage statistics appear here once you
            create a project.
          </p>

          <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div className="rounded-xl border border-slate-800 bg-slate-900 p-6">
              <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-400">
                Projects
              </h3>
              <p className="mt-3 text-4xl font-bold text-white">—</p>
              <p className="mt-2 text-xs text-slate-500">Available in the projects view</p>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900 p-6">
              <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-400">
                AI requests
              </h3>
              <p className="mt-3 text-4xl font-bold text-white">—</p>
              <p className="mt-2 text-xs text-slate-500">Tracked per account</p>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900 p-6">
              <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-400">
                Account
              </h3>
              <p className="mt-3 text-2xl font-bold text-white">{user?.plan ?? "free"}</p>
              <p className="mt-2 text-xs text-slate-500">
                {user?.is_verified ? "Email verified" : "Email not verified"}
              </p>
            </div>
          </div>
        </main>
      </div>
    </div>
  );
}
