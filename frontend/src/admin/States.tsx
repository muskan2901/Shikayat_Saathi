import { AdminApiError } from "./api";

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <p role="status" aria-busy="true" className="py-8 text-center text-slate-700">
      {label}
    </p>
  );
}

export function ErrorBox({ error, onRetry }: { error: Error; onRetry?: () => void }) {
  const msg = error instanceof AdminApiError ? error.detail : error.message;
  return (
    <div role="alert" className="space-y-2 rounded-xl bg-red-50 p-4 text-red-950 ring-1 ring-red-300">
      <p className="font-semibold">Something went wrong</p>
      <p>{msg}</p>
      {onRetry && (
        <button type="button" onClick={onRetry} className="min-h-10 rounded-lg bg-white px-3 font-semibold ring-1 ring-red-700">
          Try again
        </button>
      )}
    </div>
  );
}
