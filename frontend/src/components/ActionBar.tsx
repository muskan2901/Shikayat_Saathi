import { Check, PencilLine, X } from "lucide-react";
import type { Action } from "../api/types";
import { cx } from "../ui/kit";

const STYLE: Record<string, string> = {
  confirm: "bg-brand-700 text-white shadow-[0_1px_2px_rgb(14_26_46/0.25)] hover:bg-brand-800 basis-full",
  cancel: "bg-white text-vermilion ring-1 ring-inset ring-red-300 hover:bg-danger-bg",
};
const ICON: Record<string, typeof Check> = { confirm: Check, correct: PencilLine, cancel: X };
const DEFAULT = "bg-white text-brand-800 ring-1 ring-inset ring-brand-200 shadow-card hover:bg-brand-50";

type Props = { actions: Action[]; disabled: boolean; onAction: (a: Action) => void };

/** Buttons suggested by the server for the current question. Every one has a typed/spoken equivalent. */
export function ActionBar({ actions, disabled, onAction }: Props) {
  if (actions.length === 0) return null;
  return (
    <div className="flex flex-wrap gap-2" role="group" aria-label="Quick replies">
      {actions.map((a) => {
        const Icon = ICON[a.id];
        return (
          <button
            key={a.id}
            type="button"
            disabled={disabled}
            onClick={() => onAction(a)}
            className={cx(
              "inline-flex min-h-12 grow items-center justify-center gap-2 rounded-2xl px-4 text-base font-semibold transition-[background-color,transform] active:scale-[0.98] disabled:opacity-50",
              STYLE[a.id] ?? DEFAULT,
            )}
          >
            {Icon && <Icon aria-hidden="true" className="size-5" />}
            {a.label}
          </button>
        );
      })}
    </div>
  );
}
