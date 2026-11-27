import { useId } from "react";
import type { Language, Priority, Ticket } from "../api/types";
import { ui } from "../i18n/ui";
import { Linkified } from "./Linkified";

const PRIORITY_STYLE: Record<Priority, string> = {
  low: "bg-slate-100 text-slate-800",
  medium: "bg-sky-100 text-sky-900",
  high: "bg-orange-100 text-orange-900",
  critical: "bg-red-100 text-red-900",
};

type Props = { ticket: Ticket; lang: Language; onNew: () => void };

export function TicketCard({ ticket, lang, onNew }: Props) {
  const titleId = useId();
  return (
    <section
      aria-labelledby={titleId}
      data-testid="ticket-card"
      className="overflow-hidden rounded-2xl border-2 border-dashed border-amber-500 bg-white shadow-sm"
    >
      <div className="bg-amber-100 px-4 py-2 text-center text-sm font-bold uppercase tracking-wider text-amber-950">
        Simulated · Demo only
      </div>
      <div className="space-y-4 p-4">
        <h2 id={titleId} className="text-lg font-bold">
          {ui("ticketTitle", lang)}
        </h2>
        <div>
          <p className="text-sm text-slate-700">{ui("ticketId", lang)}</p>
          <p className="break-all font-mono text-2xl font-bold tracking-tight text-brand-900" data-testid="ticket-id">
            {ticket.ticket_id}
          </p>
        </div>
        <dl className="grid grid-cols-2 gap-3 text-base">
          <div>
            <dt className="text-sm text-slate-700">{ui("category", lang)}</dt>
            <dd className="font-semibold">{ticket.category_label}</dd>
          </div>
          <div>
            <dt className="text-sm text-slate-700">{ui("priority", lang)}</dt>
            <dd>
              <span className={`inline-block rounded-full px-3 py-0.5 font-semibold ${PRIORITY_STYLE[ticket.priority]}`}>
                {ticket.priority_label}
              </span>
            </dd>
          </div>
        </dl>
        <p className="text-base">{ticket.summary}</p>
        <div>
          <h3 className="mb-1 font-semibold">{ui("nextSteps", lang)}</h3>
          <ul className="list-disc space-y-1 pl-5 text-base">
            {ticket.next_steps.map((s) => (
              <li key={s}>
                <Linkified text={s} />
              </li>
            ))}
          </ul>
        </div>
        <div role="note" className="rounded-xl bg-amber-50 p-3 text-base text-amber-950 ring-1 ring-amber-300">
          <p className="font-bold" data-testid="ticket-disclaimer" lang="en">
            {ticket.disclaimer}
          </p>
          {ticket.disclaimer_localized !== ticket.disclaimer && <p className="mt-2">{ticket.disclaimer_localized}</p>}
        </div>
        <button
          type="button"
          onClick={onNew}
          className="min-h-12 w-full rounded-xl bg-brand-700 px-4 text-base font-semibold text-white hover:bg-brand-800"
        >
          {ui("newComplaint", lang)}
        </button>
      </div>
    </section>
  );
}
