// Shikayat Saathi component kit: one place for buttons, fields, badges, cards, tabs, tables, empty states,
// skeletons, toasts, dialogs and tooltips. Used by both the citizen app and the national console.
// Tokens live in src/index.css (@theme). No UI-kit dependency; icons come from lucide-react.
import { LoaderCircle, X, type LucideIcon } from "lucide-react";
import { cloneElement, isValidElement, useEffect, useId, useRef, useState } from "react";

export const cx = (...xs: (string | number | false | null | undefined)[]) => xs.filter((x) => typeof x === "string" && x).join(" ");

// ---------------------------------------------------------------- Button

export type ButtonVariant = "primary" | "secondary" | "soft" | "ghost" | "danger" | "dangerSoft" | "success" | "link";
export type ButtonSize = "sm" | "md" | "lg" | "xl";

const BTN_BASE =
  "inline-flex select-none items-center justify-center gap-2 whitespace-nowrap font-semibold transition-[background-color,box-shadow,color,transform] duration-150 ease-[var(--ease-snappy)] active:scale-[0.98] disabled:pointer-events-none disabled:active:scale-100";
const BTN_VARIANT: Record<ButtonVariant, string> = {
  primary: "bg-brand-700 text-white shadow-[0_1px_0_rgb(255_255_255/0.12)_inset,0_1px_2px_rgb(14_26_46/0.2)] hover:bg-brand-800 disabled:bg-slate-300 disabled:text-slate-600 disabled:shadow-none",
  secondary: "bg-white text-ink shadow-card ring-1 ring-inset ring-line-strong hover:bg-slate-50 hover:ring-slate-400 disabled:bg-slate-50 disabled:text-slate-500 disabled:ring-line",
  soft: "bg-brand-50 text-brand-800 ring-1 ring-inset ring-brand-100 hover:bg-brand-100 disabled:bg-slate-100 disabled:text-slate-500 disabled:ring-0",
  ghost: "text-ink-soft hover:bg-slate-100 hover:text-ink disabled:text-slate-400",
  danger: "bg-vermilion text-white hover:bg-vermilion-dark disabled:bg-slate-300 disabled:text-slate-600",
  dangerSoft: "bg-white text-vermilion ring-1 ring-inset ring-red-300 hover:bg-danger-bg disabled:text-slate-500 disabled:ring-line",
  success: "bg-met-fg text-white hover:bg-[#08483a] disabled:bg-slate-300 disabled:text-slate-600",
  link: "!p-0 !min-h-0 font-semibold text-brand-700 underline decoration-brand-300 decoration-2 underline-offset-4 hover:text-brand-900 hover:decoration-brand-700 active:scale-100",
};
const BTN_SIZE: Record<ButtonSize, string> = {
  sm: "min-h-9 rounded-control px-3 text-sm",
  md: "min-h-11 rounded-control px-4 text-sm",
  lg: "min-h-12 rounded-xl px-5 text-base",
  xl: "min-h-14 rounded-2xl px-6 text-lg",
};

/** Class string for anything that should look like a button (links included). */
export function button({ variant = "primary", size = "md", block = false, className }: { variant?: ButtonVariant; size?: ButtonSize; block?: boolean; className?: string } = {}) {
  return cx(BTN_BASE, BTN_SIZE[size], BTN_VARIANT[variant], block && "w-full", className);
}

type ButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  size?: ButtonSize;
  block?: boolean;
  icon?: LucideIcon;
  iconRight?: LucideIcon;
  loading?: boolean;
};

export function Button({ variant, size = "md", block, icon: Icon, iconRight: IconRight, loading, className, children, type = "button", disabled, ...rest }: ButtonProps) {
  const iconCls = size === "sm" ? "size-4" : size === "xl" ? "size-6" : "size-[18px]";
  return (
    <button type={type} disabled={disabled || loading} aria-busy={loading || undefined} className={button({ variant, size, block, className })} {...rest}>
      {loading ? <LoaderCircle aria-hidden="true" className={cx(iconCls, "animate-spin")} /> : Icon ? <Icon aria-hidden="true" className={iconCls} /> : null}
      {children}
      {IconRight && <IconRight aria-hidden="true" className={iconCls} />}
    </button>
  );
}

