import type { Priority } from "../api/types";
import type {
  Complaint,
  ComplaintFilters,
  ComplaintPage,
  EscalationDraft,
  PriorityEvent,
  Stats,
  Status,
  StatusEvent,
} from "./types";

export class AdminApiError extends Error {
  readonly status: number;
  readonly detail: string;
  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

function detailText(body: unknown, fallback: string): string {
  const d = (body as { detail?: unknown } | null)?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) {
    // FastAPI validation errors: [{loc, msg}]
    return d.map((e: { loc?: unknown[]; msg?: string }) => `${(e.loc ?? []).slice(1).join(".")}: ${e.msg}`).join("; ");
  }
  return fallback;
}

/** Check a PIN without fetching any citizen data. */
export async function checkPin(pin: string): Promise<void> {
  await call(pin, "/admin/session");
}

async function call<T>(pin: string, path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", "X-Admin-Pin": pin, ...(init?.headers ?? {}) },
    });
  } catch {
    throw new AdminApiError(0, "Could not reach the server. Check that the backend is running.");
  }
  if (!res.ok) {
    let body: unknown = null;
    try {
      body = await res.json();
    } catch {
      /* non-JSON */
    }
    throw new AdminApiError(res.status, detailText(body, res.statusText));
  }
  return (await res.json()) as T;
}

function query(f: ComplaintFilters): string {
  const p = new URLSearchParams();
  if (f.q?.trim()) p.set("q", f.q.trim());
  if (f.category) p.set("category", f.category);
  if (f.status) p.set("status", f.status);
  if (f.priority) p.set("priority", f.priority);
  p.set("limit", String(f.limit));
  p.set("offset", String(f.offset));
  return p.toString();
}

/** All admin calls. `onUnauthorized` runs when the server rejects the PIN (e.g. it was changed). */
export function createAdminApi(pin: string, hooks: { onUnauthorized: () => void; onSuccess: () => void }) {
  const run = async <T>(path: string, init?: RequestInit): Promise<T> => {
    try {
      const result = await call<T>(pin, path, init);
      hooks.onSuccess();
      return result;
    } catch (e) {
      if (e instanceof AdminApiError && e.status === 401) hooks.onUnauthorized();
      throw e;
    }
  };
  const json = (method: string, body?: unknown): RequestInit => ({
    method,
    body: body === undefined ? undefined : JSON.stringify(body),
  });

  return {
    stats: () => run<Stats>("/admin/stats"),
    list: (f: ComplaintFilters) => run<ComplaintPage>(`/complaints?${query(f)}`),
    get: (id: number) => run<Complaint>(`/complaints/${id}`),
    history: (id: number) => run<StatusEvent[]>(`/complaints/${id}/history`),
    priorityHistory: (id: number) => run<PriorityEvent[]>(`/complaints/${id}/priority-history`),
    updateStatus: (id: number, status: Status, note: string) =>
      run<Complaint>(`/complaints/${id}/status`, json("PATCH", { status, note })),
    overridePriority: (id: number, priority: Priority, reason: string) =>
      run<Complaint>(`/complaints/${id}/priority`, json("PATCH", { priority, reason })),
    escalationDraft: (id: number, opts: { recipient?: string; requested_action?: string } = {}) =>
      run<EscalationDraft>(`/complaints/${id}/escalation-draft`, json("POST", opts)),
  };
}

export type AdminApi = ReturnType<typeof createAdminApi>;
