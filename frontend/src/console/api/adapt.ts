// Adapters: backend JSON (as built, see docs/plan/06-api-as-built.md) → the console's own types.
// Pages never read raw backend fields; when the backend shape changes, only this file changes.
/* eslint-disable @typescript-eslint/no-explicit-any */
import { titleCase } from "../lib/format";
import type {
  ComplaintDetail,
  ComplaintPage,
  ComplaintRow,
  Department,
  EscalationDraft,
  FollowupStats,
  FollowupStep,
  HeatRow,
  LiveFeed,
  Me,
  Named,
  Office,
  OfficeLeader,
  OfficerOption,
  RegionRow,
  StatsSummary,
  TimelineEvent,
  TimelineKind,
  TopProblem,
  TrendPoint,
  TranscriptTurn,
} from "./types";

type Raw = any;

const arr = (r: Raw): Raw[] => (Array.isArray(r) ? r : Array.isArray(r?.items) ? r.items : []);
const num = (v: unknown): number | null => (v == null || v === "" || Number.isNaN(Number(v)) ? null : Number(v));
/** "+91 ••••• ••457" or "4457" → "457"/"4457" (digits only). Never more than the last 4. */
export const lastDigits = (v: unknown): string | null => {
  const d = String(v ?? "").replace(/\D/g, "");
  const tail = d.startsWith("91") && d.length > 4 ? d.slice(2) : d;
  return tail ? tail.slice(-4) : null;
};
const named = (o: Raw): string | null => (o == null ? null : typeof o === "string" ? o : (o.name_en ?? o.name ?? o.label_en ?? null));

export function adaptMe(r: Raw): Me {
  return {
    id: r.user_id ?? r.id ?? (r.via === "pin" ? "pin-admin" : "unknown"),
    name: r.name ?? "Officer",
    username: r.email ?? r.username ?? null,
    role: r.role,
    designation: r.designation ?? null,
    language: r.language === "hi" || r.language === "en" ? r.language : null,
    is_supervisor: r.is_supervisor ?? r.is_office_head ?? r.role !== "officer",
    phone_last4: r.phone_last4 ?? lastDigits(r.phone_masked),
    office: r.office ? { id: r.office.id, name: named(r.office) ?? "" } : null,
    scopes: arr(r.scopes).map((s: Raw) => ({
      department_code: s.department_code ?? null,
      department_name: s.department_name ?? null,
      level: s.level,
      state_code: s.state_code ?? null,
      state_name: s.state_name ?? null,
      district_code: s.district_code ?? null,
      district_name: s.district_name ?? null,
      area_code: s.area_code ?? (Array.isArray(s.area_codes) && s.area_codes.length === 1 ? s.area_codes[0] : null),
      area_name: s.area_name ?? (Array.isArray(s.area_names) && s.area_names.length ? s.area_names.join(", ") : null),
      area_codes: Array.isArray(s.area_codes) ? s.area_codes.map(Number) : s.area_code != null ? [Number(s.area_code)] : [],
    })),
  };
}

export const adaptNamed = (r: Raw): Named[] => arr(r).map((x) => ({ code: x.code, name: named(x) ?? String(x.code), name_hi: x.name_hi ?? null }));

export const adaptDepartments = (r: Raw): Department[] =>
  arr(r).map((d) => ({
    code: d.code,
    name_en: d.name_en,
    name_hi: d.name_hi ?? null,
    short: d.code3 ?? d.short ?? null,
    helpline: d.helpline ?? null,
    default_sla_hours: d.default_sla_hours ?? null,
    active: d.active,
    subcategories: arr(d.subcategories).map((s) => ({ code: s.code, name_en: s.name_en ?? s.label_en, name_hi: s.name_hi ?? s.label_hi ?? null })),
  }));

const SLA_STATES = ["on_track", "due_soon", "breached", "met", "missed"];

