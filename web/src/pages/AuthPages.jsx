import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router";
import { useAuth } from "../auth.jsx";

function Frame({ title, children, footer }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center px-4 py-12">
      <Link to="/" className="font-cond text-lg font-semibold">
        SupportAgentEval
      </Link>
      <main className="mt-8 w-full max-w-sm rounded-xl border border-line bg-panel p-6 sm:p-8">
        <h1 className="font-cond text-3xl font-semibold">{title}</h1>
        {children}
      </main>
      <p className="mt-6 text-base text-slate">{footer}</p>
    </div>
  );
}

function Field({ label, ...props }) {
  return (
    <label className="mt-4 block">
      <span className="text-sm font-medium">{label}</span>
      <input
        {...props}
        className="mt-1 w-full rounded-md border border-line bg-white px-3 py-2 text-base focus:border-ink focus:outline-none"
      />
    </label>
  );
}

function DemoButton() {
  const { demo } = useAuth();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  return (
    <>
      <button
        type="button"
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          try {
            await demo();
            navigate("/app");
          } catch (e) {
            setError(e.message);
            setBusy(false);
          }
        }}
        className="mt-3 w-full rounded-md border border-ink px-4 py-2.5 font-cond text-base font-semibold disabled:opacity-50"
      >
        {busy ? "Opening the demo inbox…" : "Try the demo inbox"}
      </button>
      {error && <p className="mt-2 text-sm text-human">{error}</p>}
    </>
  );
}

function useSubmit(action) {
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await action(new FormData(e.currentTarget));
      navigate(location.state?.from || "/app", { replace: true });
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };
  return { submit, error, busy };
}

export function Login() {
  const { user, login } = useAuth();
  const { submit, error, busy } = useSubmit((f) => login(f.get("email"), f.get("password")));
  if (user) return <Navigate to="/app" replace />;
  return (
    <Frame
      title="Sign in"
      footer={
        <>
          New here? <Link to="/signup" className="text-ink underline underline-offset-4">Create an account</Link>
        </>
      }
    >
      <form onSubmit={submit} noValidate={false}>
        <Field label="Email" name="email" type="email" autoComplete="email" required />
        <Field label="Password" name="password" type="password" autoComplete="current-password" required />
        {error && <p role="alert" className="mt-4 text-sm text-human">{error}</p>}
        <button
          type="submit"
          disabled={busy}
          className="mt-6 w-full rounded-md bg-ink px-4 py-2.5 font-cond text-base font-semibold text-white disabled:opacity-50"
        >
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
      <p className="mt-6 text-sm text-slate">Just looking? Open a private demo inbox with sample tickets.</p>
      <DemoButton />
    </Frame>
  );
}

export function Signup() {
  const { user, signup } = useAuth();
  const { submit, error, busy } = useSubmit((f) => signup(f.get("name"), f.get("email"), f.get("password")));
  if (user) return <Navigate to="/app" replace />;
  return (
    <Frame
      title="Create an account"
      footer={
        <>
          Already have one? <Link to="/login" className="text-ink underline underline-offset-4">Sign in</Link>
        </>
      }
    >
      <form onSubmit={submit}>
        <Field label="Name" name="name" autoComplete="name" required maxLength={80} />
        <Field label="Email" name="email" type="email" autoComplete="email" required />
        <Field label="Password" name="password" type="password" autoComplete="new-password" required minLength={8} />
        <p className="mt-1 text-sm text-slate">At least 8 characters.</p>
        {error && <p role="alert" className="mt-4 text-sm text-human">{error}</p>}
        <button
          type="submit"
          disabled={busy}
          className="mt-6 w-full rounded-md bg-ink px-4 py-2.5 font-cond text-base font-semibold text-white disabled:opacity-50"
        >
          {busy ? "Creating your account…" : "Create account"}
        </button>
      </form>
    </Frame>
  );
}

export { DemoButton };
