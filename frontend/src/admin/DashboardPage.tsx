import type { Category, Priority } from "../api/types";
import { useAdmin } from "./AdminApp";
import { CATEGORY_LABEL, PRIORITY_LABEL, PriorityBadge, StatusBadge, formatDate } from "./format";
import { Link } from "./router";
import { ErrorBox, Loading } from "./States";
import { CATEGORIES, PRIORITIES } from "./types";
import { useAsync } from "./useAsync";

function Card({ id, label, value, to, tone, sub }: { id: string; label: string; value: number; to: string; tone: string; sub?: React.ReactNode }) {
  return (
    <Link to={to} className={`block rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200 hover:ring-indigo-500`}>
      <p className="text-sm font-medium text-slate-700">{label}</p>
      <p className={`mt-1 text-3xl font-bold ${tone}`} data-testid={`stat-${id}`}>
        {value}
      </p>
      {sub && <p className="mt-1 text-sm font-semibold text-slate-700">{sub}</p>}
    </Link>
  );
}

function Breakdown<K extends string>({
  title,
  keys,
  counts,
  label,
  param,
  bar,
}: {
  title: string;
  keys: K[];
  counts: Record<K, number>;
  label: Record<K, string>;
  param: string;
  bar: (k: K) => string;
}) {
  const max = Math.max(1, ...keys.map((k) => counts[k]));
  return (
    <section aria-labelledby={`${param}-title`} className="rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
      <h2 id={`${param}-title`} className="mb-3 text-lg font-bold">
        {title}
      </h2>
      <table className="w-full text-left">
        <caption className="sr-only">{title}</caption>
        <thead className="sr-only">
          <tr>
            <th scope="col">{param}</th>
            <th scope="col">Complaints</th>
          </tr>
        </thead>
        <tbody>
          {keys.map((k) => (
            <tr key={k}>
              <th scope="row" className="w-32 py-1.5 pr-2 font-medium">
                <Link to={`/admin/complaints?${param}=${k}`} className="hover:underline">
                  {label[k]}
                </Link>
              </th>
              <td className="py-1.5">
                <div className="flex items-center gap-2">
                  <div className="h-3 flex-1 rounded bg-slate-100" aria-hidden="true">
                    <div className={`h-3 rounded ${bar(k)}`} style={{ width: `${(counts[k] / max) * 100}%` }} />
                  </div>
                  <span className="w-8 text-right font-semibold tabular-nums">{counts[k]}</span>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

const PRIORITY_BAR: Record<Priority, string> = {
  critical: "bg-red-700",
  high: "bg-orange-500",
  medium: "bg-sky-500",
  low: "bg-slate-400",
};

export function DashboardPage() {
  const { api } = useAdmin();
  const stats = useAsync(() => api.stats(), [api]);
  const latest = useAsync(() => api.list({ limit: 5, offset: 0 }), [api]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <h1 className="text-2xl font-bold">Dashboard</h1>
        <button type="button" onClick={() => { stats.reload(); latest.reload(); }}
                className="min-h-10 rounded-lg bg-white px-3 text-sm font-semibold ring-1 ring-slate-300 hover:ring-indigo-500">
          Refresh
        </button>
      </div>

      {stats.loading && !stats.data && <Loading label="Loading statistics…" />}
      {stats.error && <ErrorBox error={stats.error} onRetry={stats.reload} />}
      {stats.data && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            <Card id="Total" label="Total" value={stats.data.total} to="/admin/complaints" tone="text-slate-900" />
            <Card id="New" label="New" value={stats.data.by_status.new} to="/admin/complaints?status=new" tone="text-blue-800" />
            <Card id="Critical" label="Critical (all statuses)" value={stats.data.by_priority.critical}
                  to="/admin/complaints?priority=critical" tone="text-red-700"
                  sub={<span data-testid="stat-open-critical">{stats.data.open_critical} still open</span>} />
            <Card id="In progress" label="In progress" value={stats.data.by_status.in_progress} to="/admin/complaints?status=in_progress" tone="text-amber-800" />
            <Card id="Resolved" label="Resolved" value={stats.data.by_status.resolved} to="/admin/complaints?status=resolved" tone="text-emerald-800" />
          </div>
          {stats.data.open_critical > 0 && (
            <p role="status" className="rounded-xl bg-red-50 p-3 font-medium text-red-900 ring-1 ring-red-300">
              {stats.data.open_critical} open critical complaint{stats.data.open_critical === 1 ? "" : "s"} (not yet resolved,
              rejected or closed).{" "}
              <Link to="/admin/complaints?priority=critical" className="underline">
                Review
              </Link>
            </p>
          )}
          <div className="grid gap-4 md:grid-cols-2">
            <Breakdown<Category> title="By category" keys={CATEGORIES} counts={stats.data.by_category}
                                 label={CATEGORY_LABEL} param="category" bar={() => "bg-indigo-500"} />
            <Breakdown<Priority> title="By priority" keys={PRIORITIES} counts={stats.data.by_priority}
                                 label={PRIORITY_LABEL} param="priority" bar={(k) => PRIORITY_BAR[k]} />
          </div>
        </>
      )}

      <section aria-labelledby="latest-title" className="rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
        <h2 id="latest-title" className="mb-3 text-lg font-bold">Latest complaints</h2>
        {latest.loading && !latest.data && <Loading />}
        {latest.error && <ErrorBox error={latest.error} onRetry={latest.reload} />}
        {latest.data && latest.data.items.length === 0 && <p className="text-slate-700">No complaints yet.</p>}
        {latest.data && latest.data.items.length > 0 && (
          <ul className="divide-y divide-slate-100">
            {latest.data.items.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center gap-2 py-2">
                <Link to={`/admin/complaints/${c.id}`} className="font-mono font-semibold text-indigo-800 hover:underline">
                  {c.ticket_id}
                </Link>
                <span className="text-slate-700">{c.location}</span>
                <span className="ml-auto flex gap-2">
                  <PriorityBadge priority={c.priority} />
                  <StatusBadge status={c.status} />
                  <span className="text-sm text-slate-600">{formatDate(c.created_at)}</span>
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
