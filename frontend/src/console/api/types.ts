// Types for the national console API (/api/auth/*, /api/v2/*).
// Source of truth: docs/plan/02-backend-data-and-access.md, reconciled with docs/plan/06-api-as-built.md.
// Every shape the console reads lives here, so a backend change is fixed in one place.

export type Role = "super_admin" | "dept_admin" | "officer";
export type UiLang = "en" | "hi";

export type Status = "new" | "acknowledged" | "in_progress" | "escalated" | "resolved" | "rejected" | "closed";
export const STATUSES: Status[] = ["new", "acknowledged", "in_progress", "escalated", "resolved", "rejected", "closed"];
export const OPEN_STATUSES: Status[] = ["new", "acknowledged", "in_progress", "escalated"];
export const TERMINAL_STATUSES: Status[] = ["resolved", "rejected", "closed"];

export type Priority = "critical" | "high" | "medium" | "low";
export const PRIORITIES: Priority[] = ["critical", "high", "medium", "low"];

/** SLA filter values used in console URLs (03 §4). */
export type SlaFilter = "on_track" | "due_soon" | "due_today" | "breached";
export const SLA_FILTERS: SlaFilter[] = ["on_track", "due_soon", "due_today", "breached"];

export type Source = "voice" | "web" | "admin";
export const SOURCES: Source[] = ["voice", "web", "admin"];
export const LANGUAGES = ["hi", "en", "hinglish", "mr", "ta", "te", "bn", "gu", "kn", "ml", "pa", "or"] as const;

export type Scope = {
  department_code: string | null;
  department_name?: string | null;
  level: "national" | "state" | "district" | "area";
  state_code: number | null;
  state_name?: string | null;
  district_code: number | null;
  district_name?: string | null;
  area_code: number | null;
  area_name?: string | null;
  /** Every area this scope covers (an officer may hold several wards). */
  area_codes?: number[];
};

export type Me = {
  id: string;
  name: string;
  username?: string | null;
  role: Role;
  designation?: string | null;
  language?: UiLang | null;
  scopes: Scope[];
  /** Office head or above: may reassign. */
  is_supervisor?: boolean;
  /** Last 4 digits of the officer's own phone (for the masked-call panel). Never the full number. */
  phone_last4?: string | null;
  office?: { id: number; name: string } | null;
};

export type DemoLogin = { username: string; password: string; name: string; role: string; designation: string };
export type AuthConfig = { pin_login_enabled: boolean; otp_enabled?: boolean; demo_logins?: DemoLogin[] };

export type LoginResult = { me: Me } | { otp_challenge_id: string };

export type Named = { code: number; name: string; name_hi?: string | null };
export type Department = {
  code: string;
  name_en: string;
  name_hi?: string | null;
  /** 3-letter code for narrow table headers ("ELE"). */
  short?: string | null;
  subcategories?: { code: string; name_en: string; name_hi?: string | null }[];
  default_sla_hours?: number | null;
  helpline?: string | null;
  active?: boolean;
};

export type Person = { id: string; name: string; designation?: string | null };

export type ComplaintRow = {
  /** Numeric id (the legacy /api/complaints/{id} routes need it). */
  id?: number;
  ticket_id: string;
  department_code: string;
  department_name?: string | null;
  subcategory?: string | null;
  subcategory_name?: string | null;
  subcategory_name_hi?: string | null;
  department_name_hi?: string | null;
  summary_en?: string | null;
  description?: string | null;
  status: Status;
  priority: Priority;
  state_code?: number | null;
  state_name?: string | null;
  district_code?: number | null;
  district_name?: string | null;
  area_code?: number | null;
  area_name?: string | null;
  state_name_hi?: string | null;
  district_name_hi?: string | null;
  area_name_hi?: string | null;
  location_text?: string | null;
  landmark_text?: string | null;
  language?: string | null;
  source?: Source | null;
  created_at: string;
  updated_at?: string | null;
  sla_due_at?: string | null;
  sla_breached_at?: string | null;
  /** Server-computed SLA state; when present it is the source of truth for the chip. */
  sla_state?: "on_track" | "due_soon" | "breached" | "met" | "missed" | null;
  resolved_at?: string | null;
  assignee?: Person | null;
  last_callback?: { at: string; ok: boolean } | null;
  caller_phone_last4?: string | null;
  can_call?: boolean;
  /** Officer home: reminders the follow-up engine has sent about this complaint. */
  reminders_count?: number | null;
  last_reminder?: { channel: string; at: string } | null;
  escalated_to_me?: boolean;
};

