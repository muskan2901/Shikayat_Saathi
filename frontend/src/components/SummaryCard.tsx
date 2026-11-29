import { ClipboardCheck } from "lucide-react";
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
    <section aria-labelledby={titleId} data-testid="summary-card" className="overflow-hidden rounded-3xl bg-white shadow-raised ring-1 ring-line">
      {lead && (
        <p className="whitespace-pre-line border-b border-brand-100 bg-brand-50 px-4 py-3 text-base text-brand-900" data-testid="summary-lead">
          <Linkified text={lead} />
        </p>
      )}
      <div className="p-4">
        <h2 id={titleId} className="mb-2 flex items-center gap-2 text-lg font-bold">
          <span aria-hidden="true" className="grid size-8 place-items-center rounded-xl bg-brand-50 text-brand-700"><ClipboardCheck className="size-[18px]" /></span>
          {ui("summaryTitle", lang)}
        </h2>
        <dl className="divide-y divide-line">
          {items.map((i) => (
            <div key={i.field} className="flex flex-col gap-0.5 py-2.5 sm:flex-row sm:gap-4">
              <dt className="text-[13px] font-medium text-ink-soft sm:w-36 sm:shrink-0">{i.label}</dt>
              <dd className="text-base font-semibold break-words text-ink">{i.value}</dd>
            </div>
          ))}
        </dl>
      </div>
      {question && <p className="border-t border-line bg-canvas px-4 py-3 text-lg font-semibold text-brand-900">{question}</p>}
    </section>
  );
}
