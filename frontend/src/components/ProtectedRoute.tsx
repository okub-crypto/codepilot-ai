import { Navigate, Outlet, useLocation } from "react-router-dom";

import { useAuth } from "../context/AuthContext";

/** Full-page state shown while the session is being restored. */
function SessionLoading() {
  return (
    <div
      className="flex min-h-screen items-center justify-center bg-slate-950"
      role="status"
      aria-live="polite"
    >
      <div className="flex flex-col items-center gap-3 text-slate-400">
        <span
          aria-hidden="true"
          className="h-8 w-8 animate-spin rounded-full border-2 border-cyan-500 border-t-transparent"
        />
        <span>Restoring your session…</span>
      </div>
    </div>
  );
}

export default function ProtectedRoute() {
  const { status } = useAuth();
  const location = useLocation();

  if (status === "loading") return <SessionLoading />;

  if (status === "anonymous") {
    // Remember where the user was headed so login can return them there.
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  }

  return <Outlet />;
}
