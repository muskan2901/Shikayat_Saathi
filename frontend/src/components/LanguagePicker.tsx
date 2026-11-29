import type { Language } from "../api/types";
import { LANGUAGES, ui } from "../i18n/ui";
import { cx } from "../ui/kit";

type Props = { value: Language; onChange: (lang: Language) => void };

export function LanguagePicker({ value, onChange }: Props) {
  const onKey = (e: React.KeyboardEvent, index: number) => {
    const delta = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    if (!delta) return;
    e.preventDefault();
    const next = LANGUAGES[(index + delta + LANGUAGES.length) % LANGUAGES.length];
    onChange(next.id);
    (e.currentTarget.parentElement?.children[LANGUAGES.indexOf(next)] as HTMLElement | undefined)?.focus();
  };

  return (
    <div role="radiogroup" aria-label={ui("language", value)} className="flex rounded-2xl bg-slate-100 p-1 ring-1 ring-inset ring-line">
      {LANGUAGES.map((l, i) => {
        const selected = l.id === value;
        return (
          <button
            key={l.id}
            type="button"
            role="radio"
            aria-checked={selected}
            tabIndex={selected ? 0 : -1}
            lang={l.htmlLang}
            onClick={() => onChange(l.id)}
            onKeyDown={(e) => onKey(e, i)}
            className={cx(
              "min-h-11 flex-1 rounded-xl px-3 text-base font-semibold transition-[background-color,color,box-shadow] duration-150",
              selected ? "bg-white text-brand-800 shadow-card ring-1 ring-line" : "text-ink-soft hover:text-ink",
            )}
          >
            {l.label}
          </button>
        );
      })}
    </div>
  );
}
