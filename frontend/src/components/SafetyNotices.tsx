import type { Language, SafetyNotice } from "../api/types";
import { ui } from "../i18n/ui";
import { Linkified, findContacts } from "./Linkified";

const STYLE: Record<SafetyNotice["kind"], { icon: string; box: string }> = {
  hazard: { icon: "⚠️", box: "border-red-700 bg-red-50 text-red-950" },
  emergency: { icon: "🚨", box: "border-red-700 bg-red-50 text-red-950" },
  cyber_fraud: { icon: "🛡️", box: "border-amber-600 bg-amber-50 text-amber-950" },
  sensitive: { icon: "🔒", box: "border-amber-600 bg-amber-50 text-amber-950" },
};

type Props = { notices: SafetyNotice[]; lang: Language; live: boolean };

/** Large one-tap buttons for the helplines and websites in a notice (inline links are too small in an emergency). */
function ContactButtons({ text, lang }: { text: string; lang: Language }) {
  const { numbers, urls } = findContacts(text);
  if (numbers.length === 0 && urls.length === 0) return null;
  const btn = "inline-flex min-h-12 items-center gap-2 rounded-xl px-4 text-base font-bold";
  return (
    <div className="mt-3 flex flex-wrap gap-2">
      {numbers.map((n) => (
        <a key={n} href={`tel:${n}`} className={`${btn} bg-red-700 text-white hover:bg-red-800`}>
          <span aria-hidden="true">📞</span>
          {ui("callNumber", lang, { n })}
        </a>
      ))}
      {urls.map((u) => {
        const site = u.replace(/^https?:\/\//, "").replace(/\/$/, "");
        return (
          <a key={u} href={u} target="_blank" rel="noopener noreferrer"
             className={`${btn} bg-white text-slate-900 ring-2 ring-slate-700 hover:bg-slate-50`}>
            <span aria-hidden="true">🌐</span>
            {ui("openSite", lang, { site })}
          </a>
        );
      })}
    </div>
  );
}

/** Urgent advice, shown above the reply. New notices are announced immediately (role="alert"). */
export function SafetyNotices({ notices, lang, live }: Props) {
  if (notices.length === 0) return null;
  return (
    <div className="space-y-2">
      {notices.map((n) => (
        <div
          key={n.kind}
          role={live ? "alert" : "note"}
          data-kind={n.kind}
          className={`rounded-xl border-l-8 p-4 text-base leading-relaxed shadow-sm ${STYLE[n.kind].box}`}
        >
          <p className="mb-1 flex items-center gap-2 text-sm font-bold uppercase tracking-wide">
            <span aria-hidden="true">{STYLE[n.kind].icon}</span>
            {ui("urgent", lang)}
          </p>
          <p>
            <Linkified text={n.text} />
          </p>
          <ContactButtons text={n.text} lang={lang} />
        </div>
      ))}
    </div>
  );
}
