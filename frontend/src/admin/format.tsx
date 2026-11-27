import type { Category, Language, Priority } from "../api/types";
import type { Status } from "./types";

export const STATUS_LABEL: Record<Status, string> = {
  new: "New",
  acknowledged: "Acknowledged",
  in_progress: "In progress",
  escalated: "Escalated",
  resolved: "Resolved",
  rejected: "Rejected",
  closed: "Closed",
};

export const CATEGORY_LABEL: Record<Category, string> = {
  municipal: "Municipal",
  electricity: "Electricity",
  cyber_fraud: "Cyber fraud",
  consumer: "Consumer",
};

export const PRIORITY_LABEL: Record<Priority, string> = {
  critical: "Critical",
  high: "High",
  medium: "Medium",
  low: "Low",
};

export const LANGUAGE_LABEL: Record<Language, string> = { en: "English", hi: "Hindi", hinglish: "Hinglish" };

export const subcategoryLabel = (s: string | null) => (s ? s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase()) : "—");

const DATE_TIME = new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "short" });
const DATE = new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium" });

export const formatDateTime = (iso: string) => `${DATE_TIME.format(new Date(iso))} IST`;
export const formatDate = (iso: string) => DATE.format(new Date(iso));

const STATUS_STYLE: Record<Status, string> = {
  new: "bg-blue-100 text-blue-900 ring-blue-300",
  acknowledged: "bg-violet-100 text-violet-900 ring-violet-300",
  in_progress: "bg-amber-100 text-amber-900 ring-amber-300",
  escalated: "bg-orange-100 text-orange-900 ring-orange-300",
  resolved: "bg-emerald-100 text-emerald-900 ring-emerald-300",
  rejected: "bg-slate-200 text-slate-800 ring-slate-400",
  closed: "bg-slate-100 text-slate-700 ring-slate-300",
};

const PRIORITY_STYLE: Record<Priority, { cls: string; icon: string }> = {
  critical: { cls: "bg-red-700 text-white ring-red-800", icon: "▲▲" },
  high: { cls: "bg-orange-100 text-orange-900 ring-orange-400", icon: "▲" },
  medium: { cls: "bg-sky-100 text-sky-900 ring-sky-300", icon: "■" },
  low: { cls: "bg-slate-100 text-slate-700 ring-slate-300", icon: "▼" },
};

const badge = "inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-0.5 text-sm font-semibold ring-1";

export function StatusBadge({ status }: { status: Status }) {
  return <span className={`${badge} ${STATUS_STYLE[status]}`}>{STATUS_LABEL[status]}</span>;
}

/** Text + shape, so priority is never conveyed by colour alone. */
export function PriorityBadge({ priority }: { priority: Priority }) {
  const s = PRIORITY_STYLE[priority];
  return (
    <span className={`${badge} ${s.cls}`}>
      <span aria-hidden="true" className="text-[0.65rem]">
        {s.icon}
      </span>
      {PRIORITY_LABEL[priority]}
    </span>
  );
}

export function SourceBadge({ source }: { source: "rules" | "admin" }) {
  return source === "admin" ? (
    <span className={`${badge} bg-fuchsia-100 text-fuchsia-900 ring-fuchsia-300`}>Admin override</span>
  ) : (
    <span className={`${badge} bg-slate-100 text-slate-700 ring-slate-300`}>Set by rules</span>
  );
}