export function adaptRow(r: Raw): ComplaintRow {
  const dept = r.department;
  const sub = r.subcategory;
  return {
    id: r.id,
    ticket_id: r.ticket_id,
    department_code: typeof dept === "string" ? dept : (dept?.code ?? r.department_code ?? "general"),
    department_name: typeof dept === "object" ? (dept?.name_en ?? null) : null,
    subcategory: typeof sub === "string" ? sub : (sub?.code ?? null),
    subcategory_name: typeof sub === "object" ? (sub?.label_en ?? null) : null,
    subcategory_name_hi: typeof sub === "object" ? (sub?.label_hi ?? null) : null,
    department_name_hi: typeof dept === "object" ? (dept?.name_hi ?? null) : null,
    summary_en: r.summary_en ?? r.summary ?? null,
    description: r.description_original ?? r.description ?? null,
    status: r.status,
    priority: r.priority,
    state_code: r.state?.code ?? r.state_code ?? null,
    state_name: named(r.state) ?? r.state_name ?? null,
    district_code: r.district?.code ?? r.district_code ?? null,
    district_name: named(r.district) ?? r.district_name ?? null,
    area_code: r.area?.code ?? r.area_code ?? null,
    area_name: named(r.area) ?? r.area_name ?? null,
    state_name_hi: r.state?.name_hi ?? null,
    district_name_hi: r.district?.name_hi ?? null,
    area_name_hi: r.area?.name_hi ?? null,
    location_text: r.location_text ?? null,
    landmark_text: r.landmark ?? r.landmark_text ?? null,
    language: r.language ?? null,
    source: r.source ?? null,
    created_at: r.created_at,
    updated_at: r.updated_at ?? null,
    sla_due_at: r.sla_due_at ?? r.deadlines?.sla_due_at ?? null,
    sla_breached_at: r.sla_breached_at ?? r.deadlines?.sla_breached_at ?? null,
    sla_state: SLA_STATES.includes(r.sla_state) ? r.sla_state : null,
    resolved_at: r.resolved_at ?? r.deadlines?.resolved_at ?? null,
    assignee: r.assignee ? { id: r.assignee.user_id ?? r.assignee.id, name: r.assignee.name, designation: r.assignee.designation ?? null } : null,
    last_callback: r.last_callback ?? null,
    caller_phone_last4: r.caller_phone_last4 ?? lastDigits(r.caller_phone_masked),
    can_call: r.can_call,
    reminders_count: r.reminders_count ?? null,
    last_reminder: r.last_reminder ?? null,
  };
}

export const adaptPage = (r: Raw): ComplaintPage => ({ items: arr(r).map(adaptRow), total: r.total ?? arr(r).length, limit: r.limit ?? 20, offset: r.offset ?? 0 });

const KIND: Record<string, TimelineKind> = {
  created: "created",
  status: "status",
  priority: "priority",
  note: "note",
  assignment: "assignment",
  citizen_followup: "citizen_followup",
  call: "call",
  officer_call: "call",
  notification: "sms",
  followup: "followup",
  sla_breach: "sla",
  escalation: "escalation",
};

export function adaptTimeline(items: Raw[]): TimelineEvent[] {
  return items.map((e, i) => {
    const kind = KIND[e.kind] ?? "status";
    const title: string = e.title ?? e.text ?? "";
    const detail: string | null = e.detail ?? null;
    return {
      id: e.id ?? e.call_bridge_id ?? e.provider_call_id ?? i,
      at: e.at,
      kind,
      actor_name: e.actor ?? e.actor_name ?? null,
      // Status rows are rebuilt from old/new on the page, so only the reason rides along.
      text: kind === "status" ? null : detail && kind !== "note" ? `${title} · ${detail}` : kind === "note" ? detail : title,
      old_status: e.old_status ?? null,
      new_status: e.new_status ?? null,
      reason: kind === "status" || kind === "created" ? detail : null,
      visibility: e.visibility ?? null,
      has_recording: !!e.recording_available,
      title: e.title ?? null,
      detail,
      trigger: e.trigger ?? null,
      channel: e.channel ?? null,
      target_name: e.target_name ?? null,
      target_level: e.target_level ?? e.level ?? null,
      delivery: e.status ?? e.bridge_status ?? null,
      outcome: e.outcome ?? (e.kind === "followup" && detail && /^(delivered|answered|no_answer|failed|read)$/.test(detail) ? detail : null),
      simulated: !!e.simulated,
      task_id: e.task_id ?? null,
      step: e.step ?? null,
      user_name: e.user_name ?? null,
      action: e.action ?? null,
      call_kind: e.call_kind ?? (e.kind === "officer_call" ? "officer_bridge" : null),
      call_status: e.call_status ?? e.bridge_status ?? null,
      duration_s: e.duration_s != null ? Number(e.duration_s) : null,
      failure_reason: e.failure_reason ?? null,
    };
  });
}

