// Complaint queue (03 §5.1): SLA chips, breached first, URL sort + pagination, bulk acknowledge, CSV export.
import { useEffect, useState } from "react";
import { ApiError } from "../api/client";
import type { ComplaintRow, Facets } from "../api/types";
import { departmentName, useAsync, useConsole } from "../context";
import { FilterBar, stateName, useFilterNav, useScopedFilters } from "../components/FilterBar";
import { type Filters, updateFilters, withFilters } from "../lib/filters";
import { placeLine, rowTitle, subcategoryName } from "../lib/l10n";
import { formatDateTime, formatSpan, formatTime, formatNumber, titleCase } from "../lib/format";
import { useI18n, type MsgKey } from "../lib/i18n";
import { Link } from "../router";
import { ErrorBox, PriorityBadge, SlaChip, StatusBadge, TicketId, useNow } from "../ui/primitives";
import { Avatar, button, cx, EmptyState, field, PageHeader, Skeleton, table } from "../../ui/kit";
import { ArrowDown, ArrowUp, CheckCheck, ChevronLeft, ChevronRight, ChevronsUpDown, Clock3, Download, MapPin, PhoneCall, PhoneMissed, SearchX, Tag } from "lucide-react";

const PAGE_SIZE = 20;

/** Sorts the server supports (06-api-as-built): one direction each, except age. */
const SORTS: { value: string; label: MsgKey }[] = [
  { value: "-sla", label: "sort.sla" },
  { value: "-priority", label: "sort.priority" },
  { value: "-created", label: "sort.oldest" },
  { value: "created", label: "sort.newest" },
];