export type ComplaintPage = { items: ComplaintRow[]; total: number; limit: number; offset: number };

export type TranscriptTurn = { speaker: "citizen" | "agent" | "officer" | string; text: string; text_en?: string | null; t?: number | null };

export type TimelineKind =
  | "created"
  | "status"
  | "note"
  | "assignment"
  | "priority"
  | "call"
  | "callback"
  | "followup"
  | "escalation"
  | "sms"
  | "sla"
  | "citizen_followup";

export type TimelineEvent = {
  id: string | number;
  at: string;
  kind: TimelineKind;
  actor_name?: string | null;
  text?: string | null;
  old_status?: Status | null;
  new_status?: Status | null;
  reason?: string | null;
  visibility?: "internal" | "citizen" | null;
  duration_s?: number | null;
  outcome?: string | null;
  has_recording?: boolean;
  /** Structured fields (newer backends) used to write the human sentence instead of the engine's string. */
  title?: string | null;
  detail?: string | null;
  trigger?: string | null;
  channel?: string | null;
  target_name?: string | null;
  target_level?: string | null;
  delivery?: string | null;
  simulated?: boolean;
  task_id?: string | null;
  step?: number | null;
  user_name?: string | null;
  action?: string | null;
  call_kind?: string | null;
  call_status?: string | null;
  failure_reason?: string | null;
};

export type FollowupStep = {
  rung: string;
  label: string;
  person_name?: string | null;
  state: "done" | "current" | "pending";
  attempts: { channel: string; at: string; outcome?: string | null }[];
  due_at?: string | null;
};

/** Why the "Call citizen" button is disabled. `outside_hours` is also derived on the client. */
export type CallBlock = "outside_hours" | "opted_out" | "limit_reached" | "no_officer_phone" | "closed_too_long" | "not_assigned" | "active_call" | "disabled";

export type CallInfo = {
  can_call: boolean;
  blocked_reason?: CallBlock | null;
  blocked_message?: string | null;
  calls_today?: number;
  max_calls_per_day?: number;
  window_start?: string; // "09:00" IST
  window_end?: string; // "20:00" IST
  officer_phone_last4?: string | null;
  last_call?: { at: string; outcome: string } | null;
  unreachable?: boolean;
};

export type ComplaintDetail = ComplaintRow & {
  citizen_name?: string | null;
  pincode?: string | null;
  fields?: Record<string, unknown> | null;
  transcript?: TranscriptTurn[] | null;
  recording_url?: string | null;
  /** A recording exists on the server but no playable URL was sent. */
  recording_available?: boolean;
  call_started_at?: string | null;
  call_duration_s?: number | null;
  office?: { id: number; name: string } | null;
  assignment_reason?: string | null;
  allowed_transitions: Status[];
  earlier_complaints_count?: number | null;
  timeline: TimelineEvent[];
  followups?: FollowupStep[] | null;
  responsible_now?: string | null;
  call: CallInfo;
  can_reassign?: boolean;
};

export type OfficerOption = { id: string; name: string; designation?: string | null; open_count?: number; late_count?: number };

export type EscalationDraft = { subject: string; recipient: string; body: string; requested_action?: string | null; next_rung?: string | null };

export type BridgeStatus =
  | "requested"
  | "dialing_officer"
  | "dialing_citizen"
  | "connected"
  | "completed"
  | "officer_no_answer"
  | "citizen_no_answer"
  | "failed"
  | "rejected"
  | "cancelled";

export type CallBridge = {
  call_bridge_id: string;
  status: BridgeStatus;
  message?: string | null;
  connected_at?: string | null;
  duration_s?: number | null;
  failure_reason?: string | null;
  calls_today?: number;
  max_calls_per_day?: number;
};

// ------------------------------------------------------------------ stats

