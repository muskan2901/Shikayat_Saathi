import { ArrowUpRight, CloudRain, Lightbulb, Receipt, ShieldAlert, type LucideIcon } from "lucide-react";
import type { Language } from "../api/types";
import { STARTERS, type Starter } from "../demo/starters";
import { ui } from "../i18n/ui";

const LOOK: Record<string, { icon: LucideIcon; tile: string }> = {
  streetlight: { icon: Lightbulb, tile: "bg-accent-50 text-accent-700 ring-accent-200" },
  electricity_bill: { icon: Receipt, tile: "bg-brand-50 text-brand-700 ring-brand-200" },
  upi_fraud: { icon: ShieldAlert, tile: "bg-danger-bg text-vermilion ring-red-200" },
  waterlogging: { icon: CloudRain, tile: "bg-sky-50 text-sky-800 ring-sky-200" },
};

type Props = { lang: Language; disabled: boolean; onPick: (text: string) => void };

/** Sample openers. Each is sent to the real conversation API as the citizen's first message. */
export function DemoStarters({ lang, disabled, onPick }: Props) {
  return (
    <section aria-labelledby="demo-title">
      <h2 id="demo-title" className="mb-3 text-[15px] font-semibold text-ink">
        {ui("tryExample", lang)}
      </h2>
      <div className="grid grid-cols-2 gap-3">
        {STARTERS.map((s: Starter) => {
          const look = LOOK[s.id];
          const Icon = look?.icon;
          return (
            <button
              key={s.id}
              type="button"
              disabled={disabled}
              onClick={() => onPick(s.text[lang])}
              className="group relative flex min-h-16 items-center gap-3 rounded-2xl bg-white p-3 text-left shadow-card ring-1 ring-line transition-[box-shadow,transform] duration-150 hover:-translate-y-0.5 hover:shadow-raised hover:ring-brand-200 active:scale-[0.98] disabled:opacity-50"
            >
              <span aria-hidden="true" className={`grid size-10 shrink-0 place-items-center rounded-xl ring-1 ring-inset ${look?.tile ?? "bg-slate-100 ring-line"}`}>
                {Icon ? <Icon className="size-5" /> : <span className="text-xl">{s.icon}</span>}
              </span>
              <span className="min-w-0 text-[15px] font-semibold leading-snug text-ink">{s.title[lang]}</span>
              <ArrowUpRight aria-hidden="true" className="absolute right-2 top-2 size-3.5 text-ink-faint opacity-0 transition-opacity group-hover:opacity-100" />
            </button>
          );
        })}
      </div>
    </section>
  );
}
