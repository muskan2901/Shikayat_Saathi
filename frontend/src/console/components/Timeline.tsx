// Complaint timeline (03 §5.2): one human sentence per event (built from structured fields, never raw codes),
// a continuous rail, day groups with sticky headers, reminders for the same follow-up task collapsed into one row.
import {
  Bell,
  Bot,
  ChevronRight,
  ChevronsUp,
  Circle,
  FilePlus2,
  Lock,
  Megaphone,
  MessageSquareText,
  Phone,
  PhoneIncoming,
  PhoneOutgoing,
  RefreshCw,
  StickyNote,
  TriangleAlert,
  UserRoundCheck,
  type LucideIcon,
} from "lucide-react";
import { useState } from "react";
import type { TimelineEvent } from "../api/types";
import { formatDay, formatSpan, formatTime, istDate } from "../lib/format";
import { useI18n } from "../lib/i18n";
import { StatusBadge } from "../ui/primitives";
import { Badge, cx, EmptyState, type Tone } from "../../ui/kit";

type Lang = "en" | "hi";
const L = <T extends string>(en: T, hi: string) => ({ en, hi });
const W = {
  filed: L("Complaint filed", "शिकायत दर्ज हुई"),
  statusChanged: L("Status changed", "स्थिति बदली"),
  assignedTo: L("Assigned to {who}", "{who} को सौंपी गई"),
  removed: L("Removed {who} from this complaint", "{who} को इस शिकायत से हटाया"),
  reassigned: L("Assignment changed", "सौंपने में बदलाव"),
  internalNote: L("Internal note", "अंदरूनी नोट"),
  citizenNote: L("Note for the citizen", "नागरिक के लिए नोट"),
  slaBreached: L("SLA breached: resolution deadline passed", "SLA टूटा: हल करने की समय सीमा निकल गई"),
  escalated: L("Escalated to the next level", "अगले स्तर पर भेजी गई"),
  priority: L("Priority changed", "प्राथमिकता बदली"),
  reminderTo: L("Reminder sent to {who} by {how}", "{who} को {how} से रिमाइंडर भेजा गया"),
  alertTo: L("Escalated to {who} (console alert)", "{who} को भेजी गई (कंसोल अलर्ट)"),
  reminders: L("{n} reminders", "{n} रिमाइंडर"),
  last: L("last {when}", "आख़िरी {when}"),
  updateCall: L("Update call to the citizen", "नागरिक को जानकारी देने वाली कॉल"),
  citizenAgain: L("The citizen called again", "नागरिक ने दोबारा कॉल किया"),
  inbound: L("Inbound call", "आने वाली कॉल"),
  outbound: L("Call to the citizen", "नागरिक को कॉल"),
  bridge: L("Officer called the citizen", "अधिकारी ने नागरिक को कॉल किया"),
  viewConversation: L("View conversation", "बातचीत देखें"),
  today: L("Today", "आज"),
  yesterday: L("Yesterday", "कल"),
  ago: L("{span} ago", "{span} पहले"),
  system: L("System", "सिस्टम"),
  engine: L("Follow-up engine", "फ़ॉलो-अप सिस्टम"),
  voiceLine: L("Saathi voice line", "साथी वॉइस लाइन"),
  noArea: L("No area officer covers this area, so it went to the office head.", "इस क्षेत्र का कोई अधिकारी नहीं है, इसलिए कार्यालय प्रमुख को सौंपी गई।"),
  autoArea: L("Auto-assigned: area officer for {area} with the fewest open complaints ({n}).", "अपने आप सौंपी गई: {area} के क्षेत्र अधिकारी, जिनके पास सबसे कम खुली शिकायतें हैं ({n})।"),
  nothing: L("Nothing here yet.", "अभी यहाँ कुछ नहीं है।"),
  filterLabel: L("Filter timeline", "टाइमलाइन छाँटें"),
};
const fill = (s: string, v: Record<string, string | number>) => Object.entries(v).reduce((a, [k, x]) => a.replaceAll(`{${k}}`, String(x)), s);
const w = (lang: Lang, k: keyof typeof W, v: Record<string, string | number> = {}) => fill(W[k][lang], v);

