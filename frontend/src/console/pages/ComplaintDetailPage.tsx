// Complaint detail (03 §5.2): citizen card (masked phone), original + summary, recording, follow-ups, timeline, actions.
import { useRef, useState } from "react";
import type { ComplaintDetail, EscalationDraft, OfficerOption, Status } from "../api/types";
import { CallCitizen } from "../components/CallCitizen";
import { Recording, recordingNote } from "../components/Recording";
import { Timeline, TimelineFilters, type TimelineFilter } from "../components/Timeline";
import { ResolveSheet } from "../components/ResolveSheet";
import { departmentName, useAsync, useConsole } from "../context";
import { formatDateTime, formatDuration, formatTime, titleCase } from "../lib/format";
import { statusKey, useI18n } from "../lib/i18n";
import { placeLine, subcategoryName } from "../lib/l10n";
import { Link } from "../router";
import { btn, Card, ErrorBox, errorText, MaskedPhone, PriorityBadge, SlaChip, StatusBadge, TicketId, useNow } from "../ui/primitives";
import { Avatar, Badge, button, field, Skeleton } from "../../ui/kit";
import {
  ArrowLeft, AudioLines, ChevronRight, Building2, CalendarDays, Circle, CircleCheck, CircleDot, Copy, FilePlus2, FileText, History, Landmark, Lock,
  Megaphone, MapPin, MessageSquareText, Phone, PhoneIncoming, Quote, RefreshCw, Send, Shuffle, Sparkles, StickyNote, Tag, UserRound,
  UserRoundCheck, VolumeX, Workflow, type LucideIcon,
} from "lucide-react";

const railTitle = "flex items-center gap-2 text-sm font-semibold text-ink";

const NEEDS_REASON: Status[] = ["rejected", "escalated", "resolved"];
const NEEDS_CITIZEN_NOTE: Status[] = ["resolved", "rejected"];

const CHANNEL_HI: Record<string, string> = { sms: "एसएमएस", voice: "कॉल", console: "कंसोल", whatsapp: "व्हाट्सऐप", email: "ईमेल" };
const STEP_HI: Record<string, string> = { "Resolve overdue": "हल करने में देरी", "Acknowledge overdue": "देखने में देरी", "Citizen called again": "नागरिक ने दोबारा कॉल किया", "Reminded officer": "अधिकारी को याद दिलाया", "Office head": "कार्यालय प्रमुख", "State admin": "राज्य प्रशासक", "Super admin": "सुपर एडमिन" };



function Followups({ d }: { d: ComplaintDetail }) {
  const { t, lang } = useI18n();
  if (!d.followups?.length) return null;
  return (
    <Card title={t("detail.followups")} icon={Workflow} actions={d.responsible_now ? <Badge tone="brand" icon={UserRoundCheck} className="!whitespace-normal">{t("detail.responsible", { who: d.responsible_now })}</Badge> : null}>
      <ol className="grid gap-3 md:grid-cols-[repeat(auto-fit,minmax(12rem,1fr))]">
        {d.followups.map((s, i) => {
          const StepIcon = s.state === "done" ? CircleCheck : s.state === "current" ? CircleDot : Circle;
          return (
            <li key={i} className={`rounded-xl p-3 ring-1 ring-inset ${s.state === "current" ? "bg-brand-50/60 ring-brand-200" : s.state === "done" ? "bg-white ring-line" : "bg-canvas ring-line"}`} aria-current={s.state === "current" ? "step" : undefined}>
              <p className="flex items-center gap-2 text-sm font-semibold" lang={lang}>
                <StepIcon aria-hidden="true" className={`size-4 ${s.state === "done" ? "text-met-fg" : s.state === "current" ? "text-brand-700" : "text-ink-faint"}`} />
                {lang === "hi" ? (STEP_HI[s.label] ?? s.label) : s.label}
                {lang === "en" && <span className="sr-only"> ({s.state})</span>}
              </p>
              {s.person_name && <p className="mt-1 text-sm text-ink">{s.person_name}</p>}
              {s.attempts.length > 0 && (
                <ul className="mt-2 space-y-1 text-xs text-ink-soft">
                  {s.attempts.map((a, j) => (
                    <li key={j} className="flex items-center gap-1.5"><span className="rounded bg-slate-100 px-1 font-bold uppercase text-[10px] text-ink-soft">{lang === "hi" ? (CHANNEL_HI[a.channel] ?? a.channel) : a.channel}</span><span className="tabular-nums">{formatTime(a.at)}</span>{a.outcome && lang === "en" ? <span className="truncate">· {a.outcome.replace(/_/g, " ")}</span> : ""}</li>
                  ))}
                </ul>
              )}
              {s.due_at && <p className="mt-2 text-xs text-ink-soft">{t("d.due", { when: formatDateTime(s.due_at) })}</p>}
            </li>
          );
        })}
      </ol>
    </Card>
  );
}