export function IconButton({ icon: Icon, label, className, size = "md", ...rest }: Omit<React.ButtonHTMLAttributes<HTMLButtonElement>, "children"> & { icon: LucideIcon; label: string; size?: "sm" | "md" | "lg" }) {
  const s = size === "sm" ? "size-9" : size === "lg" ? "size-12" : "size-10";
  return (
    <button type="button" aria-label={label} title={label} className={cx("inline-grid shrink-0 place-items-center rounded-control text-ink-soft transition-colors hover:bg-slate-100 hover:text-ink", s, className)} {...rest}>
      <Icon aria-hidden="true" className={size === "lg" ? "size-6" : "size-5"} />
    </button>
  );
}

// ---------------------------------------------------------------- Fields

const CHEVRON =
  "bg-[url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%2346546b' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E\")] bg-[length:16px] bg-[right_0.625rem_center] bg-no-repeat";

export const field = {
  input:
    "block w-full min-h-11 rounded-control border-0 bg-white px-3 text-base text-ink shadow-card ring-1 ring-inset ring-line-strong placeholder:text-ink-faint transition-shadow hover:ring-slate-400 focus:outline-none focus:ring-2 focus:ring-brand-500 disabled:bg-slate-50 disabled:text-slate-500 aria-[invalid=true]:ring-2 aria-[invalid=true]:ring-vermilion",
  select: `block min-h-11 appearance-none rounded-control border-0 bg-white pl-3 pr-9 text-sm font-medium text-ink shadow-card ring-1 ring-inset ring-line-strong transition-shadow hover:ring-slate-400 focus:outline-none focus:ring-2 focus:ring-brand-500 disabled:cursor-not-allowed disabled:bg-slate-50 disabled:text-ink-faint ${CHEVRON}`,
  textarea:
    "block w-full rounded-control border-0 bg-white px-3 py-2.5 text-base text-ink shadow-card ring-1 ring-inset ring-line-strong placeholder:text-ink-faint transition-shadow hover:ring-slate-400 focus:outline-none focus:ring-2 focus:ring-brand-500",
  label: "block text-sm font-semibold text-ink",
  hint: "text-sm text-ink-soft",
  error: "flex items-start gap-1.5 text-sm font-medium text-vermilion-dark",
  checkbox: "size-4 shrink-0 rounded accent-brand-700",
};

// ---------------------------------------------------------------- Badge / Chip

export type Tone = "neutral" | "brand" | "info" | "warning" | "danger" | "dangerSolid" | "success" | "dark" | "accent";
const TONE: Record<Tone, string> = {
  neutral: "bg-slate-100 text-slate-700 ring-slate-200",
  brand: "bg-brand-50 text-brand-800 ring-brand-200",
  info: "bg-white text-brand-700 ring-brand-300",
  warning: "bg-soon-bg text-soon-fg ring-soon-border",
  danger: "bg-white text-vermilion ring-red-300",
  dangerSolid: "bg-vermilion text-white ring-vermilion",
  success: "bg-met-bg text-met-fg ring-met-border/60",
  dark: "bg-slate-700 text-white ring-slate-700",
  accent: "bg-accent-50 text-accent-800 ring-accent-200",
};

export function Badge({ tone = "neutral", icon: Icon, children, size = "md", className, ...rest }: React.HTMLAttributes<HTMLSpanElement> & { tone?: Tone; icon?: LucideIcon; size?: "sm" | "md" }) {
  return (
    <span
      className={cx(
        "inline-flex items-center gap-1 whitespace-nowrap rounded-full font-semibold ring-1 ring-inset",
        size === "sm" ? "px-2 py-px text-xs" : "px-2.5 py-0.5 text-[13px] leading-5",
        TONE[tone],
        className,
      )}
      {...rest}
    >
      {Icon && <Icon aria-hidden="true" className={size === "sm" ? "size-3" : "size-3.5"} strokeWidth={2.5} />}
      {children}
    </span>
  );
}

// ---------------------------------------------------------------- Card

