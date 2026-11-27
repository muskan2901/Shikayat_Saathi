import { useEffect, useState } from "react";
import type { Category, Priority } from "../api/types";
import { useAdmin } from "./AdminApp";
import { CATEGORY_LABEL, PRIORITY_LABEL, PriorityBadge, STATUS_LABEL, StatusBadge, formatDate, subcategoryLabel } from "./format";
import { Link, navigate } from "./router";
import { ErrorBox, Loading } from "./States";
import { CATEGORIES, PRIORITIES, STATUSES, type Status } from "./types";
import { useAsync } from "./useAsync";

export const PAGE_SIZE = 20;

const pick = <T extends string>(v: string | null, allowed: readonly T[]): T | "" =>
  v && (allowed as readonly string[]).includes(v) ? (v as T) : "";

/** Filters live in the URL so they survive reload and the back button. */
export function ComplaintsPage({ params }: { params: URLSearchParams }) {
  const { api } = useAdmin();
  const q = params.get("q") ?? "";
  const category = pick<Category>(params.get("category"), CATEGORIES);
  const status = pick<Status>(params.get("status"), STATUSES);
  const priority = pick<Priority>(params.get("priority"), PRIORITIES);
  const page = Math.max(1, Number(params.get("page")) || 1);

  const [search, setSearch] = useState(q);
  useEffect(() => setSearch(q), [q]);

  const update = (changes: Record<string, string>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) (v ? next.set(k, v) : next.delete(k));
    if (!("page" in changes)) next.delete("page");
    const s = next.toString();
    navigate(`/admin/complaints${s ? `?${s}` : ""}`, { replace: "q" in changes && !!changes.q });
  };

  // Debounced search: query the API 300 ms after typing stops.
  useEffect(() => {
    if (search === q) return;
    const t = window.setTimeout(() => update({ q: search }), 300);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search]);

  const result = useAsync(
    () => api.list({ q, category, status, priority, limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE }),
    [api, q, category, status, priority, page],
  );
  const data = result.data;
  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;
  const filtered = Boolean(q || category || status || priority);

  const select = "min-h-11 rounded-lg border-2 border-slate-300 bg-white px-2 focus:border-indigo-600";

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Complaints</h1>

      <form role="search" className="grid gap-3 rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200 sm:grid-cols-2 lg:grid-cols-5"
            onSubmit={(e) => { e.preventDefault(); update({ q: search }); }}>
        <div className="flex flex-col gap-1 lg:col-span-2">
          <label htmlFor="f-q" className="text-sm font-semibold">Search ticket ID or location</label>
          <input id="f-q" type="search" value={search} onChange={(e) => setSearch(e.target.value)}
                 placeholder="e.g. SIM-SS-2025 or Indore" className={select} />
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor="f-category" className="text-sm font-semibold">Category</label>
          <select id="f-category" value={category} onChange={(e) => update({ category: e.target.value })} className={select}>
            <option value="">All categories</option>
            {CATEGORIES.map((c) => <option key={c} value={c}>{CATEGORY_LABEL[c]}</option>)}
          </select>
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor="f-status" className="text-sm font-semibold">Status</label>
          <select id="f-status" value={status} onChange={(e) => update({ status: e.target.value })} className={select}>
            <option value="">All statuses</option>
            {STATUSES.map((s) => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}
          </select>
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor="f-priority" className="text-sm font-semibold">Priority</label>
          <select id="f-priority" value={priority} onChange={(e) => update({ priority: e.target.value })} className={select}>
            <option value="">All priorities</option>
            {PRIORITIES.map((p) => <option key={p} value={p}>{PRIORITY_LABEL[p]}</option>)}
          </select>
        </div>
        {filtered && (
          <div className="sm:col-span-2 lg:col-span-5">
            <button type="button" onClick={() => { setSearch(""); navigate("/admin/complaints"); }}
                    className="text-sm font-semibold text-indigo-800 underline">
              Clear filters
            </button>
          </div>
        )}
      </form>

      <p role="status" aria-live="polite" className="text-sm text-slate-700">
        {data && !result.loading
          ? data.total === 0
            ? "No complaints found."
            : `Showing ${data.offset + 1}–${data.offset + data.items.length} of ${data.total}`
          : ""}
      </p>

      {result.error && <ErrorBox error={result.error} onRetry={result.reload} />}
      {result.loading && !data && <Loading label="Loading complaints…" />}

      {data && data.items.length === 0 && !result.loading && (
        <div className="rounded-xl bg-white p-8 text-center shadow-sm ring-1 ring-slate-200">
          <p className="text-lg font-semibold">No complaints match.</p>
          <p className="text-slate-700">{filtered ? "Try different filters or clear them." : "Complaints from the citizen app will appear here."}</p>
        </div>
      )}

      {data && data.items.length > 0 && (
        <div className="overflow-x-auto rounded-xl bg-white shadow-sm ring-1 ring-slate-200" aria-busy={result.loading}>
          <table className="min-w-full text-left text-sm">
            <caption className="sr-only">Complaints, page {page} of {pages}</caption>
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-700">
              <tr>
                {["Ticket ID", "Category", "Subcategory", "Citizen", "Location", "Priority", "Status", "Created"].map((h) => (
                  <th key={h} scope="col" className="whitespace-nowrap px-3 py-3">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.items.map((c) => (
                <tr key={c.id} className="hover:bg-indigo-50/50">
                  <th scope="row" className="whitespace-nowrap px-3 py-3 font-mono font-semibold">
                    <Link to={`/admin/complaints/${c.id}`} className="text-indigo-800 underline-offset-2 hover:underline">
                      {c.ticket_id}
                    </Link>
                  </th>
                  <td className="px-3 py-3">{CATEGORY_LABEL[c.category]}</td>
                  <td className="px-3 py-3">{subcategoryLabel(c.subcategory)}</td>
                  <td className="px-3 py-3">{c.citizen_name}</td>
                  <td className="max-w-56 px-3 py-3">{c.location}</td>
                  <td className="px-3 py-3"><PriorityBadge priority={c.priority} /></td>
                  <td className="px-3 py-3"><StatusBadge status={c.status} /></td>
                  <td className="whitespace-nowrap px-3 py-3">{formatDate(c.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {data && data.total > PAGE_SIZE && (
        <nav aria-label="Pagination" className="flex items-center justify-between gap-2">
          <button type="button" disabled={page <= 1} onClick={() => update({ page: String(page - 1) })}
                  className="min-h-11 rounded-lg bg-white px-4 font-semibold ring-1 ring-slate-300 disabled:opacity-40">
            ← Previous
          </button>
          <span className="text-sm text-slate-700">Page {page} of {pages}</span>
          <button type="button" disabled={page >= pages} onClick={() => update({ page: String(page + 1) })}
                  className="min-h-11 rounded-lg bg-white px-4 font-semibold ring-1 ring-slate-300 disabled:opacity-40">
            Next →
          </button>
        </nav>
      )}
    </div>
  );
}