const LEVEL: Record<string, [string, string]> = {
  assignee: ["the assigned officer", "सौंपे गए अधिकारी"],
  office_head: ["the office head", "कार्यालय प्रमुख"],
  district_nodal: ["the district nodal officer", "ज़िला नोडल अधिकारी"],
  state_nodal: ["the state nodal officer", "राज्य नोडल अधिकारी"],
  state_admin: ["the state admin", "राज्य प्रशासक"],
  super_admin: ["the super admin", "सुपर एडमिन"],
};
const CHANNEL: Record<string, [string, string]> = {
  sms: ["SMS", "एसएमएस"],
  voice: ["voice call", "वॉइस कॉल"],
  whatsapp: ["WhatsApp", "व्हाट्सऐप"],
  console: ["console alert", "कंसोल अलर्ट"],
  email: ["email", "ईमेल"],
};
const TRIGGER: Record<string, [string, string]> = {
  ack_overdue: ["not acknowledged in time", "समय पर देखी नहीं गई"],
  first_action_overdue: ["no first action in time", "समय पर काम शुरू नहीं हुआ"],
  resolve_overdue: ["resolution overdue", "हल करने में देरी"],
  stale: ["no update for a while", "काफ़ी समय से कोई अपडेट नहीं"],
  citizen_called_again: ["citizen called again", "नागरिक ने दोबारा कॉल किया"],
  reopened: ["complaint reopened", "शिकायत फिर खुली"],
};
const CALL_STATUS: Record<string, [string, string]> = {
  completed: ["completed", "पूरी हुई"],
  connected: ["connected", "जुड़ी"],
  no_answer: ["not answered", "नहीं उठाई"],
  citizen_no_answer: ["citizen didn't answer", "नागरिक ने नहीं उठाई"],
  officer_no_answer: ["officer didn't answer", "अधिकारी ने नहीं उठाई"],
  failed: ["failed", "विफल"],
  busy: ["busy", "व्यस्त"],
  dropped: ["dropped", "कट गई"],
};
const DELIVERY: Record<string, { en: string; hi: string; tone: Tone }> = {
  delivered: { en: "Delivered", hi: "पहुँचा", tone: "success" },
  answered: { en: "Answered", hi: "उठाया", tone: "success" },
  read: { en: "Read", hi: "पढ़ा", tone: "success" },
  sent: { en: "Sent", hi: "भेजा", tone: "brand" },
  no_answer: { en: "No answer", hi: "नहीं उठाया", tone: "warning" },
  failed: { en: "Failed", hi: "विफल", tone: "danger" },
  not_sent: { en: "Not sent", hi: "नहीं भेजा", tone: "neutral" },
  logged_not_sent: { en: "Not sent", hi: "नहीं भेजा", tone: "neutral" },
};
const pick = (m: Record<string, [string, string]>, k: string | null | undefined, lang: Lang, fallback = "") =>
  k && m[k] ? m[k][lang === "hi" ? 1 : 0] : (k ?? fallback).replace(/_/g, " ");

function duration(s: number | null | undefined, lang: Lang) {
  if (s == null) return null;
  const m = Math.floor(s / 60);
  const r = Math.round(s % 60);
  return lang === "hi" ? `${m ? `${m} मि ` : ""}${r} से` : `${m ? `${m} min ` : ""}${r} s`;
}

const SYSTEM_ACTOR = /^(system|seed)$/i;
function actorName(a: string | null | undefined, lang: Lang): string | null {
  if (!a) return null;
  const x = a.replace(/\s*\(sample\)\s*$/i, "").trim();
  if (SYSTEM_ACTOR.test(x)) return w(lang, "system");
  if (/^follow-?up engine$/i.test(x)) return w(lang, "engine");
  if (/^voice line$/i.test(x)) return w(lang, "voiceLine");
  return x;
}

