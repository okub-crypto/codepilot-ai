import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { authApi } from "../../api/auth";
import { normalizeError } from "../../api/errors";
import Alert from "../../components/ui/Alert";
import AuthLayout from "../../layouts/AuthLayout";

type State = "pending" | "success" | "error";

export default function VerifyEmailPage() {
  const [params] = useSearchParams();
  const token = params.get("token");
  const [state, setState] = useState<State>(token ? "pending" : "error");
  const [message, setMessage] = useState(
    token ? "" : "This link is missing its verification token.",
  );
  // React 18 StrictMode runs effects twice in development; the token is
  // single-use, so guard against the duplicate call consuming it.
  const started = useRef(false);

  useEffect(() => {
    if (!token || started.current) return;
    started.current = true;

    authApi
      .verifyEmail(token)
      .then((response) => {
        setState("success");
        setMessage(response.message);
      })
      .catch((error) => {
        setState("error");
        setMessage(normalizeError(error).message);
      });
  }, [token]);

  return (
    <AuthLayout
      title="Email verification"
      footer={
        <Link to="/login" className="font-semibold text-cyan-400 hover:text-cyan-300">
          Continue to sign in
        </Link>
      }
    >
      {state === "pending" && (
        <div className="flex items-center gap-3 text-slate-300" role="status" aria-live="polite">
          <span
            aria-hidden="true"
            className="h-5 w-5 animate-spin rounded-full border-2 border-cyan-500 border-t-transparent"
          />
          Verifying your address…
        </div>
      )}
      {state === "success" && <Alert variant="success">{message}</Alert>}
      {state === "error" && <Alert variant="error">{message}</Alert>}
    </AuthLayout>
  );
}