export type Kpi = { value: number | null; prev?: number | null; spark?: number[] | null };
export type StatsSummary = {
  total: number;
  open: Kpi;
  new_today: Kpi;
  sla_breached: Kpi & { breach_rate?: number | null; breach_rate_prev?: number | null };
  median_resolve_hours: Kpi & { p90?: number | null };
  callback_success: Kpi & { complaints_with_update_rate?: number | null };
  resolution_rate: Kpi & { rejection_rate?: number | null };
};

export type RegionRow = {
  code: number;
  name: string;
  total: number;
  open: number;
  breached_open: number;
  breach_rate: number | null;
  median_resolve_hours: number | null;
  breached_per_lakh?: number | null;
  worst_department?: string | null;
  name_hi?: string | null;
  /** Server says the sample is too small to rate (never colour or rank it by rate). */
  too_few_to_rate?: boolean;
  /** Live snapshot (any filing date), when the server sends it. */
  open_now?: number | null;
  breached_open_now?: number | null;
};

export type HeatCell = { breach_rate: number | null; total: number; breached?: number; breached_open?: number };
export type HeatRow = { code: number; name: string; cells: Record<string, HeatCell>; total: HeatCell; too_few_to_rate?: boolean };

export type TrendPoint = { day: string; created: number; resolved: number; breached_open: number };

export type TopProblem = { department_code: string; subcategory: string; label: string; count: number; prev_count: number; rising?: boolean };

export type OfficeLeader = {
  office_id: number;
  office_name: string;
  department_code: string;
  district_name?: string | null;
  open_breached: number;
  oldest_overdue_hours: number | null;
  breach_rate: number | null;
  total: number;
  trend?: number[] | null;
  /** Live (right now) numbers; older backends only send the flat fields above. */
  open?: number | null;
  too_few_to_rate?: boolean;
  owner?: string | null;
  oldest_ticket?: string | null;
  oldest_assignee?: string | null;
};

export type FollowupStats = {
  reminders_sent: { sms: number; whatsapp: number; voice: number };
  delivery_rate?: number | null;
  answer_rate?: number | null;
  response_rate?: number | null;
  median_response_hours?: number | null;
  escalations_per_100?: number | null;
  reached_super_admin?: number | null;
  funnel: { rung: string; label: string; count: number }[];
  /** "Not sent (SMS provider not configured)…" when nothing was really delivered. */
  sms_note?: string | null;
  voice_note?: string | null;
};

export type LiveCall = {
  call_id: string;
  at: string;
  language?: string | null;
  state_name?: string | null;
  district_name?: string | null;
  state: "on_call" | "filed" | "dropped" | "general";
  started_at?: string | null;
  ticket_id?: string | null;
  department_code?: string | null;
};
export type LiveFeed = { voice_number?: string | null; active_calls?: number | null; answer_rate_today?: number | null; items: LiveCall[] };

export type Facets = Partial<Record<"department" | "status" | "priority" | "sla" | "language" | "source", Record<string, number>>>;

export type OfficerHome = {
  escalated: ComplaintRow[];
  counts: { late: number; due_today: number; new: number };
  items: ComplaintRow[];
};

// ------------------------------------------------------------------ settings

export type Office = {
  id: number;
  name_en: string;
  department_code: string;
  level: string;
  state_name?: string | null;
  district_name?: string | null;
  area_name?: string | null;
  head_name?: string | null;
  parent_name?: string | null;
  active?: boolean;
};
export type OfficerAccount = {
  id: string;
  name: string;
  username?: string | null;
  role: Role;
  designation?: string | null;
  office_name?: string | null;
  scopes?: Scope[];
  status?: string | null;
  phone_last4?: string | null;
  on_leave_until?: string | null;
};
export type FollowupRule = {
  id: number;
  department_code?: string | null;
  office_name?: string | null;
  priority?: Priority | null;
  trigger: string;
  params?: Record<string, unknown> | null;
  ladder: { level: string; channels: string[]; wait_min?: number }[];
  respect_quiet_hours?: boolean;
  active?: boolean;
};

/** Features whose endpoints a given backend build may not have yet; the UI hides what is false. */
export type Capabilities = {
  pinLogin: boolean;
  scheduleCall: boolean;
  askSaathi: boolean;
  sendBack: boolean;
  cancelCall: boolean;
  liveCallStates: boolean;
  officerList: boolean;
  followupRuleList: boolean;
};
