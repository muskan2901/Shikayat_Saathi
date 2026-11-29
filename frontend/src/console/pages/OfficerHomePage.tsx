// Officer home, "My work" (03 §6): mobile-first, Hindi/English, one next-step button per card + call button.
import { useEffect, useState } from "react";
import type { ComplaintRow, OfficerHome } from "../api/types";
import { CallCitizen } from "../components/CallCitizen";
import { ResolveSheet } from "../components/ResolveSheet";
import { departmentName, useAsync, useConsole } from "../context";
import { formatTime } from "../lib/format";
import { type MsgKey, useI18n } from "../lib/i18n";
import { callWindowState, dueTodayIst, slaState } from "../lib/sla";
import { Link, navigate, useLocation } from "../router";
import { placeName, rowTitle } from "../lib/l10n";
import { callBlock } from "../components/CallCitizen";
import { btn, ErrorBox, errorText, Loading, PriorityBadge, SlaChip, TicketId, useNow } from "../ui/primitives";
import { Avatar, button, EmptyState, field, Spinner } from "../../ui/kit";
import { ChevronRight, CircleCheck, Clock3, CircleDot, Eye, Hourglass, MapPin, Megaphone, PartyPopper, Tag, TriangleAlert, Wrench, type LucideIcon } from "lucide-react";

type Bucket = "all" | "late" | "due_today" | "new";

const cacheKey = (id: string) => `shikayat-saathi.console.home.${id}`;

function readCache(id: string): { at: string; data: OfficerHome } | null {
  try {
    const raw = localStorage.getItem(cacheKey(id));
    return raw ? (JSON.parse(raw) as { at: string; data: OfficerHome }) : null;
  } catch {
    return null;
  }
}
function writeCache(id: string, data: OfficerHome) {
  try {
    localStorage.setItem(cacheKey(id), JSON.stringify({ at: new Date().toISOString(), data }));
  } catch {
    /* storage full or blocked: offline copy unavailable, the live list still works */
  }
}

export function bucketOf(r: ComplaintRow, now: Date): Exclude<Bucket, "all"> | null {
  if (slaState(r, now).state === "breached") return "late";
  if (dueTodayIst(r.sla_due_at, now)) return "due_today";
  if (r.status === "new") return "new";
  return null;
}

function NextStep({ r, onDone, onResolve }: { r: ComplaintRow; onDone: () => void; onResolve: () => void }) {
  const { api } = useConsole();
  const { t } = useI18n();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
      onDone();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };
  let label: MsgKey | null = null;
  let act: (() => void) | null = null;
  if (r.status === "new") {
    label = "action.acknowledge";
    act = () => void run(() => api.acknowledge(r.ticket_id));
  } else if (r.status === "acknowledged") {
    label = "action.start";
    act = () => void run(() => api.changeStatus(r.ticket_id, "in_progress", "Work started", false));
  } else if (r.status === "in_progress" || r.status === "escalated") {
    label = "action.resolve";
    act = onResolve;
  }
  if (!label || !act) return null;
  return (
    <div className="flex-1">
      <button type="button" disabled={busy} onClick={act} className={button({ variant: label === "action.resolve" ? "soft" : "secondary", size: "lg", block: true, className: "!text-[16px]" })}>
        {busy ? <Spinner className="size-5" /> : label === "action.resolve" ? <CircleCheck aria-hidden="true" className="size-5" /> : label === "action.start" ? <Wrench aria-hidden="true" className="size-5" /> : <Eye aria-hidden="true" className="size-5" />}
        {busy ? "…" : t(label)}
      </button>
      {error && <p role="alert" className={`${field.error} mt-1`}>{error}</p>}
    </div>
  );
}