type Look = { icon: LucideIcon; dot: string };
const LOOK: Record<string, Look> = {
  created: { icon: FilePlus2, dot: "bg-brand-600 text-white" },
  status: { icon: RefreshCw, dot: "bg-brand-100 text-brand-800" },
  note: { icon: StickyNote, dot: "bg-accent-100 text-accent-800" },
  assignment: { icon: UserRoundCheck, dot: "bg-slate-200 text-slate-700" },
  priority: { icon: ChevronsUp, dot: "bg-danger-bg text-vermilion" },
  call: { icon: PhoneIncoming, dot: "bg-met-bg text-met-fg" },
  callback: { icon: PhoneOutgoing, dot: "bg-met-bg text-met-fg" },
  sms: { icon: PhoneOutgoing, dot: "bg-met-bg text-met-fg" },
  citizen_followup: { icon: Phone, dot: "bg-met-bg text-met-fg" },
  followup: { icon: Bell, dot: "bg-slate-100 text-slate-700 ring-1 ring-inset ring-slate-300" },
  escalation: { icon: Megaphone, dot: "bg-danger-bg text-vermilion" },
  sla: { icon: TriangleAlert, dot: "bg-vermilion text-white" },
};

function DeliveryChips({ e, lang }: { e: TimelineEvent; lang: Lang }) {
  const out: React.ReactNode[] = [];
  const code = e.outcome ?? (e.delivery && e.delivery !== "simulated" && e.delivery !== "console" ? e.delivery : null);
  const d = code ? DELIVERY[code] : null;
  if (d) out.push(<Badge key="d" size="sm" tone={d.tone} title={code === "not_sent" || code === "logged_not_sent" ? (e.detail ?? undefined) : undefined}>{d[lang]}</Badge>);
  if (e.simulated || e.delivery === "simulated") out.push(<Badge key="s" size="sm" tone="accent">{lang === "hi" ? "सिम्युलेटेड" : "Simulated"}</Badge>);
  return out.length ? <>{out}</> : null;
}

