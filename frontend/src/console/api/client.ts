// The one module that talks to the backend for the national console.
// Every endpoint path, query name and response normalisation lives here (reconcile with 06-api-as-built.md).
import type { Filters } from "../lib/filters";
import { EMPTY_FILTERS, effectiveRange, toApiParams } from "../lib/filters";
import {
  adaptDepartments,
  adaptDetail,
  adaptDraft,
  adaptFollowupStats,
  adaptMatrix,
  adaptMe,
  adaptNamed,
  adaptOfficeList,
  adaptOffices,
  adaptOfficers,
  adaptPage,
  adaptRegions,
  adaptSummary,
  adaptTop,
  adaptTrend,
  bridgeStatusFromDetail,
  liveFromRecentVoice,
} from "./adapt";
import type {
  AuthConfig,
  BridgeStatus,
  Capabilities,
  CallBridge,
  ComplaintDetail,
  Facets,
  FollowupRule,
  LoginResult,
  Me,
  OfficerAccount,
  OfficerHome,
  Status,
} from "./types";

/** A failed request, with a message a person can act on: what failed, why, and what to do next. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string | null;
  /** The server's own explanation, when it sent one. */
  readonly detail: string | null;
  constructor(status: number, message: string, detail: string | null = null, code: string | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    this.code = code;
  }
}

/** Pull a readable message out of FastAPI (`{detail}`) or 02-style (`{error:{message}}`) bodies. */
export function serverMessage(body: unknown): { message: string | null; code: string | null } {
  if (!body || typeof body !== "object") return { message: null, code: null };
  const b = body as { detail?: unknown; error?: { code?: string; message?: string }; message?: string };
  if (b.error && typeof b.error.message === "string") return { message: b.error.message, code: b.error.code ?? null };
  if (typeof b.detail === "string") return { message: b.detail, code: null };
  if (b.detail && typeof b.detail === "object" && !Array.isArray(b.detail)) {
    const d = b.detail as { message?: string; code?: string };
    if (typeof d.message === "string") return { message: d.message, code: d.code ?? null };
  }
  if (Array.isArray(b.detail)) {
    const parts = b.detail.map((e: { loc?: unknown[]; msg?: string }) => `${(e.loc ?? []).slice(1).join(".") || "request"}: ${e.msg ?? "invalid"}`);
    return { message: parts.join("; "), code: "validation" };
  }
  if (typeof b.message === "string") return { message: b.message, code: null };
  return { message: null, code: null };
}

function fallbackReason(status: number): string {
  if (status === 0) return "the server didn't respond. Check your connection and retry; if it keeps failing, the backend may be down.";
  if (status === 401) return "your session has ended. Sign in again.";
  if (status === 403) return "your account isn't allowed to do this.";
  if (status === 404) return "it wasn't found, or it is outside your jurisdiction.";
  if (status === 409) return "someone else changed it first. Reload and try again.";
  if (status === 412) return "it was changed by someone else while you were editing. Reload to see the latest.";
  if (status === 422) return "some of the details weren't accepted. Check the form and try again.";
  if (status === 429) return "too many attempts. Wait a minute and try again.";
  if (status >= 500) return "the server had a problem. Retry in a minute; if it keeps failing, tell the control room.";
  return `the server answered with error ${status}. Retry.`;
}

export type AuthMode = { kind: "session" } | { kind: "pin"; pin: string };

type Hooks = { onUnauthorized?: () => void };

