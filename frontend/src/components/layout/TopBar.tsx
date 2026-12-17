import { useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";

import { useAuth } from "../../context/AuthContext";
import { NAV_ITEMS } from "./navItems";

type Props = { title: string };

export default function TopBar({ title }: Props) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [signingOut, setSigningOut] = useState(false);

  async function handleSignOut() {
    setSigningOut(true);
    await logout();
    navigate("/login", { replace: true });
  }

  const displayName = user?.full_name?.trim() || user?.email || "";

  return (
    <header className="border-b border-slate-800 bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-8">
        <h1 className="text-xl font-bold text-white sm:text-2xl">{title}</h1>

        <div className="flex items-center gap-3">
          {user?.plan && (
            <span className="rounded-full border border-slate-700 px-3 py-1 text-xs font-medium uppercase tracking-wide text-slate-300">
              {user.plan}
            </span>
          )}

          {displayName && (
            <span className="hidden max-w-[14rem] truncate text-sm text-slate-300 sm:inline">
              {displayName}
            </span>
          )}

          <Link
            to="/ai"
            className="rounded-lg bg-cyan-500 px-3 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-300"
          >
            New chat
          </Link>

          <button
            type="button"
            onClick={handleSignOut}
            disabled={signingOut}
            className="rounded-lg border border-slate-700 px-3 py-2 text-sm font-medium text-slate-300 hover:bg-slate-800 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-slate-400 disabled:opacity-60"
          >
            {signingOut ? "Signing out…" : "Sign out"}
          </button>
        </div>
      </div>

      {/* The sidebar is hidden below md, so the workspace needs its own nav here. */}
      <nav aria-label="Workspace" className="flex gap-1 overflow-x-auto px-2 pb-2 md:hidden">
        {NAV_ITEMS.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) =>
              `whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium ${
                isActive
                  ? "bg-cyan-500/15 text-cyan-300"
                  : "text-slate-300 hover:bg-slate-800 hover:text-white"
              }`
            }
          >
            <span aria-hidden="true">{item.icon}</span> {item.label}
          </NavLink>
        ))}
      </nav>
    </header>
  );
}