/** The human sentence for one event, plus an optional quoted callout (reason / note text). */
function describe(e: TimelineEvent, lang: Lang, t: ReturnType<typeof useI18n>["t"]): { title: React.ReactNode; callout?: string | null; danger?: boolean; chips?: React.ReactNode } {
  switch (e.kind) {
    case "created":
      return { title: w(lang, "filed"), chips: /simulated/i.test(e.detail ?? e.reason ?? "") ? <Badge size="sm" tone="accent">{lang === "hi" ? "सिम्युलेटेड" : "Simulated"}</Badge> : null };
    case "status":
      return {
        title: (
          <span className="inline-flex flex-wrap items-center gap-1.5">
            {w(lang, "statusChanged")}
            {e.old_status && <StatusBadge status={e.old_status} />}
            {e.old_status && <ChevronRight aria-hidden="true" className="size-3.5 text-ink-faint" />}
            {e.new_status && <StatusBadge status={e.new_status} />}
          </span>
        ),
        callout: e.reason,
      };
    case "assignment": {
      const who = e.user_name ?? e.title?.replace(/^Assigned \([^)]*\):\s*/, "") ?? "";
      const reason = e.detail ?? e.reason ?? "";
      const auto = reason.match(/^Auto-assigned:\s*(.+?) area officer, lowest open load \((\d+)\)/i);
      const callout = /no area officer/i.test(reason) ? w(lang, "noArea") : auto ? w(lang, "autoArea", { area: auto[1], n: auto[2] }) : reason || null;
      return { title: e.action === "removed" ? w(lang, "removed", { who }) : who ? w(lang, "assignedTo", { who }) : w(lang, "reassigned"), callout };
    }
    case "note":
      return { title: e.visibility === "citizen" ? w(lang, "citizenNote") : w(lang, "internalNote"), callout: e.text ?? e.detail };
    case "sla":
      return { title: w(lang, "slaBreached"), danger: true };
    case "escalation":
      return { title: w(lang, "escalated"), callout: e.detail };
    case "priority":
      return { title: w(lang, "priority"), callout: e.detail };
    case "followup": {
      const who = e.target_name ?? pick(LEVEL, e.target_level, lang, "officer");
      const how = pick(CHANNEL, e.channel, lang, "reminder");
      const trig = e.trigger ? pick(TRIGGER, e.trigger, lang) : null;
      const sentence = e.channel === "console" ? w(lang, "alertTo", { who }) : w(lang, "reminderTo", { who, how });
      return { title: trig ? `${sentence}: ${trig}` : sentence, chips: <DeliveryChips e={e} lang={lang} /> };
    }
    case "call": {
      const kind = e.call_kind === "outbound" ? w(lang, "outbound") : e.call_kind === "officer_bridge" ? w(lang, "bridge") : w(lang, "inbound");
      const parts = [kind, e.call_status ? pick(CALL_STATUS, e.call_status, lang) : null, duration(e.duration_s, lang)].filter(Boolean);
      return {
        title: (
          <span className="inline-flex flex-wrap items-center gap-x-2">
            {parts.join(" · ")}
            {e.call_kind !== "officer_bridge" && (
              <a href="#conversation" className="text-[13px] font-semibold text-brand-700 underline-offset-4 hover:underline">{w(lang, "viewConversation")}</a>
            )}
          </span>
        ),
        callout: e.failure_reason,
        chips: e.simulated ? <Badge size="sm" tone="accent">{lang === "hi" ? "सिम्युलेटेड" : "Simulated"}</Badge> : null,
      };
    }
    case "sms":
    case "callback":
      return { title: w(lang, "updateCall"), chips: <DeliveryChips e={e} lang={lang} /> };
    case "citizen_followup":
      return { title: w(lang, "citizenAgain"), callout: e.text ?? e.detail };
    default:
      return { title: e.title ?? t("tl.system") };
  }
}

function Dot({ kind }: { kind: string }) {
  const look = LOOK[kind] ?? { icon: Circle, dot: "bg-slate-100 text-ink-soft" };
  const Icon = look.icon;
  return (
    <span aria-hidden="true" className={cx("relative z-[1] grid size-8 shrink-0 place-items-center rounded-full ring-4 ring-white", look.dot)}>
      <Icon className="size-4" />
    </span>
  );
}

function Meta({ e, lang, now }: { e: TimelineEvent; lang: Lang; now: Date }) {
  const actor = actorName(e.actor_name, lang);
  return (
    <p className="mt-0.5 flex flex-wrap items-center gap-x-1.5 text-xs text-ink-faint">
      {actor && <span>{actor}</span>}
      {actor && <span aria-hidden="true">·</span>}
      <time dateTime={e.at} title={w(lang, "ago", { span: formatSpan(now.getTime() - new Date(e.at).getTime(), lang) })} className="tabular-nums">
        {formatTime(e.at)} IST
      </time>
      {e.kind === "note" && e.visibility && (
        <Badge size="sm" tone={e.visibility === "citizen" ? "brand" : "neutral"} icon={e.visibility === "citizen" ? Phone : Lock} className="ml-1">
          {e.visibility === "citizen" ? (lang === "hi" ? "नागरिक के लिए" : "For citizen") : lang === "hi" ? "अंदरूनी" : "Internal"}
        </Badge>
      )}
    </p>
  );
}