function csrfToken(): string | null {
  try {
    const m = document.cookie.match(/(?:^|;\s*)(?:csrf_token|XSRF-TOKEN)=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : null;
  } catch {
    return null;
  }
}

export function createRequester(auth: AuthMode, hooks: Hooks = {}) {
  return async function request<T>(what: string, path: string, init: RequestInit & { json?: unknown; expected?: number[] } = {}): Promise<T> {
    const method = (init.method ?? "GET").toUpperCase();
    const headers: Record<string, string> = { Accept: "application/json" };
    if (init.json !== undefined) headers["Content-Type"] = "application/json";
    if (auth.kind === "pin") headers["X-Admin-Pin"] = auth.pin;
    if (method !== "GET") {
      const csrf = csrfToken();
      if (csrf) headers["X-CSRF-Token"] = csrf;
    }
    let res: Response;
    try {
      const { json: _json, expected: _expected, ...fetchInit } = init;
      void _json;
      void _expected;
      res = await fetch(`/api${path}`, {
        ...fetchInit,
        method,
        credentials: "same-origin",
        headers: { ...headers, ...((init.headers as Record<string, string>) ?? {}) },
        body: init.json !== undefined ? JSON.stringify(init.json) : init.body,
      });
    } catch (e) {
      console.error(`[console api] ${method} ${path} failed before a response`, e);
      throw new ApiError(0, `Couldn't ${what}: ${fallbackReason(0)}`);
    }
    if (!res.ok) {
      let body: unknown = null;
      try {
        body = await res.json();
      } catch {
        /* non-JSON error page (proxy, crash): use the status-based text */
      }
      const { message, code } = serverMessage(body);
      // `expected` statuses are answers the caller handles (e.g. 404 = feature not offered), not failures to log.
      if (!init.expected?.includes(res.status)) console.error(`[console api] ${method} ${path} → ${res.status}`, body);
      if (res.status === 401 && path !== "/auth/login" && path !== "/auth/me") hooks.onUnauthorized?.();
      const reason = message ? message.replace(/\.?$/, ".") : fallbackReason(res.status);
      throw new ApiError(res.status, `Couldn't ${what}: ${reason}`, message, code);
    }
    if (res.status === 204) return undefined as T;
    try {
      return (await res.json()) as T;
    } catch (e) {
      console.error(`[console api] ${method} ${path} returned a body that isn't JSON`, e);
      throw new ApiError(res.status, `Couldn't ${what}: the server sent a reply the console can't read. Retry; if it keeps happening, the backend and console versions may not match.`);
    }
  };
}

const qs = (p: URLSearchParams) => {
  const s = p.toString().replace(/%2C/gi, ",");
  return s ? `?${s}` : "";
};

const enc = encodeURIComponent;

/** Console sort keys (in the URL) → backend sort values (06: -created_at, created_at, sla, -priority, -updated_at). */
export function apiSort(sort: string | undefined): string {
  switch (sort) {
    case "-created":
      return "created_at"; // oldest first = largest age first
    case "created":
      return "-created_at";
    case "-priority":
    case "priority":
      return "-priority";
    default:
      return "sla"; // breached first, then due soonest, then priority, then oldest
  }
}

/** What this backend build supports (endpoints missing in 06-api-as-built are switched off in the UI). */
export const CAPABILITIES: Capabilities = {
  pinLogin: false,
  scheduleCall: false,
  askSaathi: false,
  sendBack: false,
  cancelCall: false,
  liveCallStates: false,
  officerList: false,
  followupRuleList: false,
};

const OPEN = ["new", "acknowledged", "in_progress", "escalated"] as const;
const BRIDGE_TERMINAL = ["completed", "officer_no_answer", "citizen_no_answer", "failed", "rejected", "cancelled", "not_sent"];

function notOffered(what: string): never {
  throw new ApiError(501, `Couldn't ${what}: this server version doesn't offer it yet. Ask the control room to update the backend.`);
}

export function createConsoleApi(auth: AuthMode, hooks: Hooks = {}) {
  const req = createRequester(auth, hooks);
  const statParams = (f: Filters, extra: Record<string, string> = {}) => {
    const p = toApiParams(f, { fallbackRange: "30d" });
    if (p.has("office")) {
      p.set("office_id", p.get("office")!);
      p.delete("office");
    }
    for (const [k, v] of Object.entries(extra)) p.set(k, v);
    return qs(p);
  };
  const stats = (what: string, path: string, f: Filters, extra: Record<string, string> = {}) =>
    req<unknown>(what, `/v2/stats/${path}${statParams(f, extra)}`);
  const detailRaw = (ticket: string) => req<unknown>(`load complaint ${ticket}`, `/v2/complaints/${enc(ticket)}`);
  const complaints = (f: Filters, limit = 20, sort?: string) => {
    const p = toApiParams(f);
    if (p.has("office")) {
      p.set("office_id", p.get("office")!);
      p.delete("office");
    }
    p.set("sort", sort ?? apiSort(f.sort));
    p.set("limit", String(limit));
    p.set("offset", String(((f.page ?? 1) - 1) * limit));
    return req<unknown>("load complaints", `/v2/complaints${qs(p)}`).then(adaptPage);
  };
  const post = (what: string, path: string, json: unknown) => req<unknown>(what, path, { method: "POST", json });

  return {
    auth,
    capabilities: CAPABILITIES,
    // ---------------------------------------------------------------- session
    me: () => req<unknown>("load your account", "/auth/me").then(adaptMe),
    logout: () => req<void>("sign out", "/auth/logout", { method: "POST" }),

    // ---------------------------------------------------------------- reference data
    departments: () => req<unknown>("load departments", "/v2/departments").then(adaptDepartments),
    states: () => req<unknown>("load the list of states", "/v2/geo/states").then(adaptNamed),
    districts: (state: number) => req<unknown>(`load districts for state ${state}`, `/v2/geo/districts?state=${state}`).then(adaptNamed),
    areas: (district: number) => req<unknown>(`load areas for district ${district}`, `/v2/geo/areas?district=${district}`).then(adaptNamed),

    // ---------------------------------------------------------------- complaints
    complaints: (f: Filters, limit = 20) => complaints(f, limit),
    /** Option counts use exactly the list's filters (no implied 30-day window), so a count = what picking it gives. */
    facets: (f: Filters) => {
      const p = toApiParams(f);
      if (p.has("office")) {
        p.set("office_id", p.get("office")!);
        p.delete("office");
      }
      return req<Facets>("load filter counts", `/v2/stats/facets${qs(p)}`);
    },
    /** Exact per-option SLA counts: the list total for each option, with every other filter applied. */
    slaCounts: async (f: Filters): Promise<Record<string, number>> => {
      const opts = ["on_track", "due_soon", "due_today", "breached"] as const;
      const totals = await Promise.all(opts.map((sla) => complaints({ ...f, sla, page: undefined }, 1).then((r) => r.total)));
      return Object.fromEntries(opts.map((o, i) => [o, totals[i]]));
    },
    complaint: (ticket: string) => detailRaw(ticket).then(adaptDetail),
    acknowledge: (ticket: string) => post(`acknowledge ${ticket}`, `/v2/complaints/${enc(ticket)}/acknowledge`, {}).then(adaptDetail),
    changeStatus: (ticket: string, status: Status, note: string, citizenVisible: boolean) =>
      post(`change the status of ${ticket}`, `/v2/complaints/${enc(ticket)}/status`, { status, note: note || "Status updated", citizen_visible: citizenVisible }).then(adaptDetail),
    resolve: (ticket: string, note: string) => post(`mark ${ticket} resolved`, `/v2/complaints/${enc(ticket)}/resolve`, { resolution_note: note }).then(adaptDetail),
    addNote: (ticket: string, text: string, visibility: "internal" | "citizen") =>
      post(`save the note on ${ticket}`, `/v2/complaints/${enc(ticket)}/notes`, { text, visibility }),
    assignableOfficers: (ticket: string) =>
      req<unknown>(`load officers who can take ${ticket}`, `/v2/complaints/${enc(ticket)}/assignable-officers`).then((r) => adaptOfficers(r).items),
    reassign: (ticket: string, userId: string, reason: string) =>
      post(`reassign ${ticket}`, `/v2/complaints/${enc(ticket)}/assignees`, { user_id: userId, role: "lead", reason }).then(adaptDetail),
    sendBack: (ticket: string, _reason: string): Promise<ComplaintDetail> => notOffered(`send ${ticket} back to the office head`),
    /** Legacy route keyed by the numeric id (no v2 route in this build). */
    escalationDraft: (ticket: string, id?: number) =>
      id == null
        ? notOffered(`prepare the escalation draft for ${ticket}`)
        : post(`prepare the escalation draft for ${ticket}`, `/complaints/${id}/escalation-draft`, {}).then(adaptDraft),
    escalate: (ticket: string, reason: string) => post(`escalate ${ticket}`, `/v2/complaints/${enc(ticket)}/escalate`, { reason }).then(adaptDetail),
    askSaathiToCall: (ticket: string): Promise<{ message?: string }> => notOffered(`ask Saathi to call the citizen for ${ticket}`),

    // ---------------------------------------------------------------- masked calling
    callCitizen: (ticket: string, reason?: string) =>
      req<CallBridge>(`call the citizen for ${ticket}`, `/complaints/${enc(ticket)}/call-citizen`, { method: "POST", json: reason ? { reason } : {} }),
    /** No bridge-status route in this build: read the bridge's row from the complaint timeline. */
    callBridge: async (id: string, ticket?: string): Promise<CallBridge> => {
      if (!ticket) return notOffered("check the call status");
      const b = bridgeStatusFromDetail(await detailRaw(ticket), id);
      const status = (b?.status ?? "dialing_officer") as BridgeStatus;
      return {
        call_bridge_id: id,
        status: status === ("not_sent" as BridgeStatus) ? "failed" : status,
        failure_reason: BRIDGE_TERMINAL.includes(status) ? b?.detail : null,
        duration_s: b?.detail && /^\d+ s$/.test(b.detail) ? Number(b.detail.split(" ")[0]) : null,
      };
    },
    cancelCall: (_id: string): Promise<CallBridge> => notOffered("cancel the call"),
    scheduleCall: (ticket: string, _at: string): Promise<{ scheduled_at: string }> => notOffered(`schedule a call for ${ticket}`),

    // ---------------------------------------------------------------- officer home (built from the list endpoint)
    officerHome: async (): Promise<OfficerHome> => {
      const page = await complaints({ ...EMPTY_FILTERS, assigned: "me", status: [...OPEN] }, 200, "sla");
      return { escalated: page.items.filter((c) => c.status === "escalated"), counts: null as unknown as OfficerHome["counts"], items: page.items };
    },

    // ---------------------------------------------------------------- stats (overview)
    summary: (f: Filters) => stats("load the headline numbers", "summary", f).then(adaptSummary),
    regions: (f: Filters, dim: "state" | "district" | "area") => stats(`load the ${dim} breakdown`, "by", f, { dim, live: "true" }).then(adaptRegions),
    heat: (f: Filters, rows: "state" | "district") => stats("load the department heat table", "matrix", f, { rows }).then(adaptMatrix),
    trend: (f: Filters) => {
      const r = effectiveRange(f, new Date(), "30d");
      const days = r.from && r.to ? Math.min(180, Math.max(1, Math.round((Date.parse(r.to) - Date.parse(r.from)) / 86_400_000) + 1)) : 30;
      return stats("load the daily trend", "trend", f, { days: String(days) }).then(adaptTrend);
    },
    topProblems: (f: Filters) => stats("load the top problems", "top-subcategories", f).then(adaptTop),
    offices: (f: Filters, rank: "count" | "rate") => stats("load offices needing attention", "offices", f, { rank }).then(adaptOffices),
    followups: (f: Filters) => stats("load follow-up effectiveness", "followups", f).then(adaptFollowupStats),
    /** No live-call feed in this build: the latest voice filings in the current geography/department stand in. */
    liveCalls: (f: Filters = EMPTY_FILTERS) =>
      complaints({ ...EMPTY_FILTERS, state: f.state, district: f.district, area: f.area, dept: f.dept, source: ["voice"] }, 20, "-created_at").then(liveFromRecentVoice),

    // ---------------------------------------------------------------- settings (read-only lists)
    officeList: () => req<unknown>("load offices", "/v2/offices").then(adaptOfficeList),
    users: (): Promise<OfficerAccount[]> => notOffered("load the officer list"),
    followupRules: (): Promise<FollowupRule[]> => notOffered("load the follow-up rules"),
  };
}

export type ConsoleApi = ReturnType<typeof createConsoleApi>;

// ---------------------------------------------------------------- unauthenticated calls (login page)

const anon = createRequester({ kind: "session" });

export const authApi = {
  /**
   * PIN mode is only offered when the backend says so. This build has no /auth/config, and probing the PIN route
   * would count as a failed PIN attempt (lockout), so a 404 here means "PIN option hidden".
   */
  config: async (): Promise<AuthConfig> => {
    try {
      return await anon<AuthConfig>("check how to sign in", "/auth/config", { expected: [404, 405] });
    } catch (e) {
      if (e instanceof ApiError && (e.status === 404 || e.status === 405)) return { pin_login_enabled: false };
      throw e;
    }
  },
  me: () => anon<unknown>("load your account", "/auth/me").then(adaptMe),
  /** The backend field is `email`; it also accepts the bare demo handle (before @shikayat.demo). */
  login: (username: string, password: string) =>
    anon<unknown>("sign in", "/auth/login", { method: "POST", json: { email: username, password } }).then((r) =>
      r && typeof r === "object" && "otp_challenge_id" in r ? (r as LoginResult) : adaptMe(r),
    ),
  otp: (challengeId: string, code: string) =>
    anon<unknown>("check the code", "/auth/otp", { method: "POST", json: { otp_challenge_id: challengeId, code } }).then((r) =>
      r && typeof r === "object" && "otp_challenge_id" in r ? (r as LoginResult) : adaptMe(r),
    ),
  /** Legacy shared PIN (only offered when the backend reports PIN mode is on). */
  pinMe: (pin: string) => createRequester({ kind: "pin", pin })<unknown>("sign in with the admin PIN", "/auth/me").then(adaptMe),
};

/** `/auth/login` may return the user directly or wrapped in `{me}`; both mean "signed in". */
export function loginMe(r: LoginResult | Me): Me | null {
  if ("otp_challenge_id" in r) return null;
  if ("me" in r) return r.me;
  return r as Me;
}