function adaptFollowups(tasks: Raw[], timeline: Raw[]): FollowupStep[] {
  return tasks.map((t) => ({
    rung: String(t.id),
    label: titleCase(t.trigger),
    person_name: null,
    state: t.status === "open" ? "current" : "done",
    attempts: timeline
      .filter((e) => e.kind === "followup" && String(e.title ?? "").includes(`(${t.trigger})`))
      .map((e) => ({ channel: String(e.title).match(/ by (\w+)/)?.[1] ?? "reminder", at: e.at, outcome: e.status ?? null })),
    due_at: t.status === "open" ? (t.next_step_at ?? null) : null,
  }));
}

export function adaptDetail(r: Raw): ComplaintDetail {
  const base = adaptRow(r);
  const timelineRaw: Raw[] = arr(r.timeline);
  const transcripts: Raw[] = arr(r.transcripts);
  const turns: TranscriptTurn[] = transcripts.flatMap((t) =>
    Array.isArray(t.transcript)
      ? t.transcript.map((x: Raw) => ({ speaker: x.speaker ?? x.role ?? "agent", text: x.text ?? x.content ?? "", text_en: x.text_en ?? null, t: num(x.t ?? x.start) }))
      : typeof t.transcript === "string"
        ? [{ speaker: "agent", text: t.transcript }]
        : [],
  );
  const inbound = transcripts[0];
  const lead = arr(r.assignees).find((a) => a.role === "lead");
  const officerCalls = timelineRaw.filter((e) => e.kind === "officer_call");
  const lastCall = officerCalls[officerCalls.length - 1];
  return {
    ...base,
    description: r.description_original ?? r.description ?? null,
    citizen_name: r.citizen_name ?? null,
    pincode: r.pincode ?? null,
    fields: r.fields ?? null,
    transcript: turns,
    recording_url: r.recording_url ?? null,
    recording_available: transcripts.some((t) => t.recording_available),
    call_started_at: inbound?.at ?? null,
    call_duration_s: inbound?.duration_s ?? null,
    office: r.office ? { id: r.office.id, name: named(r.office) ?? "" } : null,
    assignment_reason: lead?.reason ?? null,
    assignee: base.assignee ?? (lead ? { id: lead.user_id, name: lead.name, designation: lead.designation } : null),
    allowed_transitions: arr(r.allowed_transitions),
    earlier_complaints_count: r.earlier_complaints_from_caller ?? r.earlier_complaints_count ?? 0,
    timeline: adaptTimeline(timelineRaw),
    followups: adaptFollowups(arr(r.followups), timelineRaw),
    responsible_now: lead?.name ?? null,
    can_reassign: r.can_reassign,
    call:
      r.call && typeof r.call === "object"
        ? r.call
        : {
            can_call: !!r.can_call,
            blocked_reason: r.can_call ? null : "disabled",
            blocked_message: r.can_call ? null : (r.call_disabled_reason ?? null),
            last_call: lastCall ? { at: lastCall.at, outcome: String(lastCall.title ?? "").split(" · ").pop() ?? "" } : null,
          },
  };
}

/** The bridge status lives in the complaint timeline ("… called the citizen · <status>") in this backend build. */
export function bridgeStatusFromDetail(r: Raw, bridgeId: string): { status: string; detail: string | null } | null {
  const e = arr(r.timeline).find((x) => x.kind === "officer_call" && x.call_bridge_id === bridgeId);
  if (!e) return null;
  return { status: String(e.title ?? "").split(" · ").pop() ?? "requested", detail: e.detail ?? null };
}

export const adaptOfficers = (r: Raw): { items: OfficerOption[]; canReassign: boolean | null } => ({
  items: arr(r).map((o) => ({ id: o.user_id ?? o.id, name: o.name, designation: o.designation ?? null, open_count: o.open_count ?? o.open_load ?? undefined, late_count: o.late_count ?? undefined })),
  canReassign: r?.can_reassign ?? null,
});