function Entry({ e, lang, now, t }: { e: TimelineEvent; lang: Lang; now: Date; t: ReturnType<typeof useI18n>["t"] }) {
  const d = describe(e, lang, t);
  return (
    <li className="relative flex gap-3">
      <Dot kind={e.kind} />
      <div className={cx("min-w-0 flex-1 pt-1", d.danger && "-mt-0.5 rounded-xl bg-danger-bg px-3 py-2 ring-1 ring-inset ring-red-200")}>
        <p className={cx("text-sm font-semibold leading-snug", d.danger ? "text-vermilion-dark" : "text-ink")}>
          {d.title}
          {d.chips && <span className="ml-2 inline-flex flex-wrap gap-1 align-middle">{d.chips}</span>}
        </p>
        <Meta e={e} lang={lang} now={now} />
        {d.callout && (
          <blockquote className="mt-2 rounded-lg bg-canvas px-3 py-2 text-[13px] leading-relaxed text-ink-soft ring-1 ring-inset ring-line">
            {d.callout}
          </blockquote>
        )}
      </div>
    </li>
  );
}

/** Several reminders from the same follow-up task: one row that opens into the ladder. */
function ReminderGroup({ items, lang, t }: { items: TimelineEvent[]; lang: Lang; t: ReturnType<typeof useI18n>["t"] }) {
  const [open, setOpen] = useState(false);
  const latest = items[0];
  const trig = latest.trigger ? pick(TRIGGER, latest.trigger, lang) : null;
  const reachedTop = items.some((x) => x.target_level === "super_admin");
  return (
    <li className="relative flex gap-3">
      <span aria-hidden="true" className={cx("relative z-[1] grid size-8 shrink-0 place-items-center rounded-full ring-4 ring-white", reachedTop ? "bg-danger-bg text-vermilion" : "bg-slate-100 text-slate-700 ring-1 ring-inset ring-slate-300")}>
        <Bot className="size-4" />
      </span>
      <div className="min-w-0 flex-1 pt-1">
        <button type="button" aria-expanded={open} onClick={() => setOpen((o) => !o)} className="group -mx-1 flex min-h-8 items-start gap-1 rounded-md px-1 text-left text-sm font-semibold leading-snug text-ink hover:bg-slate-50 max-sm:min-h-11">
          <ChevronRight aria-hidden="true" className={cx("mt-0.5 size-4 shrink-0 text-ink-faint transition-transform", open && "rotate-90")} />
          <span>
            {w(lang, "reminders", { n: items.length })}
            {trig ? ` · ${trig}` : ""}
            <span className="font-normal text-ink-soft"> · {w(lang, "last", { when: `${formatDay(latest.at).slice(0, -5)} ${formatTime(latest.at)}` })}</span>
          </span>
        </button>
        <p className="mt-0.5 pl-5 text-xs text-ink-faint">{actorName(latest.actor_name, lang)}</p>
        {open && (
          <ol className="mt-2 space-y-2 border-l-2 border-dashed border-line pl-4">
            {[...items].reverse().map((x, i) => {
              const d = describe(x, lang, t);
              return (
                <li key={`${x.id}-${i}`} className="text-[13px]">
                  <p className="font-medium text-ink">
                    {d.title}
                    {d.chips && <span className="ml-1.5 inline-flex flex-wrap gap-1 align-middle">{d.chips}</span>}
                  </p>
                  <p className="text-xs text-ink-faint tabular-nums">{formatDay(x.at)}, {formatTime(x.at)} IST</p>
                </li>
              );
            })}
          </ol>
        )}
      </div>
    </li>
  );
}

const FILTERS = { all: "d.tlAll", status: "d.tlStatus", notes: "d.tlNotes", calls: "d.tlCalls", followups: "d.tlFollowups" } as const;
type FilterKey = keyof typeof FILTERS;
const inFilter = (e: TimelineEvent, f: FilterKey) =>
  f === "all" ||
  (f === "status" && ["status", "created", "priority", "assignment", "sla"].includes(e.kind)) ||
  (f === "notes" && (e.kind === "note" || e.kind === "citizen_followup")) ||
  (f === "calls" && ["call", "callback", "sms"].includes(e.kind)) ||
  (f === "followups" && (e.kind === "followup" || e.kind === "escalation"));