function StatusChange({ d, onSaved }: { d: ComplaintDetail; onSaved: () => void }) {
  const { api } = useConsole();
  const { t } = useI18n();
  const [to, setTo] = useState<Status | "">("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!d.allowed_transitions.length) return (
    <div className="space-y-1">
      <p className={railTitle}><RefreshCw aria-hidden="true" className="size-4 text-ink-faint" />{t("detail.status")}</p>
      <p className="text-sm text-ink-soft">{t("d.noMoreStatus")}</p>
    </div>
  );
  const needsReason = to !== "" && NEEDS_REASON.includes(to);
  const citizen = to !== "" && NEEDS_CITIZEN_NOTE.includes(to);
  const save = async () => {
    if (!to) return;
    if (needsReason && !reason.trim()) {
      setError(citizen ? "Write a note for the citizen: they will hear why." : "Give a reason for this change.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      if (to === "resolved") await api.resolve(d.ticket_id, reason.trim());
      else if (to === "escalated") await api.escalate(d.ticket_id, reason.trim());
      else await api.changeStatus(d.ticket_id, to, reason.trim(), citizen);
      setTo("");
      setReason("");
      onSaved();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="space-y-2">
      <label htmlFor="new-status" className={railTitle}><RefreshCw aria-hidden="true" className="size-4 text-ink-faint" />{t("detail.status")}</label>
      <select id="new-status" value={to} onChange={(e) => setTo(e.target.value as Status)} className={`${field.select} w-full`}>
        <option value="">{t("d.choose")}</option>
        {d.allowed_transitions.map((s) => <option key={s} value={s}>{t(statusKey(s))}</option>)}
      </select>
      {to && (
        <>
          <label htmlFor="status-reason" className={field.label}>
            {citizen ? t("d.citizenNote") : needsReason ? `${t("detail.reason")} ${t("d.required")}` : `${t("detail.reason")} ${t("d.optional")}`}
          </label>
          <textarea id="status-reason" rows={2} value={reason} onChange={(e) => setReason(e.target.value)} className={field.textarea} />
          {citizen && <p className={`${field.hint} flex items-center gap-1.5`}><Phone aria-hidden="true" className="size-3.5" />{t("d.willCall")}</p>}
          {error && <p role="alert" className={field.error}>{error}</p>}
          <button type="button" disabled={busy} className={button({ block: true })} onClick={() => void save()}>{busy ? t("d.saving") : t("action.save")}</button>
        </>
      )}
    </div>
  );
}

function NoteBox({ d, onSaved, textRef }: { d: ComplaintDetail; onSaved: () => void; textRef: React.RefObject<HTMLTextAreaElement | null> }) {
  const { api } = useConsole();
  const { t } = useI18n();
  const [vis, setVis] = useState<"internal" | "citizen">("internal");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [askMsg, setAskMsg] = useState<string | null>(null);
  const save = async () => {
    if (!text.trim()) {
      setError(t("d.writeFirst"));
      return;
    }
    setBusy(true);
    setError(null);
    setSaved(null);
    try {
      await api.addNote(d.ticket_id, text.trim(), vis);
      setText("");
      setSaved(vis === "citizen" ? t("d.noteSavedCitizen") : t("d.noteSaved"));
      onSaved();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };
  const ask = async () => {
    setAskMsg(null);
    try {
      const r = await api.askSaathiToCall(d.ticket_id);
      setAskMsg(r?.message ?? "Saathi will call the citizen with the latest note.");
      onSaved();
    } catch (e) {
      setAskMsg(errorText(e));
    }
  };
  return (
    <div className="space-y-2">
      <p className={railTitle}><StickyNote aria-hidden="true" className="size-4 text-ink-faint" />{t("detail.note")}</p>
      <div role="tablist" aria-label="Note visibility" className="grid grid-cols-2 rounded-[10px] bg-slate-100 p-0.5 ring-1 ring-inset ring-line">
        <button type="button" role="tab" aria-selected={vis === "internal"} onClick={() => setVis("internal")}
          className={`inline-flex min-h-9 items-center justify-center gap-1.5 rounded-control text-[13px] font-semibold transition-colors ${vis === "internal" ? "bg-white text-ink shadow-card ring-1 ring-line" : "text-ink-soft hover:text-ink"}`}><Lock aria-hidden="true" className="size-3.5" />{t("detail.internal")}</button>
        <button type="button" role="tab" aria-selected={vis === "citizen"} onClick={() => setVis("citizen")}
          className={`inline-flex min-h-9 items-center justify-center gap-1.5 rounded-control text-[13px] font-semibold transition-colors ${vis === "citizen" ? "bg-brand-700 text-white shadow-card" : "text-ink-soft hover:text-ink"}`}><Phone aria-hidden="true" className="size-3.5" />{t("detail.forCitizen")}</button>
      </div>
      <p className={field.hint}>{vis === "internal" ? t("detail.internalHint") : t("detail.citizenHint")}</p>
      <label htmlFor="note-text" className="sr-only">{t("d.noteText")}</label>
      <textarea id="note-text" ref={textRef} rows={3} value={text} onChange={(e) => setText(e.target.value)}
        className={`${field.textarea} ${vis === "citizen" ? "!bg-brand-50/50 !ring-brand-300" : "!bg-slate-50"}`} />
      {vis === "citizen" && text.trim() && (
        <p className="rounded-xl bg-brand-50 p-3 text-sm ring-1 ring-inset ring-brand-100"><span className="font-semibold">{t("d.willSay")}</span> “{text.trim()}” <span className="text-ink-soft">{t("d.inCitizenLang")}</span></p>
      )}
      {error && <p role="alert" className={field.error}>{error}</p>}
      {saved && <p role="status" className="flex items-center gap-1.5 text-sm font-semibold text-met-fg"><CircleCheck aria-hidden="true" className="size-4" />{saved}</p>}
      <button type="button" disabled={busy} className={button({ block: true })} onClick={() => void save()}><Send aria-hidden="true" className="size-4" />{busy ? t("d.saving") : t("action.send")}</button>
      {api.capabilities.askSaathi && <button type="button" className={`${btn.link} block text-sm`} onClick={() => void ask()}>Ask Saathi to call the citizen ›</button>}
      {askMsg && <p role="status" className="text-sm">{askMsg}</p>}
    </div>
  );
}

function Assignment({ d, onSaved }: { d: ComplaintDetail; onSaved: () => void }) {
  const { api, me } = useConsole();
  const { t, lang } = useI18n();
  const supervisor = d.can_reassign ?? (me.role !== "officer" || !!me.is_supervisor);
  const [open, setOpen] = useState(false);
  const [officers, setOfficers] = useState<OfficerOption[] | null>(null);
  const [pick, setPick] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const start = async () => {
    setOpen(true);
    setError(null);
    if (supervisor && !officers) {
      try {
        setOfficers(await api.assignableOfficers(d.ticket_id));
      } catch (e) {
        setError(errorText(e));
      }
    }
  };
  const save = async () => {
    if (!reason.trim() || (supervisor && !pick)) {
      setError(supervisor ? "Pick an officer and give a reason." : "Say why this isn't yours, so the office head can send it to the right person.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      if (supervisor) await api.reassign(d.ticket_id, pick, reason.trim());
      else await api.sendBack(d.ticket_id, reason.trim());
      setOpen(false);
      setReason("");
      onSaved();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="space-y-2">
      <p className={railTitle}><UserRoundCheck aria-hidden="true" className="size-4 text-ink-faint" />{t("detail.assigned")}</p>
      <div className="flex items-center gap-3">
        {d.assignee?.name ? <Avatar name={d.assignee.name} /> : <span aria-hidden="true" className="grid size-9 place-items-center rounded-full bg-slate-100 text-ink-faint"><UserRound className="size-4" /></span>}
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold">{d.assignee?.name ?? t("detail.unassigned")}</p>
          {d.assignee?.designation && <p className="truncate text-xs text-ink-soft">{d.assignee.designation}</p>}
        </div>
      </div>
      {d.assignment_reason && lang === "en" && <p className="text-xs text-ink-soft">{d.assignment_reason}</p>}
      {!supervisor && !api.capabilities.sendBack ? (
        <p className={field.hint}>{t("d.notYoursAsk")}</p>
      ) : !open ? (
        <button type="button" className={button({ variant: "secondary", size: "sm" })} onClick={() => void start()}><Shuffle aria-hidden="true" className="size-4" />{supervisor ? t("detail.reassign") : t("detail.notMine")}</button>
      ) : (
        <div className="space-y-2 rounded-xl bg-canvas p-3 ring-1 ring-inset ring-line">
          {supervisor && (
            <>
              <label htmlFor="reassign-to" className={field.label}>{t("d.newOfficer")}</label>
              <select id="reassign-to" value={pick} onChange={(e) => setPick(e.target.value)} className={`${field.select} w-full`} disabled={!officers}>
                <option value="">{officers ? t("d.choose") : "…"}</option>
                {officers?.map((o) => (
                  <option key={o.id} value={o.id}>{o.name}{o.open_count != null ? ` · ${o.open_count} open, ${o.late_count ?? 0} late` : ""}</option>
                ))}
              </select>
            </>
          )}
          <label htmlFor="reassign-reason" className={field.label}>{t("detail.reason")} {t("d.required")}</label>
          <input id="reassign-reason" value={reason} onChange={(e) => setReason(e.target.value)} className={field.input} />
          {error && <p role="alert" className={field.error}>{error}</p>}
          <div className="flex gap-2">
            <button type="button" className={btn.primary} disabled={busy} onClick={() => void save()}>{busy ? t("d.saving") : t("action.save")}</button>
            <button type="button" className={btn.link} onClick={() => setOpen(false)}>{t("action.cancel")}</button>
          </div>
        </div>
      )}
    </div>
  );
}

function Escalation({ d, onSaved }: { d: ComplaintDetail; onSaved: () => void }) {
  const { api } = useConsole();
  const { t } = useI18n();
  const [draft, setDraft] = useState<EscalationDraft | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const load = async () => {
    setBusy(true);
    setError(null);
    try {
      setDraft(await api.escalationDraft(d.ticket_id, d.id));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };
  const copy = async () => {
    if (!draft) return;
    try {
      await navigator.clipboard.writeText(`${draft.subject}\n\n${draft.body}`);
      setMsg("Copied to the clipboard.");
    } catch {
      setMsg("Couldn't copy automatically: select the text above and copy it.");
    }
  };
  const send = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.escalate(d.ticket_id, `Escalation draft sent${draft?.next_rung ? ` to ${draft.next_rung}` : ""}`);
      setMsg("Sent to the next level.");
      onSaved();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="space-y-2">
      <p className={railTitle}><Megaphone aria-hidden="true" className="size-4 text-ink-faint" />{t("detail.escalation")}</p>
      {!draft ? (
        <button type="button" className={button({ variant: "secondary", size: "sm" })} disabled={busy} onClick={() => void load()}><FileText aria-hidden="true" className="size-4" />{busy ? t("d.preparing") : t("d.prepareDraft")}</button>
      ) : (
        <div className="space-y-2 rounded-xl bg-danger-bg/40 p-3 ring-1 ring-inset ring-red-200">
          <Badge tone="danger" size="sm" icon={FileText}>{t("d.draftNotSent")}</Badge>
          <p className="text-sm"><span className="font-semibold">{t("d.to")}</span> <span className="whitespace-pre-line">{draft.recipient}</span></p>
          <p className="text-sm font-semibold">{draft.subject}</p>
          <pre className="max-h-60 overflow-auto whitespace-pre-wrap rounded-lg bg-white p-2.5 font-sans text-sm ring-1 ring-inset ring-line">{draft.body}</pre>
          <div className="flex flex-wrap gap-2">
            <button type="button" className={button({ variant: "secondary", size: "sm" })} onClick={() => void copy()}><Copy aria-hidden="true" className="size-4" />{t("d.copy")}</button>
            {!["resolved", "rejected", "closed", "escalated"].includes(d.status) && (
              <button type="button" className={button({ variant: "danger", size: "sm" })} disabled={busy} onClick={() => void send()}><Megaphone aria-hidden="true" className="size-4" />{t("d.sendRung")}</button>
            )}
          </div>
        </div>
      )}
      {error && <p role="alert" className={field.error}>{error}</p>}
      {msg && <p role="status" className="text-sm">{msg}</p>}
    </div>
  );
}

export function ComplaintDetailPage({ ticket }: { ticket: string }) {
  const { api, departments, me } = useConsole();
  const { t, lang } = useI18n();
  const now = useNow(30_000);
  const q = useAsync(() => api.complaint(ticket), [api, ticket]);
  const [tl, setTl] = useState<TimelineFilter>("all");
  const [resolving, setResolving] = useState(false);
  const noteRef = useRef<HTMLTextAreaElement>(null);
  const back = new URLSearchParams(window.location.search).get("back");
  const backHref = `/admin/complaints${back ? (back.startsWith("?") ? back : `?${back}`) : ""}`;

  if (q.error != null && !q.data) return <ErrorBox error={q.error} onRetry={q.reload} />;
  if (!q.data)
    return (
      <div role="status" aria-busy="true" className="space-y-5">
        <span className="sr-only">{t("d.loading", { t: ticket })}</span>
        <Skeleton className="h-4 w-28" />
        <div className="space-y-3 rounded-card bg-white p-5 shadow-card ring-1 ring-line">
          <Skeleton className="h-7 w-72 max-w-full" />
          <Skeleton className="h-4 w-2/3" />
          <Skeleton className="h-3.5 w-1/2" />
        </div>
        <div className="grid items-start gap-5 lg:grid-cols-12">
          <div className="space-y-5 lg:col-span-8">
            {[0, 1, 2].map((i) => (
              <div key={i} className="space-y-3 rounded-card bg-white p-5 shadow-card ring-1 ring-line">
                <Skeleton className="h-4 w-40" />
                <Skeleton className="h-3.5 w-full" />
                <Skeleton className="h-3.5 w-11/12" />
                <Skeleton className="h-3.5 w-3/4" />
              </div>
            ))}
          </div>
          <div className="space-y-4 lg:col-span-4">
            <Skeleton className="h-20 w-full rounded-card" />
            <Skeleton className="h-72 w-full rounded-card" />
          </div>
        </div>
      </div>
    );
  const d = q.data;
  const lastNote = [...d.timeline].reverse().find((e) => e.kind === "note")?.text;
  const fields = Object.entries(d.fields ?? {}).filter(([, v]) => v != null && v !== "");

  const location =
    lang === "hi"
      ? placeLine(d, "hi", ["area", "district", "state"]) || d.location_text || "—"
      : [d.location_text, ...[d.area_name, d.district_name, d.state_name].filter((x) => x && !(d.location_text ?? "").includes(x))].filter(Boolean).join(", ") || "—";
  const SourceIcon = d.source === "voice" ? PhoneIncoming : d.source === "web" ? MessageSquareText : FilePlus2;
  const facts: { key: string; icon: LucideIcon; label: string; value: React.ReactNode; wide?: boolean }[] = [
    { key: "name", icon: UserRound, label: t("d.name"), value: d.citizen_name || <span className="text-ink-faint">{t("d.notGiven")}</span> },
    { key: "phone", icon: Phone, label: t("d.phone"), value: <MaskedPhone last4={d.caller_phone_last4} /> },
    { key: "loc", wide: true, icon: MapPin, label: t("d.location"), value: <>{location}{d.pincode ? ` ${d.pincode}` : ""}</> },
    ...(d.landmark_text && lang === "en" ? [{ key: "lm", icon: Landmark, label: t("d.landmark"), value: d.landmark_text }] : []),
    {
      key: "filed",
      wide: true,
      icon: SourceIcon,
      label: t("d.filed"),
      value: (
        <>
          {d.source === "voice" ? t("d.viaVoice") : d.source === "web" ? t("d.viaWeb") : t("d.viaAdmin")}, {formatDateTime(d.call_started_at ?? d.created_at)}
          {d.call_duration_s ? `, ${formatDuration(d.call_duration_s)}` : ""}
          {d.language ? ` · ${d.language === "hi" ? t("d.langHi") : d.language === "en" ? t("d.langEn") : d.language === "hinglish" && lang === "hi" ? "हिंग्लिश" : titleCase(d.language)}` : ""}
        </>
      ),
    },
  ];

  return (
    <div className="space-y-5 pb-24 md:pb-0">
      <Link to={backHref} className="inline-flex items-center gap-1 text-sm font-semibold text-ink-soft hover:text-ink"><ArrowLeft aria-hidden="true" className="size-4" />{t("detail.back")}</Link>
      {q.error != null && <ErrorBox error={q.error} onRetry={q.reload} compact />}
      <header className="rounded-card bg-white p-4 shadow-card ring-1 ring-line sm:p-5">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <h1 className="text-xl font-bold tracking-tight text-ink md:text-2xl"><TicketId id={d.ticket_id} /></h1>
          <span className="flex flex-wrap items-center gap-1.5">
            <StatusBadge status={d.status} />
            <PriorityBadge priority={d.priority} />
            <SlaChip complaint={d} now={now} />
          </span>
        </div>
        <p className="mt-2 text-base font-medium text-ink" lang={lang === "hi" && d.description ? (d.language === "en" ? "en" : "hi") : "en"}>{lang === "hi" ? d.description || d.summary_en || "—" : d.summary_en || d.description || "—"}</p>
        <p className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[13px] text-ink-soft">
          <span className="inline-flex items-center gap-1.5"><Tag aria-hidden="true" className="size-3.5" />{departmentName(departments, d.department_code, lang)} › {subcategoryName(d, lang) || titleCase(d.subcategory)}</span>
          {d.office && lang === "en" && <span className="inline-flex items-center gap-1.5"><Building2 aria-hidden="true" className="size-3.5" />{d.office.name}</span>}
          {d.assignee && <span className="inline-flex items-center gap-1.5"><UserRoundCheck aria-hidden="true" className="size-3.5" />{d.assignee.name}</span>}
          <span className="inline-flex items-center gap-1.5"><CalendarDays aria-hidden="true" className="size-3.5" />{t("d.filedOn", { when: formatDateTime(d.created_at) })}</span>
        </p>
      </header>

      <div className="grid items-start gap-5 lg:grid-cols-12">
        <div className="min-w-0 space-y-5 lg:col-span-8">
          <Card title={t("detail.citizen")} icon={UserRound}>
            <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
              {facts.map((x) => {
                const Icon = x.icon;
                return (
                  <div key={x.key} className={`flex gap-3 ${x.wide ? "sm:col-span-2" : ""}`}>
                    <span aria-hidden="true" className="grid size-8 shrink-0 place-items-center rounded-lg bg-slate-100 text-ink-soft"><Icon className="size-4" /></span>
                    <div className="min-w-0">
                      <dt className="text-xs font-medium text-ink-soft">{x.label}</dt>
                      <dd className="text-sm font-medium text-ink">{x.value}</dd>
                    </div>
                  </div>
                );
              })}
            </dl>
            {!!d.earlier_complaints_count && <p className="mt-4 inline-flex items-center gap-1.5 rounded-full bg-accent-50 px-3 py-1 text-[13px] font-semibold text-accent-800 ring-1 ring-inset ring-accent-200"><History aria-hidden="true" className="size-3.5" />{t("detail.earlier", { n: d.earlier_complaints_count })}</p>}
          </Card>

          <Card title={t("detail.said")} icon={Quote}>
            <div className="grid gap-4 md:grid-cols-2">
              <blockquote lang={d.language === "en" ? "en" : "hi"} className="relative whitespace-pre-line rounded-xl bg-canvas p-4 pl-5 text-[15px] leading-[1.7] text-ink ring-1 ring-inset ring-line before:absolute before:inset-y-3 before:left-0 before:w-1 before:rounded-r-full before:bg-brand-600">
                {d.description || "—"}
              </blockquote>
              {(() => {
                const summary = (
                  <>
                    <p className="mt-1 text-[15px] text-ink" lang="en">{d.summary_en || "—"}</p>
                    <p className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-ink-soft"><Sparkles aria-hidden="true" className="size-3.5" />{t("detail.machine")}</p>
                    {fields.length > 0 && (
                      <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 border-t border-line pt-3 text-sm" lang="en">
                        {fields.map(([k, v]) => (
                          <div key={k} className="contents"><dt className="text-ink-soft">{titleCase(k)}</dt><dd className="font-medium">{String(v)}</dd></div>
                        ))}
                      </dl>
                    )}
                  </>
                );
                // Hindi officers read the citizen's own words first; the English machine summary is one tap away.
                return lang === "hi" ? (
                  <details className="group rounded-xl p-1">
                    <summary className="flex min-h-11 cursor-pointer list-none items-center gap-1.5 text-sm font-semibold text-brand-700 [&::-webkit-details-marker]:hidden">
                      <ChevronRight aria-hidden="true" className="size-4 transition-transform group-open:rotate-90" />
                      {t("d.machineSummary")}
                    </summary>
                    {summary}
                  </details>
                ) : (
                  <div className="rounded-xl p-1">
                    <p className="text-xs font-semibold uppercase tracking-wide text-ink-faint">{t("detail.summary")}</p>
                    {summary}
                  </div>
                );
              })()}
            </div>
          </Card>

          {(d.recording_url || d.recording_available || (d.transcript && d.transcript.length > 0)) && (
            <Card id="conversation" className="scroll-mt-20" title={d.recording_url ? t("detail.recording") : t("rec.conversation")} icon={AudioLines} actions={(() => {
              const note = recordingNote({ url: d.recording_url, available: d.recording_available, source: d.source });
              return note ? <span className="inline-flex items-center gap-1.5 text-xs font-medium text-ink-faint"><VolumeX aria-hidden="true" className="size-3.5" />{t(note)}</span> : null;
            })()}>
              <Recording url={d.recording_url} transcript={d.transcript} available={d.recording_available} citizenName={d.citizen_name} ticketId={d.ticket_id} />
            </Card>
          )}

          <Followups d={d} />

          <Card title={t("detail.timeline")} icon={History} actions={<TimelineFilters events={d.timeline} value={tl} onChange={setTl} />}>
            <Timeline events={d.timeline} filter={tl} now={now} />
          </Card>
        </div>

        <aside className="min-w-0 space-y-4 lg:sticky lg:top-[75px] lg:col-span-4 lg:-mx-1 lg:max-h-[calc(100dvh-90px)] lg:overflow-y-auto lg:px-1 lg:pt-px lg:pb-2 scroll-quiet" aria-label="Actions">
          <div className="rounded-card bg-white p-4 shadow-card ring-1 ring-line">
            <CallCitizen
              ticket={d.ticket_id}
              citizenName={d.citizen_name}
              call={{ ...d.call, officer_phone_last4: d.call.officer_phone_last4 ?? me.phone_last4 }}
              now={now}
              facts={{ problem: d.summary_en, landmark: d.landmark_text, lastNote }}
              onChanged={q.reload}
              onAddNote={() => noteRef.current?.focus()}
              onResolve={() => setResolving(true)}
            />
          </div>
          <div className="divide-y divide-line rounded-card bg-white shadow-card ring-1 ring-line">
            <div className="p-4"><Assignment d={d} onSaved={q.reload} /></div>
            <div className="p-4"><StatusChange d={d} onSaved={q.reload} /></div>
            <div className="p-4"><NoteBox d={d} onSaved={q.reload} textRef={noteRef} /></div>
            <div className="p-4"><Escalation d={d} onSaved={q.reload} /></div>
          </div>
        </aside>
      </div>
      {resolving && <ResolveSheet ticket={d.ticket_id} onClose={() => setResolving(false)} onDone={() => { setResolving(false); q.reload(); }} />}
    </div>
  );
}
