// SLA chip state (03 §5.1) and the citizen-call window (09:00–20:00 IST).
import type { ComplaintRow } from "../api/types";
import { TERMINAL_STATUSES } from "../api/types";
import { formatSpan, istClock, istDate } from "./format";
import type { T } from "./i18n";

export type SlaState = "on_track" | "due_soon" | "breached" | "met" | "missed" | "none";
export type SlaInfo = { state: SlaState; icon: string; text: string; msLeft: number | null };

const DAY_MS = 86_400_000;

export function slaState(c: Pick<ComplaintRow, "status" | "sla_due_at" | "created_at" | "resolved_at" | "sla_breached_at">, now: Date): { state: SlaState; msLeft: number | null } {
  const server = (c as { sla_state?: SlaState | null }).sla_state;
  if (server === "met" || server === "missed") return { state: server, msLeft: null };
  if (!c.sla_due_at) return { state: "none", msLeft: null };
  if (server === "breached" || server === "due_soon" || server === "on_track") return { state: server, msLeft: new Date(c.sla_due_at).getTime() - now.getTime() };
  const due = new Date(c.sla_due_at).getTime();
  if (TERMINAL_STATUSES.includes(c.status)) {
    if (c.resolved_at) return { state: new Date(c.resolved_at).getTime() <= due ? "met" : "missed", msLeft: null };
    return { state: c.sla_breached_at ? "missed" : "met", msLeft: null };
  }
  const left = due - now.getTime();
  if (left < 0) return { state: "breached", msLeft: left };
  const total = due - new Date(c.created_at).getTime();
  if (left <= total * 0.25 || left < DAY_MS) return { state: "due_soon", msLeft: left };
  return { state: "on_track", msLeft: left };
}

export function slaInfo(c: Parameters<typeof slaState>[0], now: Date, t: T, lang: "en" | "hi" = "en"): SlaInfo {
  const { state, msLeft } = slaState(c, now);
  switch (state) {
    case "breached":
      return { state, msLeft, icon: "⚠", text: t("sla.overdue", { span: formatSpan(-(msLeft ?? 0), lang) }) };
    case "due_soon":
    case "on_track":
      return { state, msLeft, icon: "⏱", text: t("sla.left", { span: formatSpan(msLeft ?? 0, lang) }) };
    case "met":
      return { state, msLeft, icon: "✓", text: t("sla.met") };
    case "missed":
      return { state, msLeft, icon: "✗", text: t("sla.missed") };
    default:
      return { state, msLeft, icon: "–", text: t("sla.none") };
  }
}

/** Is `due` later today in IST (for the "Due today" bucket)? */
export const dueTodayIst = (dueIso: string | null | undefined, now: Date) =>
  !!dueIso && new Date(dueIso).getTime() >= now.getTime() && istDate(new Date(dueIso)) === istDate(now);

export type CallWindow = { start: string; end: string };
export const DEFAULT_WINDOW: CallWindow = { start: "09:00", end: "20:00" };

const mins = (hhmm: string) => {
  const [h, m] = hhmm.split(":").map(Number);
  return h * 60 + (m || 0);
};

/** Inside the allowed citizen-call hours (IST)? Returns when the next window opens if not. */
export function callWindowState(now: Date, w: CallWindow = DEFAULT_WINDOW): { open: boolean; nextOpens: "today" | "tomorrow" | null; nowText: string } {
  const { h, m } = istClock(now);
  const t = h * 60 + m;
  const nowText = `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")} IST`;
  if (t >= mins(w.start) && t < mins(w.end)) return { open: true, nextOpens: null, nowText };
  return { open: false, nextOpens: t < mins(w.start) ? "today" : "tomorrow", nowText };
}

/** The next moment the call window is open: 09:00 IST today or tomorrow, as an ISO string. */
export function nextWindowStart(now: Date, w: CallWindow = DEFAULT_WINDOW): string {
  const s = callWindowState(now, w);
  const base = s.nextOpens === "tomorrow" ? new Date(now.getTime() + DAY_MS) : now;
  return new Date(`${istDate(base)}T${w.start}:00+05:30`).toISOString();
}

/** A retry time in IST: "in1h", "evening" (18:00 today or tomorrow), "tomorrow" (10:00). */
export function retryAt(kind: "in1h" | "evening" | "tomorrow", now: Date): string {
  if (kind === "in1h") return new Date(now.getTime() + 3_600_000).toISOString();
  if (kind === "evening") {
    const today18 = new Date(`${istDate(now)}T18:00:00+05:30`);
    return (today18.getTime() > now.getTime() ? today18 : new Date(today18.getTime() + DAY_MS)).toISOString();
  }
  return new Date(`${istDate(new Date(now.getTime() + DAY_MS))}T10:00:00+05:30`).toISOString();
}
