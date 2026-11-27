/* A fake admin backend for tests: checks X-Admin-Pin like the real one and records every call. */
import { vi } from "vitest";
import type { Complaint, ComplaintPage, EscalationDraft, PriorityEvent, Stats, StatusEvent } from "./types";

export const TEST_PIN = "4321"; // deliberately not the demo default

export function complaint(overrides: Partial<Complaint> = {}): Complaint {
  return {
    id: 1,
    ticket_id: "SIM-SS-20251127-0001",
    category: "municipal",
    subcategory: "streetlight",
    description: "Meri gali ki street light ek mahine se band hai.\n\nDetails collected by Shikayat Saathi (simulated intake):\n- Problem: Streetlight not working",
    citizen_name: "Sunita Verma",
    phone: "+919000000001",
    location: "Vijay Nagar, Indore, Madhya Pradesh",
    ward: "Ward 37",
    language: "hinglish",
    priority: "medium",
    priority_source: "rules",
    status: "new",
    incident_at: null,
    created_at: "2025-11-27T05:00:00Z",
    updated_at: "2025-11-27T05:00:00Z",
    simulated: true,
    disclaimer: "SIMULATED – NOT SUBMITTED TO ANY GOVERNMENT DEPARTMENT",
    allowed_transitions: ["acknowledged", "in_progress", "rejected"],
    ...overrides,
  };
}

export const stats = (overrides: Partial<Stats> = {}): Stats => ({
  total: 14,
  by_status: { new: 3, acknowledged: 3, in_progress: 3, escalated: 1, resolved: 2, rejected: 1, closed: 1 },
  by_category: { municipal: 5, electricity: 3, cyber_fraud: 3, consumer: 3 },
  by_priority: { critical: 2, high: 2, medium: 7, low: 3 },
  open_critical: 2,
  simulated: true,
  ...overrides,
});

export const history = (): StatusEvent[] => [
  { id: 1, complaint_id: 1, old_status: null, new_status: "new", note: "Simulated complaint created",
    changed_at: "2025-11-27T05:00:00Z", changed_by: "citizen" },
];

export type Req = { method: string; path: string; params: URLSearchParams; body: unknown; pin: string | null };
type Reply = { status?: number; body: unknown };
type Route = [method: string, pattern: RegExp, handler: (req: Req, m: RegExpMatchArray) => Reply];

export function server(routes: Route[], { pin = TEST_PIN } = {}) {
  const calls: Req[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: string, init?: RequestInit) => {
    const url = new URL(input, "http://localhost");
    const headers = new Headers(init?.headers);
    const req: Req = {
      method: (init?.method ?? "GET").toUpperCase(),
      path: url.pathname.replace(/^\/api/, ""),
      params: url.searchParams,
      body: init?.body ? JSON.parse(String(init.body)) : undefined,
      pin: headers.get("X-Admin-Pin"),
    };
    calls.push(req);
    const json = (status: number, body: unknown) =>
      new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
    if (req.pin !== pin) return json(401, { detail: "Admin PIN missing or incorrect (send X-Admin-Pin header)" });
    for (const [method, pattern, handler] of routes) {
      const m = req.path.match(pattern);
      if (m && method === req.method) {
        const { status = 200, body } = handler(req, m);
        return json(status, body);
      }
    }
    return json(404, { detail: `no fake route for ${req.method} ${req.path}` });
  }));
  return calls;
}

export const page = (items: Complaint[], total = items.length, offset = 0): ComplaintPage => ({ items, total, limit: 20, offset });

export const SESSION_ROUTE: Route = ["GET", /^\/admin\/session$/, () => ({ body: { authenticated: true, demo_only: true } })];
export const STATS_ROUTE = (s: Stats = stats()): Route => ["GET", /^\/admin\/stats$/, () => ({ body: s })];
export const LIST_ROUTE = (fn: (req: Req) => ComplaintPage): Route => ["GET", /^\/complaints$/, (req) => ({ body: fn(req) })];

export function draft(c: Complaint): EscalationDraft {
  const banner = "DRAFT — NOT SENT TO ANY GOVERNMENT DEPARTMENT";
  return {
    complaint_id: c.id,
    ticket_id: c.ticket_id,
    subject: `Request for action on complaint ${c.ticket_id}: Municipal services, Streetlight not working`,
    recipient: "The Municipal Commissioner\n[Name of Municipal Corporation / Nagar Nigam]\nIndore",
    requested_action: "Repair or replace the non-functional streetlight(s) at the location above.",
    body: `${banner}\n\nDate: 28 November 2025\n\nTo,\nThe Municipal Commissioner\n\nLocation: ${c.location}\n\n${banner}`,
    generated_at: "2025-11-28T05:00:00Z",
    draft: true,
    sent: false,
    disclaimer: banner,
  };
}

export type { PriorityEvent };