type Row = { kind: "one"; e: TimelineEvent } | { kind: "group"; items: TimelineEvent[] };

export function TimelineFilters({ events, value, onChange }: { events: TimelineEvent[]; value: FilterKey; onChange: (f: FilterKey) => void }) {
  const { t, lang } = useI18n();
  return (
    <div role="group" aria-label={w(lang, "filterLabel")} className="flex flex-wrap justify-end gap-1">
      {(Object.keys(FILTERS) as FilterKey[]).map((k) => {
        const on = value === k;
        return (
          <button
            key={k}
            type="button"
            aria-pressed={on}
            onClick={() => onChange(k)}
            className={cx("inline-flex min-h-7 items-center gap-1 rounded-full px-2.5 text-xs font-semibold ring-1 ring-inset transition-colors max-sm:min-h-11", on ? "bg-ink text-white ring-ink" : "bg-white text-ink-soft ring-line-strong hover:text-ink")}
          >
            {t(FILTERS[k])}
            <span className={cx("tabular-nums", on ? "text-white/75" : "text-ink-faint")}>{events.filter((e) => inFilter(e, k)).length}</span>
          </button>
        );
      })}
    </div>
  );
}

export function Timeline({ events, filter, now }: { events: TimelineEvent[]; filter: FilterKey; now: Date }) {
  const { t, lang } = useI18n();
  const sorted = [...events].sort((a, b) => b.at.localeCompare(a.at)).filter((e) => inFilter(e, filter));
  if (!sorted.length) return <EmptyState icon={MessageSquareText} title={w(lang, "nothing")} />;

  // Day groups (IST), newest first; consecutive reminders of one task collapse into one row.
  const today = istDate(now);
  const yesterday = istDate(new Date(now.getTime() - 86_400_000));
  const days: { key: string; label: string; rows: Row[] }[] = [];
  for (const e of sorted) {
    const key = istDate(new Date(e.at));
    let day = days[days.length - 1];
    if (!day || day.key !== key) {
      day = { key, label: key === today ? w(lang, "today") : key === yesterday ? w(lang, "yesterday") : formatDay(e.at), rows: [] };
      days.push(day);
    }
    const prev = day.rows[day.rows.length - 1];
    if (e.kind === "followup" && e.task_id && prev) {
      if (prev.kind === "group" && prev.items[0].task_id === e.task_id) {
        prev.items.push(e);
        continue;
      }
      if (prev.kind === "one" && prev.e.kind === "followup" && prev.e.task_id === e.task_id) {
        day.rows[day.rows.length - 1] = { kind: "group", items: [prev.e, e] };
        continue;
      }
    }
    day.rows.push({ kind: "one", e });
  }

  return (
    <div className="relative">
      {/* the rail */}
      <span aria-hidden="true" className="absolute left-[15px] top-4 bottom-4 w-0.5 rounded-full bg-line" />
      <div className="space-y-5">
        {days.map((d) => (
          <section key={d.key} aria-label={d.label}>
            <h3 className="sticky top-[60px] z-[2] -ml-1 mb-3 inline-flex rounded-full bg-white px-2.5 py-0.5 text-xs font-semibold text-ink-soft shadow-card ring-1 ring-line">
              {d.label}
            </h3>
            <ol className="space-y-5">
              {d.rows.map((r, i) => (r.kind === "one" ? <Entry key={`${r.e.kind}-${r.e.id}-${i}`} e={r.e} lang={lang} now={now} t={t} /> : <ReminderGroup key={`g-${i}`} items={r.items} lang={lang} t={t} />))}
            </ol>
          </section>
        ))}
      </div>
    </div>
  );
}

export type TimelineFilter = FilterKey;