export function Card({ title, description, icon: Icon, actions, children, className = "", bodyClassName = "", id, as: As = "section", padded = true }: {
  title?: React.ReactNode;
  description?: React.ReactNode;
  icon?: LucideIcon;
  actions?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  bodyClassName?: string;
  id?: string;
  as?: "section" | "div" | "article";
  padded?: boolean;
}) {
  const auto = useId();
  const hid = id ?? (title ? auto : undefined);
  return (
    <As className={cx("min-w-0 rounded-card bg-surface shadow-card ring-1 ring-line transition-shadow duration-300 hover:shadow-raised", className)} aria-labelledby={As === "section" ? hid : undefined}>
      {(title || actions) && (
        <div className={cx("flex flex-wrap items-start justify-between gap-x-3 gap-y-2", padded ? "px-4 pt-4 sm:px-5" : "px-4 pt-4", "pb-3")}>
          <div className="flex min-w-0 items-start gap-2.5">
            {Icon && (
              <span aria-hidden="true" className="mt-px grid size-7 shrink-0 place-items-center rounded-lg bg-brand-50 text-brand-700">
                <Icon className="size-4" />
              </span>
            )}
            <div className="min-w-0">
              {title && (
                <h2 id={hid} className="text-[15px] font-semibold leading-7 text-ink">
                  {title}
                </h2>
              )}
              {description && <p className="text-sm text-ink-soft">{description}</p>}
            </div>
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </div>
      )}
      <div className={cx(padded && (title || actions ? "px-4 pb-4 sm:px-5 sm:pb-5" : "p-4 sm:p-5"), bodyClassName)}>{children}</div>
    </As>
  );
}

// ---------------------------------------------------------------- Page header

