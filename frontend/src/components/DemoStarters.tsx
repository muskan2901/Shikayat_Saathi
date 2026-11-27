import type { Language } from "../api/types";
import { STARTERS, type Starter } from "../demo/starters";
import { ui } from "../i18n/ui";

type Props = { lang: Language; disabled: boolean; onPick: (text: string) => void };

/** Sample openers. Each is sent to the real conversation API as the citizen's first message. */
export function DemoStarters({ lang, disabled, onPick }: Props) {
  return (
    <section aria-labelledby="demo-title">
      <h2 id="demo-title" className="mb-2 text-base font-semibold text-slate-800">
        {ui("tryExample", lang)}
      </h2>
      <div className="grid grid-cols-2 gap-2">
        {STARTERS.map((s: Starter) => (
          <button
            key={s.id}
            type="button"
            disabled={disabled}
            onClick={() => onPick(s.text[lang])}
            className="flex min-h-14 items-center gap-2 rounded-xl bg-white px-3 py-2 text-left text-base font-medium shadow-sm ring-1 ring-slate-300 hover:ring-brand-700 disabled:opacity-50"
          >
            <span aria-hidden="true" className="text-2xl">
              {s.icon}
            </span>
            {s.title[lang]}
          </button>
        ))}
      </div>
    </section>
  );
}
