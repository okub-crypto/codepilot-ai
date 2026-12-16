import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import Alert from "../../components/ui/Alert";
import Button from "../../components/ui/Button";
import FormField from "../../components/ui/FormField";
import { firstFieldError, normalizeError } from "../../api/errors";
import { useAuth } from "../../context/AuthContext";
import AuthLayout from "../../layouts/AuthLayout";

const MIN_PASSWORD_LENGTH = 10;

type FieldErrors = { fullName?: string; email?: string; password?: string; confirm?: string };

export default function RegisterPage() {
  const { register } = useAuth();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [created, setCreated] = useState(false);

  function validate(): boolean {
    const next: FieldErrors = {};
    if (!fullName.trim()) next.fullName = "Please enter your name.";
    if (!email.trim()) next.email = "Please enter your email address.";
    if (password.length < MIN_PASSWORD_LENGTH) {
      next.password = `Use at least ${MIN_PASSWORD_LENGTH} characters.`;
    }
    if (password !== confirm) next.confirm = "Passwords do not match.";
    setFieldErrors(next);
    return Object.keys(next).length === 0;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (!validate()) return;

    setSubmitting(true);
    try {
      await register(email.trim(), password, fullName.trim());
      setCreated(true);
    } catch (caught) {
      const normalized = normalizeError(caught);
      // Surface field-level validation messages next to the password field.
      if (normalized.code === "validation_error") {
        setError(firstFieldError(normalized) ?? normalized.message);
      } else {
        setError(normalized.message);
      }
    } finally {
      setSubmitting(false);
    }
  }

  if (created) {
    return (
      <AuthLayout
        title="Check your email"
        footer={
          <Link to="/login" className="font-semibold text-cyan-400 hover:text-cyan-300">
            Back to sign in
          </Link>
        }
      >
        <Alert variant="success">
          We sent a verification link to <strong>{email}</strong>. Open it to activate your
          account.
        </Alert>
        <p className="mt-4 text-sm text-slate-400">
          You can sign in now and verify later, but AI features may be restricted until your
          address is confirmed.
        </p>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout
      title="Create your account"
      subtitle="Start building with an AI pair programmer."
      footer={
        <>
          Already have an account?{" "}
          <Link to="/login" className="font-semibold text-cyan-400 hover:text-cyan-300">
            Sign in
          </Link>
        </>
      }
    >
      <form onSubmit={handleSubmit} className="space-y-5" noValidate>
        {error && <Alert variant="error">{error}</Alert>}

        <FormField
          label="Full name"
          name="fullName"
          autoComplete="name"
          required
          value={fullName}
          onChange={(event) => setFullName(event.target.value)}
          error={fieldErrors.fullName}
        />

        <FormField
          label="Email"
          type="email"
          name="email"
          autoComplete="email"
          required
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          placeholder="you@example.com"
          error={fieldErrors.email}
        />

        <FormField
          label="Password"
          type="password"
          name="password"
          autoComplete="new-password"
          required
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          hint={`At least ${MIN_PASSWORD_LENGTH} characters. Avoid common phrases.`}
          error={fieldErrors.password}
        />

        <FormField
          label="Confirm password"
          type="password"
          name="confirm"
          autoComplete="new-password"
          required
          value={confirm}
          onChange={(event) => setConfirm(event.target.value)}
          error={fieldErrors.confirm}
        />

        <Button type="submit" loading={submitting} className="w-full">
          {submitting ? "Creating account…" : "Create account"}
        </Button>
      </form>
    </AuthLayout>
  );
}
