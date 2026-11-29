// Global filter state. The URL is the state (03 §4): parse ⇄ serialise are exact inverses for every key.
import type { Priority, SlaFilter, Source, Status } from "../api/types";
import { PRIORITIES, SLA_FILTERS, SOURCES, STATUSES } from "../api/types";
import { istDate } from "./format";

export type DatePreset = "today" | "7d" | "30d" | "month" | "fy";
export const DATE_PRESETS: DatePreset[] = ["today", "7d", "30d", "month", "fy"];

export type Filters = {
  state?: number;
  district?: number;
  area?: number;
  dept: string[];
  /** Subcategory code (e.g. "outage"), set by Top problems. */
  sub?: string;
  status: Status[];
  priority: Priority[];
  sla?: SlaFilter;
  /** IST calendar days, inclusive. */
  from?: string;
  to?: string;
  range?: DatePreset;
  dateField?: "created" | "resolved";
  lang: string[];
  source: Source[];
  q?: string;
  assigned?: "me";
  /** Complaints whose citizen-update calls are due / delivered / failed (all-time). */
  callback?: "due" | "delivered" | "failed";
  office?: number;
  sort?: string;
  page?: number;
};

export const EMPTY_FILTERS: Filters = { dept: [], status: [], priority: [], lang: [], source: [] };

const int = (v: string | null) => {
  if (v == null || v === "") return undefined;
  const n = Number(v);
  return Number.isInteger(n) && n > 0 ? n : undefined;
};
const list = (v: string | null) => (v ? v.split(",").map((s) => s.trim()).filter(Boolean) : []);
const oneOf = <T extends string>(allowed: readonly T[], v: string | null) => (v && (allowed as readonly string[]).includes(v) ? (v as T) : undefined);
const listOf = <T extends string>(allowed: readonly T[], v: string | null) => list(v).filter((x): x is T => (allowed as readonly string[]).includes(x));
const day = (v: string | null) => (v && /^\d{4}-\d{2}-\d{2}$/.test(v) ? v : undefined);

/** Unknown values are dropped, so a hand-edited URL can't put the UI in an impossible state. */
export function parseFilters(search: string | URLSearchParams): Filters {
  const p = typeof search === "string" ? new URLSearchParams(search) : search;
  const f: Filters = {
    state: int(p.get("state")),
    district: int(p.get("district")),
    area: int(p.get("area")),
    dept: list(p.get("dept")),
    sub: /^[a-z0-9_]{1,40}$/.test(p.get("subcategory") ?? "") ? p.get("subcategory")! : undefined,
    status: listOf(STATUSES, p.get("status")),
    priority: listOf(PRIORITIES, p.get("priority")),
    sla: oneOf(SLA_FILTERS, p.get("sla")),
    from: day(p.get("from")),
    to: day(p.get("to")),
    range: oneOf(DATE_PRESETS, p.get("range")),
    dateField: oneOf(["created", "resolved"] as const, p.get("date_field")),
    lang: list(p.get("lang")),
    source: listOf(SOURCES, p.get("source")),
    q: p.get("q")?.trim() || undefined,
    assigned: p.get("assigned") === "me" ? "me" : undefined,
    callback: oneOf(["due", "delivered", "failed"] as const, p.get("callback")),
    office: int(p.get("office")),
    sort: p.get("sort") || undefined,
    page: int(p.get("page")),
  };
  // Geography is a cascade: a district without its state (or an area without its district) is meaningless.
  if (!f.state) {
    f.district = undefined;
    f.area = undefined;
  }
  if (!f.district) f.area = undefined;
  return f;
}

/** Stable key order so equal filters give equal URLs (and Back/Forward works as expected). */
export function serializeFilters(f: Filters): string {
  const p = new URLSearchParams();
  const set = (k: string, v: string | number | undefined) => {
    if (v !== undefined && v !== "") p.set(k, String(v));
  };
  set("state", f.state);
  set("district", f.state ? f.district : undefined);
  set("area", f.state && f.district ? f.area : undefined);
  if (f.dept.length) p.set("dept", f.dept.join(","));
  set("subcategory", f.sub);
  if (f.status.length) p.set("status", f.status.join(","));
  if (f.priority.length) p.set("priority", f.priority.join(","));
  set("sla", f.sla);
  set("range", f.range);
  set("from", f.range ? undefined : f.from);
  set("to", f.range ? undefined : f.to);
  set("date_field", f.dateField === "resolved" ? "resolved" : undefined);
  if (f.lang.length) p.set("lang", f.lang.join(","));
  if (f.source.length) p.set("source", f.source.join(","));
  set("q", f.q);
  set("assigned", f.assigned);
  set("callback", f.callback);
  set("office", f.office);
  set("sort", f.sort);
  set("page", f.page && f.page > 1 ? f.page : undefined);
  // Commas are legal in a query string; keeping them literal makes shared URLs readable (dept=electricity,water).
  return p.toString().replace(/%2C/gi, ",");
}

