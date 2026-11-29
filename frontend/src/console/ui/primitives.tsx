// Console building blocks on top of the shared kit (src/ui/kit.tsx): status / priority / SLA chips
// (text + icon, never colour alone), masked phone, ticket id, loading and error states.
import {
  Archive,
  Ban,
  ChevronDown,
  ChevronUp,
  ChevronsUp,
  CircleAlert,
  CircleCheck,
  CircleDot,
  CircleX,
  Eye,
  Hourglass,
  Lock,
  Megaphone,
  Minus,
  RotateCw,
  Timer,
  TriangleAlert,
  Wrench,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useState } from "react";
import { ApiError } from "../api/client";
import type { ComplaintRow, Priority, Status } from "../api/types";
import { maskPhone } from "../lib/format";
import { priorityKey, statusKey, useI18n } from "../lib/i18n";
import { slaInfo, type SlaState } from "../lib/sla";
import { Badge, button, cx, Spinner, type Tone } from "../../ui/kit";

export { Card } from "../../ui/kit";

const STATUS_STYLE: Record<Status, { tone: Tone; icon: LucideIcon }> = {
  new: { tone: "info", icon: CircleDot },
  acknowledged: { tone: "brand", icon: Eye },
  in_progress: { tone: "warning", icon: Wrench },
  escalated: { tone: "danger", icon: Megaphone },
  resolved: { tone: "success", icon: CircleCheck },
  rejected: { tone: "neutral", icon: Ban },
  closed: { tone: "dark", icon: Archive },
};

export function StatusBadge({ status, plain = false }: { status: Status; plain?: boolean }) {
  const { t } = useI18n();
  const s = STATUS_STYLE[status];
  return (
    <Badge tone={s.tone} icon={s.icon} data-status={status}>
      {t(statusKey(status, plain))}
    </Badge>
  );
}

const PRIORITY_STYLE: Record<Priority, { tone: Tone; icon: LucideIcon }> = {
  critical: { tone: "dangerSolid", icon: ChevronsUp },
  high: { tone: "danger", icon: ChevronUp },
  medium: { tone: "info", icon: Minus },
  low: { tone: "neutral", icon: ChevronDown },
};

export function PriorityBadge({ priority }: { priority: Priority }) {
  const { t } = useI18n();
  const s = PRIORITY_STYLE[priority];
  return (
    <Badge tone={s.tone} icon={s.icon} data-priority={priority}>
      {t(priorityKey(priority))}
    </Badge>
  );
}

const SLA_STYLE: Record<SlaState, { tone: Tone; icon: LucideIcon }> = {
  on_track: { tone: "neutral", icon: Timer },
  due_soon: { tone: "warning", icon: Hourglass },
  breached: { tone: "dangerSolid", icon: TriangleAlert },
  met: { tone: "success", icon: CircleCheck },
  missed: { tone: "danger", icon: CircleX },
  none: { tone: "neutral", icon: Minus },
};

/** Re-renders every minute so countdowns stay true while a page is left open. */
export function useNow(intervalMs = 60_000): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = window.setInterval(() => setNow(new Date()), intervalMs);
    return () => window.clearInterval(t);
  }, [intervalMs]);
  return now;
}

export function SlaChip({ complaint, now }: { complaint: Pick<ComplaintRow, "status" | "sla_due_at" | "created_at" | "resolved_at" | "sla_breached_at">; now: Date }) {
  const { t, lang } = useI18n();
  const s = slaInfo(complaint, now, t, lang);
  const st = SLA_STYLE[s.state];
  return (
    <Badge tone={st.tone} icon={st.icon} data-sla={s.state} className="tabular-nums">
      {s.text}
    </Badge>
  );
}

/** Phone numbers are never shown in full, to anyone. Only the last digits the API sends are used. */
export function MaskedPhone({ last4 }: { last4: string | null | undefined }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap font-ticket text-[0.95em]" aria-label={`Phone number hidden, ends in ${(last4 ?? "").slice(-3) || "unknown digits"}`}>
      {maskPhone(last4)} <Lock aria-hidden="true" className="size-3.5 text-ink-faint" />
    </span>
  );
}

export function TicketId({ id, className = "" }: { id: string; className?: string }) {
  return <span className={`font-ticket font-semibold tracking-tight ${className}`}>{id}</span>;
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <p role="status" aria-busy="true" className="flex items-center justify-center gap-2 py-10 text-sm font-medium text-ink-soft">
      <Spinner />
      {label}
    </p>
  );
}

export const errorText = (e: unknown) =>
  e instanceof ApiError ? e.message : e instanceof Error ? `Something went wrong: ${e.message}. Retry.` : "Something went wrong. Retry.";

export function ErrorBox({ error, onRetry, compact = false }: { error: unknown; onRetry?: () => void; compact?: boolean }) {
  const { t } = useI18n();
  return (
    <div role="alert" className={cx("flex flex-wrap items-center gap-3 rounded-xl bg-danger-bg text-red-950 ring-1 ring-inset ring-red-200", compact ? "p-3 text-sm" : "p-4")}>
      <CircleAlert aria-hidden="true" className="size-5 shrink-0 text-vermilion" />
      <p className="min-w-0 flex-1">{errorText(error)}</p>
      {onRetry && (
        <button type="button" onClick={onRetry} className={button({ variant: "dangerSoft", size: "sm" })}>
          <RotateCw aria-hidden="true" className="size-4" />
          {t("error.retry")}
        </button>
      )}
    </div>
  );
}

/** Legacy class map, now backed by the kit's button variants. */
export const btn = {
  primary: button({ variant: "primary" }),
  secondary: button({ variant: "secondary" }),
  danger: button({ variant: "danger" }),
  link: button({ variant: "link" }),
};
