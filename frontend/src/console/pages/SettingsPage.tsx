// Settings, read-only lists for the MVP (03 §7): departments, offices, officers, follow-up rules.
import { useAsync, useConsole, departmentName } from "../context";
import { maskPhone, formatDay, titleCase } from "../lib/format";
import { Link, SETTINGS_TABS, type SettingsTab } from "../router";
import { ErrorBox, Loading } from "../ui/primitives";
import { Badge, EmptyState, PageHeader, table } from "../../ui/kit";
import { Inbox, Lock } from "lucide-react";

const TAB_LABEL: Record<SettingsTab, string> = {
  departments: "Departments",
  offices: "Offices & jurisdictions",
  officers: "Officers & roles",
  "followup-rules": "Follow-up rules",
};

function Table({ head, rows, caption }: { head: string[]; rows: React.ReactNode[][]; caption: string }) {
  if (!rows.length) return <div className="rounded-card bg-white shadow-card ring-1 ring-line"><EmptyState icon={Inbox} title="Nothing set up yet." /></div>;
  return (
    <div className="overflow-hidden rounded-card bg-white shadow-card ring-1 ring-line">
      <div className="max-h-[calc(100dvh-16rem)] overflow-auto">
        <table className={table.table}>
          <caption className="sr-only">{caption}</caption>
          <thead className={table.thead}>
            <tr>{head.map((h) => <th key={h} scope="col" className={table.th}>{h}</th>)}</tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className={`${table.tr} align-top`}>{r.map((c, j) => <td key={j} className={`${table.td} align-top ${j === 0 ? "font-medium text-ink" : "text-ink-soft"}`}>{c}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function Departments() {
  const { api } = useConsole();
  const q = useAsync(() => api.departments(), [api]);
  if (q.error != null) return <ErrorBox error={q.error} onRetry={q.reload} />;
  if (!q.data) return <Loading />;
  return (
    <Table caption="Departments" head={["Code", "Name", "Hindi", "Subcategories", "Default SLA", "Helpline", "Active"]}
      rows={q.data.map((d) => [
        <code key="c" className="rounded bg-slate-100 px-1.5 py-0.5 font-ticket text-xs">{d.code}</code>, d.name_en, <span key="h" lang="hi">{d.name_hi ?? "—"}</span>,
        d.subcategories?.map((s) => s.name_en).join(", ") || "—",
        d.default_sla_hours != null ? `${d.default_sla_hours} h` : "—", d.helpline ?? "—", d.active === false ? "No" : "Yes",
      ])} />
  );
}

function Offices() {
  const { api, departments } = useConsole();
  const q = useAsync(() => api.officeList(), [api]);
  if (q.error != null) return <ErrorBox error={q.error} onRetry={q.reload} />;
  if (!q.data) return <Loading />;
  return (
    <Table caption="Offices" head={["Office", "Department", "Level", "Jurisdiction", "Head", "Escalates to", "Active"]}
      rows={q.data.map((o) => [
        o.name_en, departmentName(departments, o.department_code), titleCase(o.level),
        [o.area_name, o.district_name, o.state_name].filter(Boolean).join(", ") || "National",
        o.head_name ?? "—", o.parent_name ?? "—", o.active === false ? "No" : "Yes",
      ])} />
  );
}

function Officers() {
  const { api, departments } = useConsole();
  const q = useAsync(() => api.users(), [api]);
  if (q.error != null) return <ErrorBox error={q.error} onRetry={q.reload} />;
  if (!q.data) return <Loading />;
  return (
    <Table caption="Officers" head={["Name", "Username", "Role", "Office", "Jurisdiction", "Phone", "Status"]}
      rows={q.data.map((u) => [
        <span key="n">{u.name}{u.designation ? <span className="block text-xs text-ink-faint">{u.designation}</span> : null}</span>,
        u.username ?? "—", titleCase(u.role), u.office_name ?? "—",
        u.scopes?.map((s) => [s.department_code ? departmentName(departments, s.department_code) : null, s.state_name, s.district_name, s.area_name].filter(Boolean).join(" · ") || "All India").join("; ") || "—",
        <span key="p" className="font-ticket">{maskPhone(u.phone_last4)}</span>,
        `${titleCase(u.status ?? "active")}${u.on_leave_until ? ` · on leave until ${formatDay(u.on_leave_until)}` : ""}`,
      ])} />
  );
}

function Rules() {
  const { api, departments } = useConsole();
  const q = useAsync(() => api.followupRules(), [api]);
  if (q.error != null) return <ErrorBox error={q.error} onRetry={q.reload} />;
  if (!q.data) return <Loading />;
  return (
    <Table caption="Follow-up rules" head={["Trigger", "Applies to", "Ladder", "Quiet hours", "Active"]}
      rows={q.data.map((r) => [
        <span key="t">{titleCase(r.trigger)}{r.params && Object.keys(r.params).length ? <span className="block text-xs text-ink-faint">{Object.entries(r.params).map(([k, v]) => `${k}: ${String(v)}`).join(", ")}</span> : null}</span>,
        [r.department_code ? departmentName(departments, r.department_code) : "All departments", r.office_name, r.priority ? titleCase(r.priority) : null].filter(Boolean).join(" · "),
        <ol key="l" className="list-decimal pl-4">{r.ladder.map((s, i) => <li key={i}>{titleCase(s.level)}: {s.channels.join(" + ")}{s.wait_min ? `, then wait ${s.wait_min >= 60 ? `${s.wait_min / 60} h` : `${s.wait_min} min`}` : ""}</li>)}</ol>,
        r.respect_quiet_hours === false ? "Ignores quiet hours" : "Respects 21:00–08:00 IST",
        r.active === false ? "No" : "Yes",
      ])} />
  );
}

export function SettingsPage({ tab }: { tab: SettingsTab }) {
  const { me } = useConsole();
  const tabs = me.role === "super_admin" ? SETTINGS_TABS : (["officers"] as SettingsTab[]);
  const current = tabs.includes(tab) ? tab : tabs[0];
  return (
    <div className="space-y-4">
      <PageHeader title="Settings" description="Read-only in this version. To change these, ask the control room." actions={<Badge tone="neutral" icon={Lock}>Read-only</Badge>} className="!mb-2" />
      <nav aria-label="Settings sections" className="scroll-quiet flex gap-1 overflow-x-auto border-b border-line">
        {tabs.map((t) => (
          <Link key={t} to={`/admin/settings/${t}`} aria-current={current === t ? "page" : undefined}
            className={`-mb-px inline-flex min-h-10 shrink-0 items-center whitespace-nowrap border-b-2 px-3 text-sm font-semibold transition-colors ${current === t ? "border-brand-700 text-brand-800" : "border-transparent text-ink-soft hover:border-line-strong hover:text-ink"}`}>
            {TAB_LABEL[t]}
          </Link>
        ))}
      </nav>
      <h2 className="sr-only">{TAB_LABEL[current]}</h2>
      {current === "departments" && <Departments />}
      {current === "offices" && <Offices />}
      {current === "officers" && <Officers />}
      {current === "followup-rules" && <Rules />}
    </div>
  );
}