export const adaptDraft = (r: Raw): EscalationDraft => ({
  subject: r.subject ?? r.draft_subject ?? "",
  recipient: r.recipient ?? "",
  body: r.body ?? r.draft_body ?? "",
  requested_action: r.requested_action ?? null,
  next_rung: r.next_rung ?? null,
});

const kpi = (k: Raw, spark?: number[] | null) => ({ value: num(k?.value), prev: num(k?.previous ?? k?.prev), spark: spark ?? null });

export function adaptSummary(r: Raw): StatsSummary {
  if (r?.open && !r?.kpis) return r as StatsSummary; // already in console shape
  const k = r.kpis ?? {};
  const spark = arr(r.sparkline);
  const created = spark.map((d) => Number(d.created ?? 0));
  const resolved = spark.map((d) => Number(d.resolved ?? 0));
  return {
    total: num(k.created_in_period?.value) ?? 0,
    open: kpi(k.open),
    new_today: kpi(k.new_today, created),
    sla_breached: { ...kpi(k.sla_breached), breach_rate: num(k.sla_breached?.breach_rate), breach_rate_prev: num(k.sla_breached?.previous_breach_rate) },
    median_resolve_hours: { ...kpi(k.median_resolution_hours ?? k.median_resolve_hours), p90: num((k.median_resolution_hours ?? k.median_resolve_hours)?.p90) },
    callback_success: { ...kpi(k.callback_success), complaints_with_update_rate: num(k.callback_success?.complaints_with_update_rate) },
    resolution_rate: { ...kpi(k.resolution_rate, resolved), rejection_rate: num(k.resolution_rate?.rejection_rate) },
  };
}

export const adaptRegions = (r: Raw): RegionRow[] =>
  arr(r)
    .filter((x) => x.key != null && x.key !== "None")
    .map((x) => ({
      code: Number(x.key ?? x.code),
      name: x.label_en ?? x.name ?? String(x.key),
      total: Number(x.total ?? 0),
      open: Number(x.open ?? 0),
      breached_open: Number(x.breached_open ?? 0),
      breach_rate: num(x.breach_rate),
      median_resolve_hours: num(x.median_resolution_hours ?? x.median_resolve_hours),
      breached_per_lakh: num(x.breached_per_lakh),
      worst_department: x.worst_department ?? null,
      name_hi: x.label_hi ?? null,
      too_few_to_rate: x.too_few_to_rate ?? undefined,
      open_now: x.open_now != null ? Number(x.open_now) : null,
      breached_open_now: x.breached_open_now != null ? Number(x.breached_open_now) : null,
    }));

const cell = (c: Raw) => ({ breach_rate: num(c?.breach_rate), total: Number(c?.total ?? 0), breached: c?.breached != null ? Number(c.breached) : undefined, breached_open: c?.breached_open != null ? Number(c.breached_open) : undefined });

export function adaptMatrix(r: Raw): { departments: string[]; rows: HeatRow[] } {
  return {
    departments: arr(r.columns ?? r.departments),
    rows: arr(r.rows)
      .filter((x) => (x.key ?? x.code) != null && x.key !== "None")
      .map((x) => ({
        code: Number(x.key ?? x.code),
        name: x.label_en ?? x.name ?? String(x.key),
        cells: Object.fromEntries(Object.entries(x.cells ?? {}).map(([d, c]) => [d, cell(c)])),
        total: cell(x.total),
        too_few_to_rate: x.too_few_to_rate ?? x.total?.too_few_to_rate ?? undefined,
      })),
  };
}

export const adaptTrend = (r: Raw): TrendPoint[] =>
  arr(r.series ?? r).map((d) => ({ day: d.day, created: Number(d.created ?? 0), resolved: Number(d.resolved ?? 0), breached_open: Number(d.breached_open_eod ?? d.breached_open ?? 0) }));

