import type { Language, SafetyNotice } from "../api/types";
import { ui } from "../i18n/ui";
import { Globe, Lock, OctagonAlert, Phone, ShieldAlert, Siren, type LucideIcon } from "lucide-react";
import { Linkified, findContacts } from "./Linkified";

const STYLE: Record<SafetyNotice["kind"], { icon: LucideIcon; box: string; chip: string }> = {
  hazard: { icon: OctagonAlert, box: "bg-red-50 text-red-950 ring-red-200 before:bg-vermilion", chip: "bg-vermilion text-white" },
  emergency: { icon: Siren, box: "bg-red-50 text-red-950 ring-red-200 before:bg-vermilion", chip: "bg-vermilion text-white" },
  cyber_fraud: { icon: ShieldAlert, box: "bg-amber-50 text-amber-950 ring-amber-200 before:bg-amber-500", chip: "bg-amber-500 text-amber-950" },
  sensitive: { icon: Lock, box: "bg-amber-50 text-amber-950 ring-amber-200 before:bg-amber-500", chip: "bg-amber-500 text-amber-950" },
};

type Props = { notices: SafetyNotice[]; lang: Language; live: boolean };

/** Large one-tap buttons for the helplines and websites in a notice (inline links are too small in an emergency). */
function ContactButtons({ text, lang }: { text: string; lang: Language }) {
  const { numbers, urls } = findContacts(text);
  if (numbers.length === 0 && urls.length === 0) return null;
  const btn = "inline-flex min-h-12 items-center gap-2 rounded-2xl px-4 text-base font-bold transition-colors";
  return (
    <div className="mt-3 flex flex-wrap gap-2">
      {numbers.map((n) => (
        <a key={n} href={`tel:${n}`} className={`${btn} bg-red-700 text-white shadow-[0_1px_2px_rgb(127_29_29/0.3)] hover:bg-red-800`}>
          <Phone aria-hidden="true" className="size-5" />
          {ui("callNumber", lang, { n })}
        </a>
      ))}
      {urls.map((u) => {
        const site = u.replace(/^https?:\/\//, "").replace(/\/$/, "");
        return (
          <a key={u} href={u} target="_blank" rel="noopener noreferrer"
             className={`${btn} bg-white text-slate-900 ring-1 ring-inset ring-slate-400 hover:bg-slate-50`}>
            <Globe aria-hidden="true" className="size-5" />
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
      {notices.map((n) => {
        const Icon = STYLE[n.kind].icon;
        return (
        <div
          key={n.kind}
          role={live ? "alert" : "note"}
          data-kind={n.kind}
          className={`relative overflow-hidden rounded-3xl p-4 pl-5 text-base leading-relaxed shadow-card ring-1 ring-inset before:absolute before:inset-y-0 before:left-0 before:w-1.5 ${STYLE[n.kind].box}`}
        >
          <p className="mb-2 flex items-center gap-2 text-sm font-bold uppercase tracking-wide">
            <span aria-hidden="true" className={`grid size-7 place-items-center rounded-full ${STYLE[n.kind].chip}`}><Icon className="size-4" /></span>
            {ui("urgent", lang)}
          </p>
          <p>
            <Linkified text={n.text} />
          </p>
          <ContactButtons text={n.text} lang={lang} />
        </div>
        );
      })}
    </div>
  );
}
