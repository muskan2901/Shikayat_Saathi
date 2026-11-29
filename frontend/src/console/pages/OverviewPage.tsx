// National / region overview (03 §3): KPI strip, tile map drill, dept × region heat table, trend,
// top problems, offices needing attention, follow-up funnel, live call feed. Every number links to the queue.
import {
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  Building2,
  ChartLine,
  CircleCheck,
  Clock3,
  FilePlus2,
  Flame,
  Grid3x3,
  Inbox,
  Map as MapIcon,
  Pause,
  PhoneCall,
  PhoneIncoming,
  Play,
  Radio,
  Shuffle,
  Table2,
  TriangleAlert,
  Workflow,
  XCircle,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { FollowupStats, LiveFeed, Named, OfficeLeader, StatsSummary } from "../api/types";
import { departmentName, useAsync, useConsole } from "../context";
import { FilterBar, lockedBy, STATE_LIST, stateName, useFilterNav, useScopedFilters } from "../components/FilterBar";
import { HeatTable, METRIC_LABEL, type MapMetric, RegionRanking, RegionTable, ScaleLegend, Sparkline, TileMap, TopProblems, TrendChart, TrendTable, metricValue } from "../components/charts";
import { drill, effectiveRange, type Filters, updateFilters, withFilters } from "../lib/filters";
import { formatDay, formatHoursAsDays, formatNumber, formatPct, formatSpan, formatTime } from "../lib/format";
import { Link, navigate } from "../router";
import { Card, ErrorBox, TicketId } from "../ui/primitives";
import { Badge, button, cx, EmptyState, field, PageHeader, Segmented, Skeleton, SkeletonBlock, table } from "../../ui/kit";

/** Overview → queue carries every filter, with the overview's implied 30-day range made explicit. */
export function toQueue(f: Filters, patch: Partial<Filters> = {}): string {
  const base: Filters = f.range || f.from || f.to ? f : { ...f, range: "30d" };
  return withFilters("/admin/complaints", { ...base, page: undefined, sort: undefined, ...patch });
}

/** Snapshot numbers ("open now", "breached now") have no period: their queue carries no date range. */
export const toQueueNow = (f: Filters, patch: Partial<Filters> = {}) => toQueue(f, { range: undefined, from: undefined, to: undefined, dateField: undefined, ...patch });

type Better = "lower" | "higher" | "neutral";
function Delta({ value, prev, kind, better }: { value: number | null; prev?: number | null; kind: "pct" | "pp" | "days"; better: Better }) {
  if (value == null || prev == null) return <p className="text-xs text-ink-faint">No earlier period to compare</p>;
  const diff = value - prev;
  if (Math.abs(diff) < 1e-9) return <p className="text-xs font-medium text-ink-soft">No change</p>;
  const up = diff > 0;
  const word = better === "neutral" ? (up ? "more" : "fewer") : (better === "lower") !== up ? "better" : "worse";
  const amount =
    kind === "pp" ? `${Math.abs(diff * 100).toFixed(1)} pp` : kind === "days" ? formatHoursAsDays(Math.abs(diff)) : prev ? `${Math.abs(Math.round((diff / prev) * 100))}%` : formatNumber(Math.abs(diff));
  const Icon = up ? ArrowUpRight : ArrowDownRight;
  return (
    <p className="flex items-center gap-1.5 text-xs">
      <span
        className={cx(
          "inline-flex items-center gap-0.5 rounded-full px-1.5 py-0.5 font-semibold tabular-nums",
          word === "worse" ? "bg-danger-bg text-vermilion-dark" : word === "better" ? "bg-met-bg text-met-fg" : "bg-slate-100 text-ink-soft",
        )}
      >
        <Icon aria-hidden="true" className="size-3.5" strokeWidth={2.5} />
        {amount}
      </span>
      <span className="font-medium text-ink-soft">{word}</span>
    </p>
  );
}

type Kpi = { label: string; icon: LucideIcon; value: React.ReactNode; sub?: string | null; delta: React.ReactNode; spark?: number[] | null; to?: string; anchor?: string; hint: string; alert?: boolean; cta?: string };

function Kpis({ s, f }: { s: StatsSummary; f: Filters }) {
  const tiles: Kpi[] = [
    { label: "Open", icon: Inbox, value: formatNumber(s.open.value), delta: <Delta value={s.open.value} prev={s.open.prev} kind="pct" better="lower" />, spark: s.open.spark, to: toQueueNow(f, { status: ["new", "acknowledged", "in_progress", "escalated"] }), hint: "Snapshot now, vs 7 days ago" },
    { label: "New today", icon: FilePlus2, value: formatNumber(s.new_today.value), delta: <Delta value={s.new_today.value} prev={s.new_today.prev} kind="pct" better="neutral" />, spark: s.new_today.spark, to: toQueue(f, { range: "today" }), hint: "Since 00:00 IST, vs same weekday last week" },
    {
      label: "SLA breached", icon: TriangleAlert, alert: true, value: formatNumber(s.sla_breached.value),
      sub: s.sla_breached.breach_rate != null ? `${formatPct(s.sla_breached.breach_rate, 1)} breach rate in period` : null,
      delta: <Delta value={s.sla_breached.breach_rate ?? null} prev={s.sla_breached.breach_rate_prev} kind="pp" better="lower" />, spark: s.sla_breached.spark, to: toQueueNow(f, { sla: "breached" }), hint: "Open and past due now (any filing date)",
    },
    { label: "Median time to resolve", icon: Clock3, value: formatHoursAsDays(s.median_resolve_hours.value), sub: s.median_resolve_hours.p90 != null ? `P90 ${formatHoursAsDays(s.median_resolve_hours.p90)}` : null, delta: <Delta value={s.median_resolve_hours.value} prev={s.median_resolve_hours.prev} kind="days" better="lower" />, spark: s.median_resolve_hours.spark, to: toQueue(f, { dateField: "resolved" }), hint: "Complaints resolved in the period (by resolved date)" },
    { label: "Callback success", icon: PhoneCall, value: formatPct(s.callback_success.value), sub: s.callback_success.complaints_with_update_rate != null ? `${formatPct(s.callback_success.complaints_with_update_rate)} heard an update` : null, delta: <Delta value={s.callback_success.value} prev={s.callback_success.prev} kind="pp" better="higher" />, spark: s.callback_success.spark, to: toQueueNow(f, { callback: "failed" }), cta: "Complaints with failed update calls", hint: "Share of due citizen-update calls that connected in the period. The queue lists complaints (any filing date) whose update call failed." },
    { label: "Resolution rate", icon: CircleCheck, value: formatPct(s.resolution_rate.value), sub: s.resolution_rate.rejection_rate != null ? `Rejected ${formatPct(s.resolution_rate.rejection_rate)}` : null, delta: <Delta value={s.resolution_rate.value} prev={s.resolution_rate.prev} kind="pp" better="higher" />, spark: s.resolution_rate.spark, to: toQueue(f, { status: ["resolved", "closed"] }), hint: "Of complaints filed in the period" },
  ];
  return (
    <ul className="stagger-in grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
      {tiles.map((t) => {
        const Icon = t.icon;
        return (
          <li key={t.label} className="min-w-0">
            <KpiLink
              to={t.to}
              anchor={t.anchor}
              title={t.hint}
              className="group relative flex h-full flex-col gap-2 overflow-hidden rounded-card bg-white p-4 shadow-card ring-1 ring-line transition-[box-shadow,transform] duration-300 ease-[cubic-bezier(0.2,0.8,0.2,1)] hover:-translate-y-1 hover:shadow-pop hover:ring-brand-200"
            >
              {t.alert && <span aria-hidden="true" className="absolute inset-x-0 top-0 h-0.5 bg-vermilion" />}
              <span className="flex items-start justify-between gap-2">
                <span className="text-[13px] font-semibold leading-5 text-ink-soft">{t.label}</span>
                <span aria-hidden="true" className={cx("grid size-7 shrink-0 place-items-center rounded-lg", t.alert ? "bg-danger-bg text-vermilion" : "bg-brand-50 text-brand-600")}>
                  <Icon className="size-4" />
                </span>
              </span>
              <span className={cx("text-kpi font-bold tabular-nums", t.alert ? "text-vermilion-dark" : "text-ink")}>{t.value}</span>
              <span className="min-h-4 text-xs text-ink-soft">{t.sub}</span>
              {t.delta}
              <span className="mt-auto block pt-1">
                <Sparkline values={t.spark} label={`${t.label} trend`} tone={t.alert ? "danger" : "brand"} />
              </span>
              {t.cta && <span className="-mt-1 inline-flex items-center gap-1 text-[11px] font-semibold text-brand-700">{t.cta}<ArrowRight aria-hidden="true" className="size-3" /></span>}
              <span className="sr-only">. {t.hint}.{t.to ? ` Open ${t.cta ?? "in the queue"}.` : ""}</span>
            </KpiLink>
          </li>
        );
      })}
    </ul>
  );
}

function KpiLink({ to, anchor, ...rest }: { to?: string; anchor?: string; title: string; className: string; children: React.ReactNode }) {
  if (to) return <Link to={to} {...rest} />;
  return (
    <a
      href={anchor}
      onClick={(e) => {
        e.preventDefault();
        document.querySelector(anchor ?? "")?.scrollIntoView({ behavior: window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
      }}
      {...rest}
    />
  );
}

function KpiSkeleton() {
  return (
    <div role="status" aria-busy="true" className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
      <span className="sr-only">Loading the headline numbers…</span>
      {Array.from({ length: 6 }, (_, i) => (
        <div key={i} className="space-y-3 rounded-card bg-white p-4 shadow-card ring-1 ring-line">
          <Skeleton className="h-3.5 w-2/3" />
          <Skeleton className="h-8 w-1/2" />
          <Skeleton className="h-3 w-3/4" />
          <Skeleton className="h-7 w-full" />
        </div>
      ))}
    </div>
  );
}

function Leaderboard({ f }: { f: Filters }) {
  const { api, departments } = useConsole();
  const [rank, setRank] = useState<"count" | "rate">("count");
  const key = withFilters("", f);
  const q = useAsync<OfficeLeader[]>(() => api.offices(f, rank), [api, key, rank]);
  // Count mode is about absolute load: offices with nothing breached right now aren't "needing attention".
  const rows = (q.data ?? []).filter((o) => rank === "rate" || o.open_breached > 0);
  const hasTrend = rows.some((o) => o.trend && o.trend.length > 1);
  return (
    <Card title="Offices needing attention" icon={Building2} description={rank === "count" ? "Open and past due right now (any filing date)" : "Breach rate of complaints filed in the period (offices with 30+ only)"} padded={false} actions={
      <Segmented label="Rank by" value={rank} onChange={setRank} options={[{ value: "count", label: "Count" }, { value: "rate", label: "Rate" }]} />
    }>
      {q.error != null ? <div className="px-4 pb-4"><ErrorBox error={q.error} onRetry={q.reload} compact /></div> : !q.data ? <SkeletonBlock className="px-5 pb-5" lines={5} /> : rows.length === 0 ? <EmptyState icon={CircleCheck} title="No office has open breached complaints." /> : (
        <div className={table.wrap}>
          <table className={`${table.table} min-w-[36rem]`}>
            <caption className="sr-only">Offices ranked by {rank === "count" ? "open breached count" : "breach rate (offices with 20+ complaints)"}</caption>
            <thead className={table.thead}><tr><th className={table.th}>Office</th><th className={table.th}>Owner / oldest with</th><th className={`${table.th} text-right`}>Breached now</th><th className={`${table.th} text-right`}>Oldest overdue</th><th className={`${table.th} text-right`}>Rate (period)</th>{hasTrend && <th className={table.th}>Trend</th>}</tr></thead>
            <tbody>
              {rows.slice(0, 10).map((o) => (
                <tr key={o.office_id} className={table.tr}>
                  <th scope="row" className={`${table.td} min-w-[13rem] max-w-72 font-medium`}>
                    <Link to={toQueueNow(f, { office: o.office_id, sla: "breached" })} className="text-brand-700 underline-offset-4 hover:underline">{o.office_name}</Link>
                    <span className="block text-xs font-normal text-ink-faint">{departmentName(departments, o.department_code)}</span>
                  </th>
                  <td className={`${table.td} text-ink-soft`}>
                    <span className="block truncate">{o.owner ?? o.district_name ?? "—"}</span>
                    {o.oldest_assignee && <span className="block truncate text-xs text-ink-faint">oldest with {o.oldest_assignee}</span>}
                  </td>
                  <td className={`${table.td} text-right`}><span className="inline-flex min-w-8 justify-center rounded-full bg-danger-bg px-2 font-bold tabular-nums text-vermilion-dark">{formatNumber(o.open_breached)}</span></td>
                  <td className={`${table.td} whitespace-nowrap text-right tabular-nums`}>{o.oldest_overdue_hours != null ? formatSpan(o.oldest_overdue_hours * 3_600_000) : "—"}</td>
                  <td className={`${table.td} text-right tabular-nums`}>{o.too_few_to_rate ? <span className="text-xs text-ink-faint">too few</span> : formatPct(o.breach_rate)}</td>
                  {hasTrend && <td className={`${table.td} w-24`}><Sparkline values={o.trend} label={`${o.office_name} breached trend`} tone="danger" /></td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

function Funnel({ f }: { f: Filters }) {
  const { api } = useConsole();
  const key = withFilters("", f);
  const q = useAsync<FollowupStats>(() => api.followups(f), [api, key]);
  return (
    <Card id="followups" className="scroll-mt-24" title="Follow-up effectiveness" icon={Workflow} description="How far reminders had to climb before someone acted">
      {q.error != null ? <ErrorBox error={q.error} onRetry={q.reload} compact /> : !q.data ? <SkeletonBlock lines={4} /> : (() => {
        const d = q.data;
        const top = Math.max(1, d.funnel[0]?.count ?? 1);
        const stats: [string, React.ReactNode, boolean?][] = [
          ["Reminders sent", <>{formatNumber(d.reminders_sent.sms + d.reminders_sent.whatsapp + d.reminders_sent.voice)} <span className="text-xs font-normal text-ink-soft">SMS {formatNumber(d.reminders_sent.sms)} · WA {formatNumber(d.reminders_sent.whatsapp)} · voice {formatNumber(d.reminders_sent.voice)}</span></>],
          ["SMS delivered / calls answered", d.sms_note || d.voice_note ? <span className="text-sm font-semibold text-soon-fg">{[d.sms_note && "SMS not sent", d.voice_note && "calls not placed"].filter(Boolean).join(" · ")} (provider not configured)</span> : `${formatPct(d.delivery_rate)} / ${formatPct(d.answer_rate)}`],
          ["Response rate", formatPct(d.response_rate)],
          ["Median time to respond", formatHoursAsDays(d.median_response_hours)],
          ["Escalations per 100", d.escalations_per_100 != null ? d.escalations_per_100.toFixed(1) : "—"],
          ["Reached super admin", formatNumber(d.reached_super_admin), true],
        ];
        return (
          <div className="space-y-5">
            <ol className="space-y-2" aria-label="Follow-up ladder funnel">
              {d.funnel.map((s, i) => {
                const last = i === d.funnel.length - 1;
                return (
                  <li key={s.rung} className="grid grid-cols-[8.5rem_1fr_6.5rem] items-center gap-3 text-sm">
                    <span className="truncate font-medium">{i > 0 && <span aria-hidden="true" className="text-ink-faint">↳ </span>}{s.label}</span>
                    <span className="h-2.5 overflow-hidden rounded-full bg-slate-100" aria-hidden="true">
                      <span className={cx("block h-full rounded-full", last ? "bg-vermilion" : "bg-brand-600")} style={{ width: `${Math.max(2, (s.count / top) * 100)}%` }} />
                    </span>
                    <span className="text-right tabular-nums"><span className="font-semibold">{formatNumber(s.count)}</span> <span className="text-xs text-ink-faint">({formatPct(s.count / top)})</span></span>
                  </li>
                );
              })}
            </ol>
            <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-xl bg-line ring-1 ring-line md:grid-cols-3">
              {stats.map(([k, v, bad]) => (
                <div key={k} className="bg-white p-3">
                  <dt className="text-xs font-medium text-ink-soft">{k}</dt>
                  <dd className={cx("mt-0.5 text-base font-bold tabular-nums", bad && "text-vermilion")}>{v}</dd>
                </div>
              ))}
            </dl>
          </div>
        );
      })()}
    </Card>
  );
}

const LIVE_TEXT: Record<string, string> = { on_call: "On call", filed: "Filed", dropped: "Dropped before filing", general: "Routed to General" };
const LIVE_ICON: Record<string, { icon: LucideIcon; cls: string }> = {
  on_call: { icon: Radio, cls: "bg-danger-bg text-vermilion" },
  filed: { icon: PhoneIncoming, cls: "bg-met-bg text-met-fg" },
  dropped: { icon: XCircle, cls: "bg-slate-100 text-ink-soft" },
  general: { icon: Shuffle, cls: "bg-soon-bg text-soon-fg" },
};

function LiveCalls({ f, pollMs = 15_000 }: { f: Filters; pollMs?: number }) {
  const { api, departments } = useConsole();
  const [paused, setPaused] = useState(false);
  const [feed, setFeed] = useState<LiveFeed | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [tick, setTick] = useState(0);
  const pausedRef = useRef(paused);
  pausedRef.current = paused;
  useEffect(() => {
    let live = true;
    let timer: number | undefined;
    const load = async () => {
      if (!pausedRef.current) {
        try {
          const next = await api.liveCalls(f);
          if (live) { setFeed(next); setError(null); }
        } catch (e) {
          if (live) setError(e);
        }
      }
      if (live) timer = window.setTimeout(load, pollMs);
    };
    void load();
    return () => { live = false; window.clearTimeout(timer); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api, pollMs, tick, withFilters("", { ...f, page: undefined, sort: undefined })]);
  return (
    <Card className="h-full" title={
      <span className="inline-flex items-center gap-2">
        <span aria-hidden="true" className="relative flex size-2.5">
          {!paused && <span className="absolute inline-flex size-full rounded-full bg-vermilion opacity-60 motion-safe:animate-ping" />}
          <span className={cx("relative inline-flex size-2.5 rounded-full", paused ? "bg-slate-400" : "bg-vermilion")} />
        </span>
        {api.capabilities.liveCallStates ? "Live calls" : "Latest voice filings"}
      </span>
    } actions={
      <button type="button" className={button({ variant: "secondary", size: "sm" })} aria-pressed={paused} onClick={() => setPaused((p) => !p)}>
        {paused ? <Play aria-hidden="true" className="size-4" /> : <Pause aria-hidden="true" className="size-4" />}
        {paused ? "Resume" : "Pause"}
      </button>
    }>
      {feed && feed.active_calls == null && <p className="mb-3 text-[13px] text-ink-soft">Complaints filed by voice call, newest first, refreshed every 15 s. In-progress calls appear once the live call feed is connected.</p>}
      {feed && feed.active_calls != null && (
        <p className="mb-3 text-sm">
          {feed.voice_number ?? "Voice line"} · <span className="font-semibold">{formatNumber(feed.active_calls)} active</span> · {formatPct(feed.answer_rate_today, 1)} answered today
        </p>
      )}
      {error != null && <ErrorBox error={error} onRetry={() => setTick((t) => t + 1)} compact />}
      {!feed && error == null && <SkeletonBlock lines={6} />}
      {feed && feed.items.length === 0 && <EmptyState icon={PhoneIncoming} title="No calls yet today." />}
      <ol className="-mx-1 max-h-[34rem] space-y-0.5 overflow-auto px-1" aria-live="polite" aria-label="Recent calls, updated every 15 seconds">
        {feed?.items.map((c) => {
          const meta = LIVE_ICON[c.state] ?? LIVE_ICON.filed;
          const Icon = meta.icon;
          return (
            <li key={c.call_id} className="flex gap-3 rounded-lg p-2 text-sm transition-colors hover:bg-slate-50">
              <span aria-hidden="true" className={cx("mt-0.5 grid size-8 shrink-0 place-items-center rounded-full", meta.cls)}>
                <Icon className="size-4" />
              </span>
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-ink-soft">
                  <span className="font-semibold tabular-nums text-ink">{formatTime(c.at)}</span>
                  {c.language && <span className="rounded bg-slate-100 px-1.5 text-[11px] font-bold uppercase text-ink-soft">{c.language}</span>}
                  <span className="truncate">{[c.district_name, c.state_name].filter(Boolean).join(", ") || "Location not given yet"}</span>
                </p>
                <p className="mt-0.5 font-medium">
                  {c.state === "on_call" && <>On call{c.started_at ? ` · ${formatSpan(Date.now() - new Date(c.started_at).getTime())}` : ""}</>}
                  {c.state === "filed" && c.ticket_id && <>Filed <Link to={`/admin/complaints/${encodeURIComponent(c.ticket_id)}`} className="text-brand-700 underline-offset-4 hover:underline"><TicketId id={c.ticket_id} className="text-[13px]" /></Link>{c.department_code ? <span className="text-ink-soft"> → {departmentName(departments, c.department_code)}</span> : ""}</>}
                  {c.state === "filed" && !c.ticket_id && "Filed"}
                  {(c.state === "dropped" || c.state === "general") && <>{LIVE_TEXT[c.state]}{c.ticket_id ? <> · <Link to={`/admin/complaints/${encodeURIComponent(c.ticket_id)}`} className="text-brand-700 underline-offset-4 hover:underline"><TicketId id={c.ticket_id} className="text-[13px]" /></Link></> : ""}</>}
                </p>
              </div>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}

export default function OverviewPage({ search }: { search: string }) {
  const { api, me, departments } = useConsole();
  const scoped = useScopedFilters(search, window.location.pathname);
  const f = scoped.filters;
  const go = useFilterNav(window.location.pathname);
  const lock = lockedBy(me.scopes, me.role);
  const state = f.state ?? lock.state;
  const district = f.district ?? lock.district;
  const level: "state" | "district" | "area" = !state ? "state" : !district ? "district" : "area";
  const key = withFilters("", f);
  const deptName = (c: string | null | undefined) => departmentName(departments, c);

  const [metric, setMetric] = useState<MapMetric>("breach_rate");
  const [asTable, setAsTable] = useState(false);
  const [showAllHeat, setShowAllHeat] = useState(false);
  const [heatRank, setHeatRank] = useState<"count" | "rate">("count");
  const [smooth, setSmooth] = useState(true);
  const [trendTable, setTrendTable] = useState(false);

  const summary = useAsync(() => api.summary(f), [api, key]);
  const regions = useAsync(() => api.regions(f, level), [api, key, level]);
  const heat = useAsync(() => api.heat(f, level === "state" ? "state" : "district"), [api, key, level]);
  const trend = useAsync(() => api.trend(f), [api, key]);
  const top = useAsync(() => api.topProblems(f), [api, key]);
  const districtList = useAsync<Named[]>(() => (state ? api.districts(state) : Promise.resolve([])), [api, state]);
  const areaList = useAsync<Named[]>(() => (district ? api.areas(district) : Promise.resolve([])), [api, district]);

  const districtName = districtList.data?.find((d) => d.code === district)?.name ?? lock.districtName ?? (district ? `District ${district}` : "");

  const pick = (code: number) => {
    if (level === "state") go(drill(f, { state: code }));
    else if (level === "district") go(drill(f, { state, district: code }));
    else navigate(toQueue(f, { state, district, area: code }));
  };

  const tiles =
    level === "state"
      ? STATE_LIST.map((s) => ({ code: s.code, label: s.iso, full: s.name_en, row: s.row, col: s.col }))
      : (regions.data ?? []).map((r) => ({ code: r.code, label: r.name, full: r.name }));
  // Districts/areas with no complaints still appear when the geo list is available.
  if (level !== "state") {
    const extra = (level === "district" ? districtList.data : areaList.data) ?? [];
    for (const d of extra) if (!tiles.some((t) => t.code === d.code)) tiles.push({ code: d.code, label: d.name, full: d.name });
  }
  const rated = (regions.data ?? []).filter((r) => r.total >= 30);
  const maxMetric = Math.max(0, ...rated.map((r) => metricValue(r, metric) ?? 0));

  const range = effectiveRange(f, new Date(), "30d");
  const period = range.from && range.to ? `${formatDay(range.from)} – ${formatDay(range.to)}` : range.from ? `Since ${formatDay(range.from)}` : "All time";
  const title = level === "state" ? "National overview" : level === "district" ? stateName(state) : districtName;
  const linkCls = "font-medium text-brand-700 underline-offset-4 hover:underline";

  return (
    <div className="space-y-5">
      <PageHeader
        title={title}
        eyebrow={
          <nav aria-label="Region">
            <ol className="flex flex-wrap items-center gap-1.5">
              <li>{lock.state ? <span>India</span> : <Link to={withFilters(window.location.pathname, updateFilters(f, { state: undefined }))} className={linkCls}>India</Link>}</li>
              {state && (<><li aria-hidden="true" className="text-slate-400">/</li><li>{district && !lock.district ? <Link to={withFilters(window.location.pathname, updateFilters(f, { district: undefined }))} className={linkCls}>{stateName(state)}</Link> : <span aria-current={!district ? "page" : undefined}>{stateName(state)}</span>}</li></>)}
              {district && (<><li aria-hidden="true" className="text-slate-400">/</li><li aria-current="page">{districtName}</li></>)}
            </ol>
          </nav>
        }
        description={<>{period} (IST){summary.data ? <> · <span className="font-semibold text-ink tabular-nums">{formatNumber(summary.data.total)}</span> complaints filed</> : null}</>}
        actions={
          <Link to={toQueueNow(f, level === "state" ? { sla: "breached" } : { state, district, sla: "breached" })} className={button({ variant: "secondary" })}>
            <TriangleAlert aria-hidden="true" className="size-4 text-vermilion" />
            {level === "state" ? "Breached queue" : `Breached queue · ${title}`}
            <ArrowRight aria-hidden="true" className="size-4" />
          </Link>
        }
      />
      <FilterBar filters={f} path={window.location.pathname} total={summary.data?.total ?? null} fallbackRange="30d" notice={scoped.notice} onDismissNotice={scoped.dismiss} />

      {summary.error != null ? <ErrorBox error={summary.error} onRetry={summary.reload} /> : !summary.data ? <KpiSkeleton /> : <Kpis s={summary.data} f={f} />}

      <div className="grid gap-5 xl:grid-cols-12">
        <Card className="xl:col-span-7" icon={MapIcon} title={level === "state" ? "India, by state" : level === "district" ? `${stateName(state)} districts` : `${districtName} areas`}
          actions={
            <>
              <label htmlFor="map-metric" className="sr-only">Colour by</label>
              <select id="map-metric" value={metric} onChange={(e) => setMetric(e.target.value as MapMetric)} className={`${field.select} !min-h-8 max-w-[13rem] text-[13px]`}>
                {(Object.keys(METRIC_LABEL) as MapMetric[]).map((m) => <option key={m} value={m}>Colour: {METRIC_LABEL[m]}</option>)}
              </select>
              <Segmented label="View" value={asTable ? "table" : "map"} onChange={(v) => setAsTable(v === "table")} options={[{ value: "map", label: "Map", icon: MapIcon }, { value: "table", label: "Table", icon: Table2 }]} />
            </>
          }>
          {regions.error != null ? <ErrorBox error={regions.error} onRetry={regions.reload} compact /> : !regions.data ? <Skeleton className="aspect-[4/3] w-full" /> : asTable ? (
            <RegionTable rows={regions.data} metric={metric} onPick={pick} deptName={deptName} caption={`${METRIC_LABEL[metric]} by ${level}`} />
          ) : (
            <div className="space-y-3">
              <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_15rem]">
                <TileMap tiles={tiles} rows={regions.data} metric={metric} onPick={pick} grid={level === "state"} deptName={deptName} />
                <div className="border-line lg:border-l lg:pl-5"><RegionRanking rows={regions.data} metric={metric} onPick={pick} /></div>
              </div>
              <ScaleLegend metric={metric} max={maxMetric} />
              {level === "state" && <p className="text-xs text-ink-faint">Schematic tile map: each square is a state or UT placed roughly where it sits. {regions.data.length} of {STATE_LIST.length} states and UTs have complaints in this period; the dashed ones are not in the pilot yet. Click a state to see its districts.</p>}
              {level === "area" && <p className="text-xs text-ink-faint">Click an area to open its queue.</p>}
            </div>
          )}
        </Card>
        <Card className="xl:col-span-5" icon={Grid3x3} title={`Department × ${level === "state" ? "state" : "district"}`} description="SLA breach rate · click a cell to open its queue"
          actions={<Segmented label="Order rows by" value={heatRank} onChange={setHeatRank} options={[{ value: "count", label: "Most breached" }, { value: "rate", label: "Rate" }]} />}>
          {heat.error != null ? <ErrorBox error={heat.error} onRetry={heat.reload} compact /> : !heat.data ? <SkeletonBlock lines={8} /> : (
            <>
              <HeatTable data={heat.data} deptName={(c) => departmentName(departments, c)} deptShort={(c) => departments.find((d) => d.code === c)?.short ?? departmentName(departments, c).slice(0, 4)} limit={showAllHeat ? null : 10} rank={heatRank}
                onRow={(code) => go(level === "state" ? drill(f, { state: code }) : drill(f, { state, district: code }))}
                onCell={(code, dept) => navigate(toQueue(f, level === "state" ? { state: code, dept: f.dept.includes(dept) ? f.dept : [...f.dept, dept] } : { state, district: code, dept: f.dept.includes(dept) ? f.dept : [...f.dept, dept] }))}
                onCol={(dept) => go(updateFilters(f, { dept: f.dept.includes(dept) ? f.dept : [...f.dept, dept] }))} />
              {heat.data.rows.length > 10 && (
                <button type="button" className={`${button({ variant: "ghost", size: "sm" })} mt-2`} onClick={() => setShowAllHeat((v) => !v)}>{showAllHeat ? "Show top 10" : `Show all ${heat.data.rows.length}`}</button>
              )}
            </>
          )}
        </Card>
      </div>

      <div className="grid gap-5 xl:grid-cols-12">
        <Card className="xl:col-span-7" icon={ChartLine} title="Daily trend" description={`${period} (IST). Open breached is the end-of-day snapshot.`} actions={
          <>
            <label className="inline-flex min-h-8 cursor-pointer items-center gap-2 rounded-control px-2 text-[13px] font-medium text-ink-soft hover:bg-slate-100">
              <input type="checkbox" checked={smooth} onChange={(e) => setSmooth(e.target.checked)} className={field.checkbox} /> 7-day average
            </label>
            <Segmented label="Trend view" value={trendTable ? "table" : "chart"} onChange={(v) => setTrendTable(v === "table")} options={[{ value: "chart", label: "Chart", icon: ChartLine }, { value: "table", label: "Table", icon: Table2 }]} />
          </>
        }>
          {trend.error != null ? <ErrorBox error={trend.error} onRetry={trend.reload} compact /> : !trend.data ? <Skeleton className="h-60 w-full" /> : trendTable ? <TrendTable points={trend.data} /> : (
            <TrendChart points={trend.data} smooth={smooth} onBrush={(from, to) => go(updateFilters(f, { from, to, range: undefined }))} />
          )}
        </Card>
        <Card className="xl:col-span-5" icon={Flame} title="Top problems" actions={<Badge tone="neutral" size="sm">vs previous period</Badge>}>
          {top.error != null ? <ErrorBox error={top.error} onRetry={top.reload} compact /> : !top.data ? <SkeletonBlock lines={8} /> : (
            <TopProblems items={top.data} deptName={(c) => departmentName(departments, c)} onPick={(p) => navigate(toQueue(f, { dept: f.dept.includes(p.department_code) ? f.dept : [...f.dept, p.department_code], sub: p.subcategory ?? undefined, q: p.subcategory ? f.q : p.label }))} />
          )}
        </Card>
      </div>

      <div className="grid gap-5 xl:grid-cols-12">
        <div className="min-w-0 space-y-5 xl:col-span-8">
          <Leaderboard f={f} />
          <Funnel f={f} />
        </div>
        <div className="min-w-0 xl:col-span-4"><LiveCalls f={f} /></div>
      </div>
    </div>
  );
}
