import { useState } from "react";
import { AdminApiError, checkPin } from "./api";
import type { LogoutReason } from "./AdminApp";

const REASON_TEXT: Record<LogoutReason, string | null> = {
  manual: "You have signed out.",
  expired: "Your session expired after 30 minutes of inactivity. Please sign in again.",
  rejected: "The server no longer accepts this PIN. Please sign in again.",
};

type Props = { reason: LogoutReason | null; onLogin: (pin: string) => void };

export function LoginPage({ reason, onLogin }: Props) {
  const [pin, setPin] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pin) return;
    setBusy(true);
    setError(null);
    try {
      await checkPin(pin);
      onLogin(pin);
    } catch (err) {
      setPin("");
      if (err instanceof AdminApiError && err.status === 401) setError("Incorrect PIN. Please try again.");
      else if (err instanceof AdminApiError && err.status === 429) setError("Too many incorrect attempts. Wait a few minutes and try again.");
      else setError(err instanceof Error ? err.message : "Sign-in failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-dvh items-center justify-center bg-slate-900 px-4">
      <main className="w-full max-w-sm space-y-6 rounded-2xl bg-white p-6 shadow-xl">
        <div>
          <p className="text-sm font-semibold uppercase tracking-wider text-indigo-700">Shikayat Saathi</p>
          <h1 className="text-2xl font-bold text-slate-900">Admin sign in</h1>
          <p className="mt-1 text-sm text-slate-700">For reviewing simulated demo complaints.</p>
        </div>
        {reason && REASON_TEXT[reason] && (
          <p role="status" className="rounded-lg bg-slate-100 p-3 text-sm text-slate-800">
            {REASON_TEXT[reason]}
          </p>
        )}
        <form onSubmit={submit} className="space-y-4" noValidate>
          <div className="space-y-1">
            <label htmlFor="pin" className="block font-semibold text-slate-900">
              Admin PIN
            </label>
            <input
              id="pin"
              type="password"
              inputMode="numeric"
              autoComplete="off"
              autoFocus
              value={pin}
              onChange={(e) => setPin(e.target.value)}
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? "pin-error" : "pin-help"}
              className="w-full rounded-lg border-2 border-slate-400 px-3 py-2 text-lg tracking-widest focus:border-indigo-600"
            />
            <p id="pin-help" className="text-sm text-slate-700">
              Set with <code>ADMIN_PIN</code> on the server. If unset, the server prints a generated PIN in its console
              (or run <code>make admin-pin</code>).
            </p>
          </div>
          {error && (
            <p id="pin-error" role="alert" className="rounded-lg bg-red-50 p-3 text-sm font-medium text-red-900 ring-1 ring-red-300">
              {error}
            </p>
          )}
          <button
            type="submit"
            disabled={busy || !pin}
            className="min-h-12 w-full rounded-lg bg-indigo-700 font-semibold text-white hover:bg-indigo-800 disabled:bg-slate-400"
          >
            {busy ? "Checking…" : "Sign in"}
          </button>
        </form>
        <p className="rounded-lg bg-amber-50 p-3 text-xs text-amber-950 ring-1 ring-amber-300">
          Demo access control only: a shared PIN is not real authentication. All complaints are simulated and are not
          submitted to any government department.
        </p>
      </main>
    </div>
  );
}
