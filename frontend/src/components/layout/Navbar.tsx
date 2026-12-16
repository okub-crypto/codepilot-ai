import { Link } from "react-router-dom";

import { useAuth } from "../../context/AuthContext";

export default function Navbar() {
  const { status } = useAuth();

  return (
    <nav
      aria-label="Main"
      className="flex flex-wrap items-center justify-between gap-4 bg-slate-900/80 px-4 py-4 shadow-md backdrop-blur sm:px-8"
    >
      <Link to="/" className="text-xl font-bold text-cyan-400">
        CodePilot AI
      </Link>

      <div className="flex items-center gap-2 sm:gap-4">
        <Link
          to="/#features"
          className="hidden rounded-lg px-3 py-2 text-sm text-slate-300 hover:text-cyan-300 sm:block"
        >
          Features
        </Link>
        <Link
          to="/#pricing"
          className="hidden rounded-lg px-3 py-2 text-sm text-slate-300 hover:text-cyan-300 sm:block"
        >
          Pricing
        </Link>

        {status === "authenticated" ? (
          <Link
            to="/dashboard"
            className="rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400"
          >
            Open workspace
          </Link>
        ) : (
          <>
            <Link
              to="/login"
              className="rounded-lg px-3 py-2 text-sm text-slate-300 hover:text-cyan-300"
            >
              Sign in
            </Link>
            <Link
              to="/register"
              className="rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400"
            >
              Get started
            </Link>
          </>
        )}
      </div>
    </nav>
  );
}