export function PageHeader({ title, eyebrow, description, actions, className }: { title: React.ReactNode; eyebrow?: React.ReactNode; description?: React.ReactNode; actions?: React.ReactNode; className?: string }) {
  return (
    <div className={cx("mb-5 flex flex-wrap items-end justify-between gap-x-4 gap-y-3", className)}>
      <div className="min-w-0">
        {eyebrow && <div className="mb-1 text-[13px] font-medium text-ink-soft">{eyebrow}</div>}
        <h1 className="text-[26px] font-medium leading-8 tracking-[-0.025em] text-ink sm:text-[32px] sm:leading-10">{title}</h1>
        {description && <div className="mt-1 text-sm text-ink-soft">{description}</div>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

// ---------------------------------------------------------------- Segmented control (toggle buttons)

export function Segmented<T extends string>({ label, value, options, onChange, size = "sm", className }: {
  label: string;
  value: T;
  options: { value: T; label: React.ReactNode; icon?: LucideIcon; lang?: string; ariaLabel?: string }[];
  onChange: (v: T) => void;
  size?: "sm" | "md";
  className?: string;
}) {
  return (
    <div role="group" aria-label={label} className={cx("inline-flex rounded-[10px] bg-slate-100 p-0.5 ring-1 ring-inset ring-line", className)}>
      {options.map((o) => {
        const on = o.value === value;
        const Icon = o.icon;
        return (
          <button
            key={o.value}
            type="button"
            lang={o.lang}
            aria-label={o.ariaLabel}
            aria-pressed={on}
            onClick={() => onChange(o.value)}
            className={cx(
              "inline-flex items-center justify-center gap-1.5 rounded-control px-3 font-semibold transition-[background-color,color,box-shadow] duration-150 max-sm:min-w-11",
              size === "sm" ? "min-h-8 text-[13px] max-sm:min-h-11" : "min-h-10 text-sm max-sm:min-h-11",
              on ? "bg-white text-ink shadow-card ring-1 ring-line" : "text-ink-soft hover:text-ink",
            )}
          >
            {Icon && <Icon aria-hidden="true" className="size-4" />}
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

/** Pill-style filter chips (aria-pressed), e.g. timeline filters. */
export function ChipToggle({ pressed, onClick, children, count }: { pressed: boolean; onClick: () => void; children: React.ReactNode; count?: number }) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onClick}
      className={cx(
        "inline-flex min-h-8 items-center gap-1.5 rounded-full px-3 text-[13px] font-semibold ring-1 ring-inset transition-colors max-sm:min-h-11",
        pressed ? "bg-ink text-white ring-ink" : "bg-white text-ink-soft ring-line-strong hover:text-ink hover:ring-slate-400",
      )}
    >
      {children}
      {count != null && <span className={cx("tabular-nums", pressed ? "text-white/80" : "text-ink-faint")}>{count}</span>}
    </button>
  );
}

// ---------------------------------------------------------------- Table

export const table = {
  wrap: "overflow-x-auto",
  table: "w-full border-separate border-spacing-0 text-left text-sm",
  thead: "text-xs font-semibold text-ink-soft",
  th: "sticky top-0 z-[1] whitespace-nowrap border-b border-line bg-slate-50/95 px-3 py-2.5 font-semibold backdrop-blur first:pl-4 last:pr-4",
  td: "border-b border-line px-3 py-3 align-middle first:pl-4 last:pr-4",
  tr: "transition-colors hover:bg-brand-50/50",
};

// ---------------------------------------------------------------- Empty state / Skeleton / Spinner

export function EmptyState({ icon: Icon, title, children, action, className }: { icon?: LucideIcon; title: React.ReactNode; children?: React.ReactNode; action?: React.ReactNode; className?: string }) {
  return (
    <div className={cx("flex flex-col items-center px-6 py-10 text-center", className)}>
      {Icon && (
        <span aria-hidden="true" className="mb-3 grid size-12 place-items-center rounded-2xl bg-brand-50 text-brand-600 ring-1 ring-brand-100">
          <Icon className="size-6" />
        </span>
      )}
      <div className="text-base font-semibold text-ink">{title}</div>
      {children && <div className="mt-1 max-w-sm text-sm text-ink-soft">{children}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <span aria-hidden="true" className={cx("skeleton block", className)} />;
}

/** A screen-reader-announced loading placeholder made of skeleton lines. */
export function SkeletonBlock({ label = "Loading…", lines = 3, className }: { label?: string; lines?: number; className?: string }) {
  return (
    <div role="status" aria-busy="true" className={cx("space-y-2.5 py-2", className)}>
      <span className="sr-only">{label}</span>
      {Array.from({ length: lines }, (_, i) => (
        <Skeleton key={i} className={cx("h-3.5", i === lines - 1 ? "w-2/3" : i % 2 ? "w-11/12" : "w-full")} />
      ))}
    </div>
  );
}

export function Spinner({ className }: { className?: string }) {
  return <LoaderCircle aria-hidden="true" className={cx("size-5 animate-spin text-brand-600", className)} />;
}

// ---------------------------------------------------------------- Toast

export function Toast({ children, action, onClose, tone = "dark" }: { children: React.ReactNode; action?: React.ReactNode; onClose?: () => void; tone?: "dark" | "success" }) {
  return (
    <div
      role="status"
      className={cx(
        "fixed bottom-24 left-1/2 z-50 flex w-[min(calc(100vw-2rem),32rem)] -translate-x-1/2 animate-rise-in items-center gap-3 rounded-xl px-4 py-3 text-sm text-white shadow-pop md:bottom-6",
        tone === "success" ? "bg-met-fg" : "bg-ink",
      )}
    >
      <span className="min-w-0 flex-1">{children}</span>
      {action}
      {onClose && (
        <button type="button" onClick={onClose} aria-label="Dismiss" className="grid size-8 place-items-center rounded-md text-white/80 hover:bg-white/10 hover:text-white">
          <X aria-hidden="true" className="size-4" />
        </button>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- Dialog (modal; bottom sheet on phones)

export function Dialog({ labelledBy, onClose, children, className, size = "md" }: { labelledBy: string; onClose: () => void; children: React.ReactNode; className?: string; size?: "md" | "lg" }) {
  const panel = useRef<HTMLDivElement>(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    const first = panel.current?.querySelector<HTMLElement>("textarea, input, select, button:not([data-dialog-close])");
    first?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onCloseRef.current();
      if (e.key !== "Tab" || !panel.current) return;
      const f = [...panel.current.querySelectorAll<HTMLElement>("button, [href], input, select, textarea, [tabindex]:not([tabindex='-1'])")].filter((x) => !x.hasAttribute("disabled"));
      if (!f.length) return;
      const [a, z] = [f[0], f[f.length - 1]];
      if (e.shiftKey && document.activeElement === a) { e.preventDefault(); z.focus(); }
      else if (!e.shiftKey && document.activeElement === z) { e.preventDefault(); a.focus(); }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      prev?.focus?.();
    };
  }, []);
  return (
    <div className="fixed inset-0 z-50 flex animate-fade-in items-end justify-center bg-ink/45 backdrop-blur-[2px] md:items-center md:p-6" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        className={cx(
          "max-h-[92dvh] w-full animate-sheet-in overflow-auto rounded-t-sheet bg-white p-5 pb-[max(1.25rem,env(safe-area-inset-bottom))] shadow-pop md:rounded-sheet",
          size === "lg" ? "md:max-w-2xl" : "md:max-w-lg",
          className,
        )}
      >
        <span aria-hidden="true" className="mx-auto -mt-2 mb-3 block h-1 w-10 rounded-full bg-slate-300 md:hidden" />
        {children}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- Tooltip (supplementary only: never the sole carrier of information)

export function Tooltip({ content, children, side = "top" }: { content: React.ReactNode; children: React.ReactElement<{ "aria-describedby"?: string }>; side?: "top" | "bottom" | "right" }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const pos = side === "bottom" ? "top-full mt-2 left-1/2 -translate-x-1/2" : side === "right" ? "left-full ml-2 top-1/2 -translate-y-1/2" : "bottom-full mb-2 left-1/2 -translate-x-1/2";
  return (
    <span
      className="relative inline-flex"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)}
      onBlur={() => setOpen(false)}
      onKeyDown={(e) => e.key === "Escape" && setOpen(false)}
    >
      {isValidElement(children) ? cloneElement(children, { "aria-describedby": open ? id : undefined }) : children}
      {open && (
        <span role="tooltip" id={id} className={cx("pointer-events-none absolute z-50 w-max max-w-64 animate-fade-in rounded-lg bg-ink px-2.5 py-1.5 text-xs font-medium leading-snug text-white shadow-pop", pos)}>
          {content}
        </span>
      )}
    </span>
  );
}

// ---------------------------------------------------------------- Avatar

export function Avatar({ name, size = "md", className }: { name: string; size?: "sm" | "md" | "lg"; className?: string }) {
  const initials = name
    .replace(/\(.*?\)/g, "")
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join("");
  const s = size === "sm" ? "size-7 text-[11px]" : size === "lg" ? "size-12 text-base" : "size-9 text-xs";
  return (
    <span aria-hidden="true" className={cx("grid shrink-0 place-items-center rounded-full bg-gradient-to-br from-brand-500 to-brand-800 font-bold tracking-wide text-white ring-2 ring-white", s, className)}>
      {initials || "?"}
    </span>
  );
}

// ---------------------------------------------------------------- Brand mark

/** Logo: a speech bubble with a tick, on indigo with a saffron accent dot. Decorative. */
export function BrandMark({ className = "size-9" }: { className?: string }) {
  return (
    <svg viewBox="0 0 40 40" aria-hidden="true" className={className}>
      <rect width="40" height="40" rx="11" fill="#263f8c" />
      <path d="M14.5 10h11a3.5 3.5 0 0 1 3.5 3.5v8a3.5 3.5 0 0 1-3.5 3.5h-6l-5 4.5V25A3.5 3.5 0 0 1 11 21.5v-8A3.5 3.5 0 0 1 14.5 10Z" fill="#fff" />
      <path d="m15.8 17.6 2.7 2.7 5.6-5.6" fill="none" stroke="#263f8c" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="30.5" cy="29.5" r="3.5" fill="#ff9933" />
    </svg>
  );
}

/** Tricolour hairline (the only national motif, 03 §8). */
export function Tricolour({ className = "h-[3px]" }: { className?: string }) {
  return (
    <div aria-hidden="true" className={cx("flex", className)}>
      <span className="flex-1 bg-saffron" />
      <span className="flex-1 bg-white" />
      <span className="flex-1 bg-indiagreen" />
    </div>
  );
}
