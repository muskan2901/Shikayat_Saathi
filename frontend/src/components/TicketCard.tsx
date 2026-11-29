import { ArrowRight, BadgeCheck, CircleCheckBig, FlaskConical, Plus } from "lucide-react";
import { useId } from "react";
import type { Language, Priority, Ticket } from "../api/types";
import { ui } from "../i18n/ui";
import { Linkified } from "./Linkified";

const PRIORITY_STYLE: Record<Priority, string> = {
  low: "bg-slate-100 text-slate-800 ring-slate-200",
  medium: "bg-brand-50 text-brand-800 ring-brand-200",
  high: "bg-orange-50 text-orange-900 ring-orange-200",
  critical: "bg-red-50 text-red-900 ring-red-200",
};

type Props = { ticket: Ticket; lang: Language; onNew: () => void };

export function TicketCard({ ticket, lang, onNew }: Props) {
  const titleId = useId();
  return (
    <section aria-labelledby={titleId} data-testid="ticket-card" className="animate-rise-in overflow-hidden rounded-3xl bg-white shadow-raised ring-1 ring-line">
      <div className="flex items-center justify-center gap-2 bg-[repeating-linear-gradient(135deg,#fff3d6_0_12px,#ffecc0_12px_24px)] px-4 py-2 text-center text-xs font-bold uppercase tracking-[0.14em] text-soon-fg">
        <FlaskConical aria-hidden="true" className="size-4" />
        Simulated · Demo only
      </div>
      <div className="relative bg-gradient-to-br from-brand-700 to-brand-900 px-5 pt-5 pb-7 text-white">
        <span aria-hidden="true" className="mb-3 grid size-12 place-items-center rounded-2xl bg-white/15 ring-1 ring-inset ring-white/20">
          <CircleCheckBig className="size-6" />
        </span>
        <h2 id={titleId} className="text-xl font-bold">
          {ui("ticketTitle", lang)}
        </h2>
        <p className="mt-3 text-xs font-medium uppercase tracking-wide text-white/70">{ui("ticketId", lang)}</p>
        <p className="mt-0.5 break-all font-ticket text-[26px] font-semibold leading-tight tracking-tight" data-testid="ticket-id">
          {ticket.ticket_id}
        </p>
      </div>
      {/* perforation */}
      <div aria-hidden="true" className="relative -mt-3 h-6">
        <span className="absolute -left-3 top-0 size-6 rounded-full bg-canvas ring-1 ring-line" />
        <span className="absolute -right-3 top-0 size-6 rounded-full bg-canvas ring-1 ring-line" />
        <span className="absolute inset-x-5 top-3 border-t-2 border-dashed border-line-strong" />
      </div>
      <div className="space-y-5 px-5 pb-5">
        <dl className="grid grid-cols-2 gap-3 text-base">
          <div className="rounded-2xl bg-canvas p-3 ring-1 ring-inset ring-line">
            <dt className="text-[13px] text-ink-soft">{ui("category", lang)}</dt>
            <dd className="mt-0.5 font-semibold">{ticket.category_label}</dd>
          </div>
          <div className="rounded-2xl bg-canvas p-3 ring-1 ring-inset ring-line">
            <dt className="text-[13px] text-ink-soft">{ui("priority", lang)}</dt>
            <dd className="mt-1">
              <span className={`inline-block rounded-full px-2.5 py-0.5 text-sm font-semibold ring-1 ring-inset ${PRIORITY_STYLE[ticket.priority]}`}>
                {ticket.priority_label}
              </span>
            </dd>
          </div>
        </dl>
        <p className="text-base leading-relaxed text-ink">{ticket.summary}</p>
        <div>
          <h3 className="mb-2 font-semibold">{ui("nextSteps", lang)}</h3>
          <ul className="space-y-2 text-base">
            {ticket.next_steps.map((s) => (
              <li key={s} className="flex gap-2.5">
                <ArrowRight aria-hidden="true" className="mt-1 size-4 shrink-0 text-brand-600" />
                <span><Linkified text={s} /></span>
              </li>
            ))}
          </ul>
        </div>
        <div role="note" className="flex gap-3 rounded-2xl bg-soon-bg p-4 text-base text-soon-fg ring-1 ring-inset ring-soon-border/60">
          <BadgeCheck aria-hidden="true" className="mt-0.5 size-5 shrink-0" />
          <div>
            <p className="font-bold" data-testid="ticket-disclaimer" lang="en">
              {ticket.disclaimer}
            </p>
            {ticket.disclaimer_localized !== ticket.disclaimer && <p className="mt-2">{ticket.disclaimer_localized}</p>}
          </div>
        </div>
        <button
          type="button"
          onClick={onNew}
          className="inline-flex min-h-13 w-full items-center justify-center gap-2 rounded-2xl bg-brand-700 px-4 py-3.5 text-base font-semibold text-white shadow-[0_1px_2px_rgb(14_26_46/0.25)] transition-colors hover:bg-brand-800"
        >
          <Plus aria-hidden="true" className="size-5" />
          {ui("newComplaint", lang)}
        </button>
      </div>
    </section>
  );
}
