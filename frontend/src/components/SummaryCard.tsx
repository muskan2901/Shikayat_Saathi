import { useId } from "react";
import type { Language, SummaryItem } from "../api/types";
import { ui } from "../i18n/ui";
import { Linkified } from "./Linkified";

type Props = { items: SummaryItem[]; question: string | null; lang: Language; reply?: string };

/**
 * What the assistant said before the summary block, e.g. "Updated: Location is now …".
 * The reply is "lead…\n\nINTRO\n\nLabel: value\nLabel: value\n\nHINT\n\nQUESTION" (see backend summary_text).
 */
export function summaryLead(reply: string, items: SummaryItem[]): string {
  if (!reply || items.length === 0) return "";
  const blocks = reply.split(/\n{2,}/);
  const first = `${items[0].label}: `;
  const idx = blocks.findIndex((b) => b.startsWith(first));
  return idx > 1 ? blocks.slice(0, idx - 1).join("\n\n").trim() : "";
}

export function SummaryCard({ items, question, lang, reply = "" }: Props) {
  const titleId = useId();
  const lead = summaryLead(reply, items);
  return (
    <section aria-labelledby={titleId} data-testid="summary-card" className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
      {lead && (
        <p className="mb-3 whitespace-pre-line rounded-lg bg-brand-50 px-3 py-2 text-base text-brand-900" data-testid="summary-lead">
          <Linkified text={lead} />
        </p>
      )}
      <h2 id={titleId} className="mb-3 text-lg font-bold">
        {ui("summaryTitle", lang)}
      </h2>
      <dl className="divide-y divide-slate-100">
        {items.map((i) => (
          <div key={i.field} className="flex flex-col py-2 sm:flex-row sm:gap-4">
            <dt className="text-sm text-slate-700 sm:w-40 sm:shrink-0">{i.label}</dt>
            <dd className="text-base font-semibold break-words">{i.value}</dd>
          </div>
        ))}
      </dl>
      {question && <p className="mt-3 text-lg font-semibold text-brand-900">{question}</p>}
    </section>
  );
}