export const withFilters = (path: string, f: Filters) => {
  const s = serializeFilters(f);
  return s ? `${path}?${s}` : path;
};

/** Change filters: any change other than the page itself goes back to page 1. */
export function updateFilters(f: Filters, patch: Partial<Filters>): Filters {
  const next: Filters = { ...f, ...patch };
  if (!("page" in patch)) next.page = undefined;
  if ("state" in patch && patch.state !== f.state) {
    next.district = undefined;
    next.area = undefined;
  }
  if ("district" in patch && patch.district !== f.district) next.area = undefined;
  if (("from" in patch || "to" in patch) && !("range" in patch)) next.range = undefined;
  if ("range" in patch && patch.range) {
    next.from = undefined;
    next.to = undefined;
  }
  return next;
}

/** Drill-downs add to the active filters and never replace the others (03 §4). */
export function drill(f: Filters, patch: Pick<Filters, "state" | "district" | "area"> & { dept?: string }): Filters {
  let next: Filters = { ...f, page: undefined };
  if (patch.state !== undefined && patch.state !== next.state) next = { ...next, state: patch.state, district: undefined, area: undefined };
  if (patch.district !== undefined && patch.district !== next.district) next = { ...next, district: patch.district, area: undefined };
  if (patch.area !== undefined) next.area = patch.area;
  if (patch.dept && !next.dept.includes(patch.dept)) next.dept = [...next.dept, patch.dept];
  return next;
}

export function activeCount(f: Filters): number {
  return serializeFilters({ ...f, sort: undefined, page: undefined }).split("&").filter(Boolean).length;
}

/** The IST day range a filter set means. `fallback` applies when the URL has no date (the overview uses 30 d). */
export function effectiveRange(f: Filters, now = new Date(), fallback?: DatePreset): { from?: string; to?: string } {
  const preset = f.range ?? (f.from || f.to ? undefined : fallback);
  if (!preset) return { from: f.from, to: f.to };
  const today = istDate(now);
  const back = (days: number) => istDate(new Date(now.getTime() - days * 86_400_000));
  switch (preset) {
    case "today":
      return { from: today, to: today };
    case "7d":
      return { from: back(6), to: today };
    case "30d":
      return { from: back(29), to: today };
    case "month":
      return { from: `${today.slice(0, 8)}01`, to: today };
    case "fy": {
      const [y, m] = today.split("-").map(Number);
      return { from: `${m >= 4 ? y : y - 1}-04-01`, to: today };
    }
  }
}

/** Filters → query string for /api/v2 endpoints (names follow 02 §4.1). */
export function toApiParams(f: Filters, opts: { now?: Date; fallbackRange?: DatePreset } = {}): URLSearchParams {
  const p = new URLSearchParams();
  if (f.state) p.set("state", String(f.state));
  if (f.district) p.set("district", String(f.district));
  if (f.area) p.set("area", String(f.area));
  if (f.dept.length) p.set("department", f.dept.join(","));
  if (f.sub) p.set("subcategory", f.sub);
  if (f.status.length) p.set("status", f.status.join(","));
  if (f.priority.length) p.set("priority", f.priority.join(","));
  if (f.sla) p.set("sla", f.sla);
  const r = effectiveRange(f, opts.now, opts.fallbackRange);
  if (r.from) p.set("from", r.from);
  if (r.to) p.set("to", r.to);
  if (f.dateField === "resolved") p.set("date_field", "resolved");
  if (f.lang.length) p.set("language", f.lang.join(","));
  if (f.source.length) p.set("source", f.source.join(","));
  if (f.q) p.set("q", f.q);
  if (f.assigned) p.set("assigned", f.assigned);
  if (f.callback) p.set("callback", f.callback);
  if (f.office) p.set("office", String(f.office));
  return p;
}