function WorkCard({ r, now, onChanged, hideHoursNote }: { r: ComplaintRow; now: Date; onChanged: () => void; hideHoursNote: boolean }) {
  const { departments } = useConsole();
  const { t, lang } = useI18n();
  const [resolving, setResolving] = useState(false);
  return (
    <li className="space-y-3 rounded-sheet bg-white p-4 text-[17px] shadow-card ring-1 ring-line">
      <div className="flex flex-wrap items-center gap-1.5">
        <SlaChip complaint={r} now={now} />
        <PriorityBadge priority={r.priority} />
        <span className="ml-auto text-xs text-ink-faint"><TicketId id={r.ticket_id} /></span>
      </div>
      <p className="text-[17px] font-semibold leading-snug text-ink">{rowTitle(r, lang)}</p>
      <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-ink-soft">
        <span className="inline-flex items-center gap-1"><Tag aria-hidden="true" className="size-3.5" />{departmentName(departments, r.department_code, lang)}</span>
        {(placeName(r, "area", lang) ?? r.location_text ?? r.landmark_text) && <span className="inline-flex items-center gap-1"><MapPin aria-hidden="true" className="size-3.5" />{[placeName(r, "area", lang) ?? r.location_text, lang === "hi" ? null : r.landmark_text].filter(Boolean).join(" · ")}</span>}
      </p>
      <div className="grid grid-cols-2 gap-2">
        <CallCitizen className="contents" ticket={r.ticket_id} citizenName={null} call={{ can_call: r.can_call ?? true }} now={now} size="compact" hideHoursNote={hideHoursNote} onChanged={onChanged} onResolve={() => setResolving(true)} />
        <NextStep r={r} onDone={onChanged} onResolve={() => setResolving(true)} />
      </div>
      <Link to={`/admin/complaints/${encodeURIComponent(r.ticket_id)}`} className="-mx-1 flex min-h-11 items-center justify-between rounded-lg border-t border-line px-1 pt-2 text-[15px] font-semibold text-brand-700 hover:text-brand-900">{t("home.more")}<ChevronRight aria-hidden="true" className="size-5" /></Link>
      {resolving && <ResolveSheet ticket={r.ticket_id} onClose={() => setResolving(false)} onDone={() => { setResolving(false); onChanged(); }} />}
    </li>
  );
}

