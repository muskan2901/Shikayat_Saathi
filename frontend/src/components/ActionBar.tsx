import type { Action } from "../api/types";

const STYLE: Record<string, string> = {
  confirm: "bg-brand-700 text-white hover:bg-brand-800",
  cancel: "bg-white text-red-800 ring-2 ring-red-700 hover:bg-red-50",
};
const DEFAULT = "bg-white text-brand-900 ring-2 ring-brand-700 hover:bg-brand-50";

type Props = { actions: Action[]; disabled: boolean; onAction: (a: Action) => void };

/** Buttons suggested by the server for the current question. Every one has a typed/spoken equivalent. */
export function ActionBar({ actions, disabled, onAction }: Props) {
  if (actions.length === 0) return null;
  return (
    <div className="flex flex-wrap gap-2" role="group" aria-label="Quick replies">
      {actions.map((a) => (
        <button
          key={a.id}
          type="button"
          disabled={disabled}
          onClick={() => onAction(a)}
          className={`min-h-12 grow rounded-xl px-4 text-base font-semibold disabled:opacity-50 ${STYLE[a.id] ?? DEFAULT}`}
        >
          {a.label}
        </button>
      ))}
    </div>
  );
}