function csvCell(v: unknown) {
  const s = v == null ? "" : String(v);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

/** CSV of the selected rows. Never includes any phone field (03 §5.2). */
export function toCsv(rows: ComplaintRow[]): string {
  const head = ["ticket_id", "department", "subcategory", "summary", "status", "priority", "state", "district", "area", "assigned_to", "created_at", "sla_due_at"];
  const lines = rows.map((r) =>
    [r.ticket_id, r.department_code, r.subcategory, r.summary_en ?? r.description, r.status, r.priority, r.state_name, r.district_name, r.area_name, r.assignee?.name, r.created_at, r.sla_due_at]
      .map(csvCell)
      .join(","),
  );
  return [head.join(","), ...lines].join("\n");
}

const quickViews = (f: Filters): { label: MsgKey; filters: Filters }[] => {
  const base: Filters = { ...f, status: [], sla: undefined, assigned: undefined, page: undefined };
  return [
    { label: "q.all", filters: base },
    { label: "q.breached", filters: { ...base, sla: "breached" } },
    { label: "q.dueToday", filters: { ...base, sla: "due_today" } },
    { label: "q.new", filters: { ...base, status: ["new"] } },
    { label: "q.mine", filters: { ...base, assigned: "me" } },
  ];
};

export function QueuePage({ search, path }: { search: string; path: string }) {
  const { api, me, departments } = useConsole();
  const { lang, t } = useI18n();
  const now = useNow();
  const scoped = useScopedFilters(search, path);
  const filters = scoped.filters;
  const go = useFilterNav(path);
  const key = withFilters("", filters);
  const list = useAsync(() => api.complaints(filters, PAGE_SIZE), [api, key]);
  const facets = useAsync<Facets | null>(
    () =>
      api.facets(filters).catch((e: unknown) => {
        console.warn("Filter counts unavailable; options are shown without counts.", e);
        return null;
      }),
    [api, key],
  );
  // The server's facets carry every SLA option with the list's own filters; older backends don't, so count those per option.
  const facetSla = facets.data?.sla;
  const needSla = !facets.loading && !(facetSla && ["on_track", "due_soon", "due_today", "breached"].every((k) => facetSla[k] != null));
  const slaCounts = useAsync<Record<string, number> | null>(
    () =>
      (needSla && api.slaCounts ? api.slaCounts(filters) : Promise.resolve(null)).catch((e: unknown) => {
        console.warn("SLA option counts unavailable; options are shown without counts.", e);
        return null;
      }),
    [api, needSla, withFilters("", { ...filters, sla: undefined, page: undefined, sort: undefined })],
  );
  const [selected, setSelected] = useState<string[]>([]);
  const [bulkBusy, setBulkBusy] = useState(false);
  const [bulkResult, setBulkResult] = useState<string | null>(null);

  const triage = filters.dept.length === 1 && filters.dept[0] === "general";
  const sort = filters.sort ?? "-sla";
  const page = filters.page ?? 1;
  const items = list.data?.items ?? [];
  const total = list.data?.total ?? null;
  const pages = total != null ? Math.max(1, Math.ceil(total / PAGE_SIZE)) : 1;

  // A page past the end (old link, or the list shrank) jumps to the last real page.
  useEffect(() => {
    if (total != null && total > 0 && page > pages) go({ ...filters, page: pages }, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [total, page, pages]);

  const where = [filters.district ? null : stateName(filters.state), filters.dept.map((d) => departmentName(departments, d)).join(", ")].filter(Boolean).join(" ");

  // SLA and priority sort one way only on the server; age toggles oldest/newest.
  const setSort = (k: string) => go(updateFilters(filters, { sort: k === "created" && sort === "-created" ? "created" : `-${k}` }));
  const toggle = (t: string) => setSelected((s) => (s.includes(t) ? s.filter((x) => x !== t) : [...s, t]));

  const bulkAck = async () => {
    setBulkBusy(true);
    setBulkResult(null);
    let ok = 0;
    const failed: string[] = [];
    for (const t of selected) {
      try {
        await api.acknowledge(t);
        ok += 1;
      } catch (e) {
        failed.push(`${t}: ${e instanceof ApiError && e.detail ? e.detail : e instanceof Error ? e.message : "failed"}`);
      }
    }
    setBulkBusy(false);
    setBulkResult(`${ok} acknowledged${failed.length ? `, ${failed.length} failed: ${failed.join("; ")}` : "."}`);
    setSelected([]);
    list.reload();
  };

  const exportCsv = () => {
    const rows = items.filter((r) => selected.includes(r.ticket_id));
    const blob = new Blob([toCsv(rows)], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `complaints-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const linkTo = (t: string) => `/admin/complaints/${encodeURIComponent(t)}?back=${encodeURIComponent(search)}`;
  const th = (extra = "") => `${table.th} !px-2.5 first:!pl-4 last:!pr-4 ${extra}`;
  const td = (extra = "") => `${table.td} !px-2.5 first:!pl-4 last:!pr-4 ${extra}`;

  return (
    <div>
      <PageHeader
        title={triage ? t("q.triage") : t("q.title")}
        description={triage ? t("q.triageDesc") : t("q.desc")}
      />
      <nav aria-label="Quick views" className="mb-4 flex flex-wrap gap-x-1 border-b border-line max-sm:gap-1.5 max-sm:border-0">
        {quickViews(filters).map((v) => {
          const href = withFilters(path, v.filters);
          const active = withFilters(path, { ...filters, page: undefined, sort: undefined }) === withFilters(path, { ...v.filters, sort: undefined });
          return (
            <Link key={v.label} to={href} aria-current={active ? "true" : undefined}
              className={cx("relative -mb-px inline-flex min-h-11 shrink-0 items-center whitespace-nowrap border-b-2 px-3 text-sm font-semibold transition-colors",
                "max-sm:mb-0 max-sm:min-w-11 max-sm:justify-center max-sm:rounded-full max-sm:border-0 max-sm:px-3.5 max-sm:ring-1 max-sm:ring-inset",
                active ? "border-brand-700 text-brand-800 max-sm:bg-brand-700 max-sm:text-white max-sm:ring-brand-700" : "border-transparent text-ink-soft hover:border-line-strong hover:text-ink max-sm:bg-white max-sm:ring-line-strong")}>
              {t(v.label)}
            </Link>
          );
        })}
      </nav>
      <FilterBar filters={filters} path={path} total={total} facets={facets.data} slaCounts={slaCounts.data} notice={scoped.notice} onDismissNotice={scoped.dismiss} />

      {selected.length > 0 && me.role !== "officer" && (
        <div className="fixed inset-x-3 bottom-20 z-40 mx-auto flex max-w-2xl animate-rise-in flex-wrap items-center gap-2 rounded-2xl bg-ink p-2 pl-4 text-white shadow-pop md:bottom-6" role="region" aria-label="Bulk actions">
          <span className="text-sm font-semibold"><span className="tabular-nums">{selected.length}</span> selected</span>
          <span className="ml-auto flex flex-wrap gap-2">
            <button type="button" className={button({ variant: "secondary", size: "sm", className: "!bg-white/10 !text-white !ring-white/20 hover:!bg-white/20 !shadow-none" })} onClick={exportCsv}>
              <Download aria-hidden="true" className="size-4" />Export CSV
            </button>
            <button type="button" className={button({ variant: "secondary", size: "sm", className: "!bg-transparent !text-white/80 !ring-0 !shadow-none hover:!text-white" })} onClick={() => setSelected([])}>Clear selection</button>
            <button type="button" className={button({ size: "sm", className: "!bg-white !text-ink hover:!bg-brand-50" })} disabled={bulkBusy} onClick={() => void bulkAck()}>
              <CheckCheck aria-hidden="true" className="size-4" />{bulkBusy ? "Acknowledging…" : "Acknowledge"}
            </button>
          </span>
        </div>
      )}
      {bulkResult && (
        <p role="status" className="mb-3 flex items-center gap-2 rounded-xl bg-white p-3 text-sm shadow-card ring-1 ring-line">
          <CheckCheck aria-hidden="true" className="size-4 text-met-fg" />{bulkResult}
        </p>
      )}

      {list.error != null ? (
        <ErrorBox
          error={
            list.error instanceof ApiError && where
              ? new ApiError(list.error.status, list.error.message.replace("Couldn't load complaints", `Couldn't load complaints for ${where}`))
              : list.error
          }
          onRetry={list.reload}
        />
      ) : list.loading && !list.data ? (
        <div className="rounded-card bg-white shadow-card ring-1 ring-line">
          <span className="sr-only" role="status">{t("q.loading")}</span>
          {Array.from({ length: 8 }, (_, i) => (
            <div key={i} className="flex items-center gap-4 border-b border-line px-4 py-4 last:border-0">
              <Skeleton className="h-6 w-24 rounded-full" />
              <Skeleton className="h-4 w-36" />
              <Skeleton className="h-4 flex-1" />
              <Skeleton className="hidden h-6 w-20 rounded-full sm:block" />
            </div>
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-card bg-white shadow-card ring-1 ring-line">
          <EmptyState icon={SearchX} title={t("q.empty")} action={
            filters.sla ? (
              <button type="button" className={button({ variant: "secondary" })} onClick={() => go(updateFilters(filters, { sla: undefined }))}>
                {t("q.clearSla")}
              </button>
            ) : filters.status.length ? (
              <button type="button" className={button({ variant: "secondary" })} onClick={() => go(updateFilters(filters, { status: [] }))}>
                {t("q.clearStatus")}
              </button>
            ) : null
          }>
            {t("q.emptyHint")}
          </EmptyState>
        </div>
      ) : (
        <>
          {/* Desktop table */}
          <div className={cx("hidden overflow-hidden rounded-card bg-white shadow-card ring-1 ring-line transition-opacity lg:block", list.loading && "opacity-60")} aria-busy={list.loading}>
            <div className="max-h-[calc(100dvh-12rem)] overflow-auto">
              <table className={table.table}>
                <caption className="sr-only">Complaints, sorted by {sort.replace("-", "")} {sort.startsWith("-") ? "descending" : "ascending"}</caption>
                <thead className={table.thead}>
                  <tr>
                    <th scope="col" className={th("w-10")}>
                      {me.role !== "officer" && (
                        <input type="checkbox" aria-label="Select all on this page" className={field.checkbox}
                          checked={items.length > 0 && items.every((r) => selected.includes(r.ticket_id))}
                          onChange={(e) => setSelected(e.target.checked ? items.map((r) => r.ticket_id) : [])} />
                      )}
                    </th>
                    {[
                      ["sla", "SLA"],
                      [null, "Complaint"],
                      [null, "Location"],
                      ["priority", "Priority"],
                      [null, "Status"],
                      [null, "Assigned to"],
                      ["created", "Age"],
                      [null, "Callback"],
                    ].map(([k, label]) => {
                      const on = k && sort.replace("-", "") === k;
                      const SortIcon = on ? (sort.startsWith("-") ? ArrowDown : ArrowUp) : ChevronsUpDown;
                      return (
                        <th key={label} scope="col" className={th()} aria-sort={on ? (sort.startsWith("-") ? "descending" : "ascending") : undefined}>
                          {k ? (
                            <button type="button" className={cx("-mx-1.5 inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 font-semibold hover:bg-slate-200/60 hover:text-ink", on && "text-brand-800")} onClick={() => setSort(k)}>
                              {label}
                              <SortIcon aria-hidden="true" className={cx("size-3.5", !on && "text-ink-faint")} />
                            </button>
                          ) : (
                            label
                          )}
                        </th>
                      );
                    })}
                  </tr>
                </thead>
                <tbody>
                  {items.map((r) => {
                    const sel = selected.includes(r.ticket_id);
                    return (
                      <tr key={r.ticket_id} className={cx(table.tr, sel && "bg-brand-50/70")}>
                        <td className={td()}>
                          {me.role !== "officer" && (
                            <input type="checkbox" aria-label={`Select ${r.ticket_id}`} className={field.checkbox} checked={sel} onChange={() => toggle(r.ticket_id)} />
                          )}
                        </td>
                        <td className={td()}><SlaChip complaint={r} now={now} /></td>
                        <td className={td("min-w-[16rem] max-w-[24rem]")}>
                          <Link to={linkTo(r.ticket_id)} className="group block">
                            <span className="line-clamp-2 font-medium text-ink group-hover:text-brand-800 group-hover:underline group-hover:underline-offset-4">{rowTitle(r, lang)}</span>
                            <span className="mt-0.5 flex min-w-0 items-center gap-1.5 text-xs text-ink-soft">
                              <TicketId id={r.ticket_id} className="shrink-0 text-brand-700" />
                              <span aria-hidden="true">·</span>
                              <span className="truncate">{departmentName(departments, r.department_code, lang)} › {subcategoryName(r, lang) || titleCase(r.subcategory)}</span>
                            </span>
                          </Link>
                        </td>
                        <td className={td("max-w-[10rem]")}>
                          <p className="truncate">{placeLine(r, lang, ["area"]) || r.location_text || "—"}</p>
                          <p className="truncate text-xs text-ink-soft">{placeLine(r, lang, ["district", "state"])}</p>
                        </td>
                        <td className={td()}><PriorityBadge priority={r.priority} /></td>
                        <td className={td()}><StatusBadge status={r.status} /></td>
                        <td className={td("whitespace-nowrap")}>
                          {r.assignee?.name ? (
                            <span className="flex items-center gap-2" title={r.assignee.name}><Avatar name={r.assignee.name} size="sm" /><span className="max-w-24 truncate">{r.assignee.name}</span></span>
                          ) : <span className="text-ink-faint">{t("q.unassigned")}</span>}
                        </td>
                        <td className={td("whitespace-nowrap tabular-nums text-ink-soft")} title={formatDateTime(r.created_at)}>{formatSpan(now.getTime() - new Date(r.created_at).getTime())}</td>
                        <td className={td("whitespace-nowrap")}>
                          {r.last_callback ? (
                            <span title={formatDateTime(r.last_callback.at)} className={cx("inline-flex items-center gap-1.5 text-[13px]", r.last_callback.ok ? "text-met-fg" : "text-vermilion")}>
                              {r.last_callback.ok ? <PhoneCall aria-hidden="true" className="size-3.5" /> : <PhoneMissed aria-hidden="true" className="size-3.5" />}
                              <span className="sr-only">{r.last_callback.ok ? "Delivered" : "Failed"} </span><span className="tabular-nums">{formatTime(r.last_callback.at)}</span>
                            </span>
                          ) : (
                            <span className="text-ink-faint">—</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
          {/* Phone / tablet cards */}
          <ul className="space-y-3 lg:hidden">
            <li className="flex flex-wrap items-center justify-end gap-2 text-sm">
              <label htmlFor="q-sort" className="font-medium text-ink-soft">{t("q.sort")}</label>
              <select id="q-sort" className={`${field.select} !min-h-9 max-sm:!min-h-11 text-[13px]`} value={sort} onChange={(e) => go(updateFilters(filters, { sort: e.target.value }))}>
                {SORTS.map((s) => <option key={s.value} value={s.value}>{t(s.label)}</option>)}
              </select>
            </li>
            {items.map((r) => (
              <li key={r.ticket_id}>
                <Link to={linkTo(r.ticket_id)} className="block space-y-2 rounded-card bg-white p-4 shadow-card ring-1 ring-line transition-shadow hover:shadow-raised hover:ring-brand-200">
                  <span className="flex flex-wrap items-center gap-1.5"><SlaChip complaint={r} now={now} /><PriorityBadge priority={r.priority} /><StatusBadge status={r.status} /></span>
                  <span className="block font-semibold leading-snug text-ink">{rowTitle(r, lang)}</span>
                  <span className="flex items-center gap-1 text-[13px] text-ink-soft"><Tag aria-hidden="true" className="size-3.5" />{departmentName(departments, r.department_code, lang)}{lang === "en" && r.subcategory_name ? ` › ${r.subcategory_name}` : ""}</span>
                  <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] text-ink-soft">
                    <span className="inline-flex items-center gap-1"><MapPin aria-hidden="true" className="size-3.5" />{placeLine(r, lang) || "—"}</span>
                    <span className="inline-flex items-center gap-1"><Clock3 aria-hidden="true" className="size-3.5" />{t("q.old", { span: formatSpan(now.getTime() - new Date(r.created_at).getTime(), lang) })}</span>
                    <TicketId id={r.ticket_id} className="text-xs text-ink-faint" />
                  </span>
                </Link>
              </li>
            ))}
          </ul>
          <nav aria-label="Pages" className="mt-4 flex flex-wrap items-center justify-between gap-3 text-sm">
            <span className="text-ink-soft">
              {t("q.showing", { a: formatNumber((page - 1) * PAGE_SIZE + 1), b: formatNumber((page - 1) * PAGE_SIZE + items.length), n: formatNumber(total) })}
            </span>
            <span className="flex items-center gap-2">
              <button type="button" className={button({ variant: "secondary", size: "sm", className: "max-sm:min-h-11" })} disabled={page <= 1} onClick={() => go({ ...filters, page: page - 1 })}><ChevronLeft aria-hidden="true" className="size-4" />{t("q.prev")}</button>
              <span className="tabular-nums text-ink-soft">{t("q.page", { p: page, n: pages })}</span>
              <button type="button" className={button({ variant: "secondary", size: "sm", className: "max-sm:min-h-11" })} disabled={page >= pages} onClick={() => go({ ...filters, page: page + 1 })}>{t("q.next")}<ChevronRight aria-hidden="true" className="size-4" /></button>
            </span>
          </nav>
        </>
      )}
    </div>
  );
}