export const adaptTop = (r: Raw): TopProblem[] =>
  arr(r).map((p) => ({
    department_code: p.department_code ?? p.department,
    subcategory: p.subcategory,
    label: p.label ?? p.label_en ?? p.subcategory,
    count: Number(p.count ?? 0),
    prev_count: Number(p.prev_count ?? p.previous ?? 0),
    rising: p.rising,
  }));

export const adaptOffices = (r: Raw): OfficeLeader[] =>
  arr(r).map((o) => ({
    office_id: o.office_id ?? o.id,
    office_name: o.office_name ?? o.office ?? o.name_en,
    department_code: o.department_code ?? o.department,
    district_name: o.district_name ?? o.district ?? null,
    open_breached: Number(o.live?.open_breached ?? o.open_breached ?? 0),
    oldest_overdue_hours: num(o.live?.oldest_overdue_hours ?? o.oldest_overdue_hours),
    breach_rate: num(o.period?.breach_rate ?? o.breach_rate),
    total: Number(o.period?.created ?? o.total ?? 0),
    trend: o.trend ?? null,
    open: o.live?.open ?? null,
    too_few_to_rate: !!(o.period?.too_few_to_rate ?? o.too_few_to_rate),
    owner: o.owner?.name ?? null,
    oldest_ticket: o.live?.oldest_overdue?.ticket_id ?? null,
    oldest_assignee: o.live?.oldest_overdue?.assignee?.name ?? null,
  }));

const RUNG_LABEL: Record<string, string> = { assignee: "Reminded officer", office_head: "Office head", district_nodal: "District nodal", state_nodal: "State nodal", state_admin: "State admin", super_admin: "Super admin" };

export function adaptFollowupStats(r: Raw): FollowupStats {
  if (r?.reminders_sent && typeof r.reminders_sent === "object") return r as FollowupStats;
  const ch = r.by_channel ?? {};
  return {
    reminders_sent: { sms: Number(ch.sms ?? 0), whatsapp: Number(ch.whatsapp ?? 0), voice: Number(ch.voice ?? 0) },
    delivery_rate: r.sms ? num(r.sms.delivery_rate) : num(r.sms_delivery_rate ?? r.delivery_rate),
    answer_rate: r.voice ? num(r.voice.answer_rate) : num(r.voice_answer_rate ?? r.answer_rate),
    sms_note: r.sms && (r.sms.provider_configured === false || r.sms.delivery_rate == null) ? (r.sms.status_note ?? "Not sent (SMS provider not configured)") : null,
    voice_note: r.voice && (r.voice.provider_configured === false || r.voice.answer_rate == null) ? (r.voice.status_note ?? "Not placed (calling provider not configured)") : null,
    response_rate: num(r.response_rate),
    median_response_hours: num(r.median_hours_to_respond ?? r.median_response_hours),
    escalations_per_100: num(r.escalations_per_100_complaints ?? r.escalations_per_100),
    reached_super_admin: num(r.reached_super_admin),
    funnel: arr(r.funnel).map((s) => ({ rung: s.level ?? s.rung, label: RUNG_LABEL[s.level ?? s.rung] ?? titleCase(s.level ?? s.rung), count: Number(s.attempts ?? s.count ?? 0) })),
  };
}

export const adaptOfficeList = (r: Raw): Office[] =>
  arr(r).map((o) => ({
    id: o.id,
    name_en: o.name_en,
    department_code: o.department_code,
    level: o.level,
    state_name: o.state_name ?? named(o.state),
    district_name: o.district_name ?? named(o.district),
    area_name: o.area_name ?? named(o.area),
    head_name: o.head_name ?? named(o.head),
    parent_name: o.parent_name ?? named(o.parent),
    active: o.active,
  }));

/** This backend build has no live-call feed; recent voice filings stand in (each is a real filed complaint). */
export function liveFromRecentVoice(page: ComplaintPage): LiveFeed {
  return {
    voice_number: null,
    active_calls: null,
    answer_rate_today: null,
    items: page.items.map((c) => ({
      call_id: c.ticket_id,
      at: c.created_at,
      language: c.language ?? null,
      state_name: c.state_name ?? null,
      district_name: c.district_name ?? null,
      state: c.department_code === "general" ? "general" : "filed",
      ticket_id: c.ticket_id,
      department_code: c.department_code,
    })),
  };
}