export function OfficerHomePage() {
  const { api, me } = useConsole();
  const { t, lang } = useI18n();
  const now = useNow();
  const q = useAsync(() => api.officerHome(), [api]);
  // The bucket lives in the URL (?bucket=late) so Back undoes a tap.
  const { search } = useLocation();
  const b = new URLSearchParams(search).get("bucket");
  const bucket: Bucket = b === "late" || b === "due_today" || b === "new" ? b : "all";
  const setBucket = (next: Bucket) => navigate(next === "all" ? "/admin/home" : `/admin/home?bucket=${next}`);
  const [cached] = useState(() => readCache(me.id));

  useEffect(() => {
    if (q.data) writeCache(me.id, q.data);
  }, [q.data, me.id]);

  const data = q.data ?? (q.error != null ? cached?.data : null);
  if (!data) return q.error != null ? <ErrorBox error={q.error} onRetry={q.reload} /> : <Loading />;

  // Buckets are disjoint (Late > Due today > New); everything else is "on track". Together they are every card.
  const counts = {
    late: data.items.filter((r) => bucketOf(r, now) === "late").length,
    due_today: data.items.filter((r) => bucketOf(r, now) === "due_today").length,
    new: data.items.filter((r) => bucketOf(r, now) === "new").length,
  };
  const rest = data.items.length - counts.late - counts.due_today - counts.new;
  const shown = data.items.filter((r) => bucket === "all" || bucketOf(r, now) === bucket);
  const hoursBlocked = data.items.length > 0 && callBlock({ can_call: true }, now) === "outside_hours";
  const win = callWindowState(now);

  const tiles: { key: Exclude<Bucket, "all">; icon: LucideIcon; label: MsgKey; cls: string; iconCls: string }[] = [
    { key: "late", icon: TriangleAlert, label: "home.late", cls: "bg-vermilion text-white ring-vermilion", iconCls: "bg-white/20" },
    { key: "due_today", icon: Hourglass, label: "home.dueToday", cls: "bg-soon-bg text-soon-fg ring-soon-border", iconCls: "bg-white/70" },
    { key: "new", icon: CircleDot, label: "home.new", cls: "bg-white text-brand-800 ring-brand-300", iconCls: "bg-brand-50" },
  ];
  const waiting = data.items.length;

  return (
    <div className="mx-auto max-w-xl space-y-5 text-[17px]">
      <h1 className="sr-only">{t("nav.mywork")}</h1>
      <div className="flex items-center gap-3">
        <Avatar name={me.name} size="lg" />
        <div className="min-w-0">
          <p className="truncate text-xl font-bold tracking-tight">{t("home.greeting", { name: me.name.split(" ")[0] })}</p>
          <p className="text-sm text-ink-soft">{t("home.waiting", { n: waiting })}</p>
        </div>
      </div>
      {q.error != null && (
        <div role="alert" className="rounded-xl bg-soon-bg p-3 text-sm text-soon-fg ring-1 ring-inset ring-soon-border">
          {errorText(q.error)} {cached && `Showing the list saved at ${formatTime(cached.at)} IST.`}
          <button type="button" className={`${btn.link} ml-2`} onClick={q.reload}>{t("action.retry")}</button>
        </div>
      )}
      {data.escalated.length > 0 && (
        <section aria-labelledby="esc-h" className="space-y-3 rounded-sheet bg-gradient-to-br from-vermilion to-vermilion-dark p-4 text-white shadow-raised">
          <h2 id="esc-h" className="flex items-center gap-2 text-lg font-bold"><Megaphone aria-hidden="true" className="size-5" />{t("home.escalated")} <span className="rounded-full bg-white/20 px-2 text-sm tabular-nums">{data.escalated.length}</span></h2>
          <ul className="space-y-1.5">
            {data.escalated.map((r) => (
              <li key={r.ticket_id}>
                <Link to={`/admin/complaints/${encodeURIComponent(r.ticket_id)}`} className="block rounded-xl bg-white/10 p-3 ring-1 ring-inset ring-white/15 hover:bg-white/20">
                  <span className="block font-semibold">{rowTitle(r, lang)}</span>
                  <span className="block text-xs opacity-80"><TicketId id={r.ticket_id.slice(-6)} /></span>
                  <span className="block text-sm">
                    {r.reminders_count ? t("home.reminders", { n: r.reminders_count }) : ""}
                    {r.last_reminder ? ` · ${t("home.lastReminder", { channel: r.last_reminder.channel, time: formatTime(r.last_reminder.at) })}` : ""}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
      <div className="grid grid-cols-3 gap-2.5" role="group" aria-label="Filter my work">
        {tiles.map((x) => {
          const Icon = x.icon;
          const on = bucket === x.key;
          return (
            <button key={x.key} type="button" aria-pressed={on} onClick={() => setBucket(on ? "all" : x.key)}
              className={`flex min-h-[6.5rem] flex-col items-start justify-between gap-2 rounded-2xl p-3 text-left ring-1 ring-inset transition-[transform,box-shadow] active:scale-[0.98] ${x.cls} ${on ? "shadow-raised outline-3 outline-offset-2 outline-ink" : "shadow-card"}`}>
              <span aria-hidden="true" className={`grid size-8 place-items-center rounded-full ${x.iconCls}`}><Icon className="size-[18px]" strokeWidth={2.4} /></span>
              <span className="block">
                <span className="block text-[28px] font-bold leading-none tabular-nums">{counts[x.key]}</span>
                <span className="mt-1 block text-[15px] font-semibold leading-tight">{t(x.label)}</span>
              </span>
            </button>
          );
        })}
      </div>
      {rest > 0 && <p className="-mt-2 text-sm text-ink-soft">+ {t("home.onTrack", { n: rest })}</p>}
      {hoursBlocked && (
        <p role="note" data-testid="hours-note" className="flex items-start gap-2 rounded-xl bg-canvas p-3 text-sm text-ink-soft ring-1 ring-inset ring-line">
          <Clock3 aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          {t("home.callWindow", { next: win.nextOpens === "today" ? (lang === "hi" ? "आज 09:00" : "today 09:00") : lang === "hi" ? "कल 09:00" : "tomorrow 09:00" })}
        </p>
      )}
      <div className="flex items-center justify-between">
        <h2 className="text-base font-bold">{bucket === "all" ? t("home.list") : t(tiles.find((x) => x.key === bucket)!.label)} <span className="font-semibold text-ink-faint tabular-nums">{shown.length}</span></h2>
        {bucket !== "all" && (
          <button type="button" className={button({ variant: "ghost", size: "sm", className: "max-sm:min-h-11" })} onClick={() => setBucket("all")}>{t("home.all")}</button>
        )}
      </div>
      {shown.length === 0 ? (
        <div className="rounded-sheet bg-white shadow-card ring-1 ring-line"><EmptyState icon={PartyPopper} title={t("home.empty")} /></div>
      ) : (
        <ul className="space-y-3">
          {shown.map((r) => <WorkCard key={r.ticket_id} r={r} now={now} onChanged={q.reload} hideHoursNote={hoursBlocked} />)}
        </ul>
      )}
    </div>
  );
}
