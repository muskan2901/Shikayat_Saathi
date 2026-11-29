// Global filter bar (03 §4): cascading geography, multi-selects with counts, URL as the state, chips, clear all.
import { useEffect, useRef, useState } from "react";
import { LANGUAGES, PRIORITIES, SLA_FILTERS, SOURCES, STATUSES, type Facets, type Named, type Scope } from "../api/types";
import { DEFAULT_DEPT_ORDER, departmentName, useAsync, useConsole } from "../context";
import { DATE_PRESETS, type DatePreset, type Filters, parseFilters, updateFilters, withFilters } from "../lib/filters";
import { formatDay, formatNumber, istDate } from "../lib/format";
import { priorityKey, statusKey, useI18n, type MsgKey } from "../lib/i18n";
import { normalizeQuery } from "../lib/l10n";
import { navigate } from "../router";
import { errorText } from "../ui/primitives";
import { cx, field, Toast } from "../../ui/kit";
import { CalendarDays, ChevronDown, CircleAlert, Info, Lock as LockIcon, Search, SlidersHorizontal, X } from "lucide-react";
import INDIA from "../geo/india-states.json";

export const STATE_LIST: { code: number; iso: string; name_en: string; name_hi: string; row: number; col: number }[] = INDIA.states;
export const stateName = (code: number | undefined, lang: "en" | "hi" = "en") => {
  const s = STATE_LIST.find((x) => x.code === code);
  return s ? (lang === "hi" ? s.name_hi : s.name_en) : code ? `State ${code}` : "";
};

const SLA_KEY: Record<(typeof SLA_FILTERS)[number], MsgKey> = { on_track: "sla.f.on_track", due_soon: "sla.f.due_soon", due_today: "sla.f.due_today", breached: "sla.f.breached" };
const PRESET_KEY: Record<DatePreset, MsgKey> = { today: "date.today", "7d": "date.7d", "30d": "date.30d", month: "date.month", fy: "date.fy" };
const LANG_LABEL: Record<string, [string, string]> = {
  hi: ["Hindi", "हिंदी"], en: ["English", "अंग्रेज़ी"], hinglish: ["Hinglish", "हिंग्लिश"], mr: ["Marathi", "मराठी"], ta: ["Tamil", "तमिल"], te: ["Telugu", "तेलुगु"],
  bn: ["Bengali", "बांग्ला"], gu: ["Gujarati", "गुजराती"], kn: ["Kannada", "कन्नड़"], ml: ["Malayalam", "मलयालम"], pa: ["Punjabi", "पंजाबी"], or: ["Odia", "ओड़िया"],
};
const SOURCE_KEY: Record<string, MsgKey> = { voice: "src.voice", web: "src.web", admin: "src.admin" };

export type Lock = {
  state?: number;
  district?: number;
  dept?: string;
  stateName?: string;
  districtName?: string;
  /** Areas the user may see, when every scope is area-level (officers). */
  areas?: number[];
};

/** What the signed-in user's jurisdiction pins: shown locked (🔒) instead of as a choice. */
export function lockedBy(scopes: Scope[], role: string): Lock {
  if (role === "super_admin" || scopes.length === 0) return {};
  const same = <K extends keyof Scope>(k: K) => {
    const v = scopes[0][k];
    return v != null && scopes.every((s) => s[k] === v) ? v : undefined;
  };
  const areaLevel = scopes.every((s) => (s.area_codes?.length ?? 0) > 0 || s.area_code != null);
  return {
    state: same("state_code") as number | undefined,
    district: same("district_code") as number | undefined,
    dept: same("department_code") as string | undefined,
    stateName: scopes[0].state_name ?? undefined,
    districtName: scopes[0].district_name ?? undefined,
    areas: areaLevel ? [...new Set(scopes.flatMap((s) => s.area_codes?.length ? s.area_codes : s.area_code != null ? [s.area_code] : []))] : undefined,
  };
}

/**
 * Drop URL filters that contradict the user's locked jurisdiction (they could only ever give 0 rows).
 * Returns the cleaned filters and a readable list of what was removed.
 */
export function scopeFilters(f: Filters, lock: Lock, deptName: (c: string) => string, lang: "en" | "hi"): { f: Filters; removed: string[] } {
  const removed: string[] = [];
  const next: Filters = { ...f };
  const L = lang === "hi" ? { s: "राज्य", d: "ज़िला", a: "क्षेत्र", dep: "विभाग" } : { s: "State", d: "District", a: "Area", dep: "Department" };
  if (lock.state && f.state && f.state !== lock.state) {
    removed.push(`${L.s} ${stateName(f.state, lang)}`);
    next.state = undefined;
    next.district = undefined;
    next.area = undefined;
  }
  if (lock.district && next.district && next.district !== lock.district) {
    removed.push(`${L.d} ${next.district}`);
    next.district = undefined;
    next.area = undefined;
  }
  if (lock.areas && next.area && !lock.areas.includes(next.area)) {
    removed.push(`${L.a} ${next.area}`);
    next.area = undefined;
  }
  if (lock.dept && next.dept.some((d) => d !== lock.dept)) {
    for (const d of next.dept.filter((x) => x !== lock.dept)) removed.push(`${L.dep} ${deptName(d)}`);
    next.dept = next.dept.filter((d) => d === lock.dept);
  }
  return { f: next, removed };
}

/** Filters from the URL with out-of-scope params dropped (URL rewritten once, with a notice that says what went). */
export function useScopedFilters(search: string, path: string) {
  const { me, departments } = useConsole();
  const { lang, t } = useI18n();
  const raw = parseFilters(search);
  const { f, removed } = scopeFilters(raw, lockedBy(me.scopes, me.role), (c) => departmentName(departments, c, lang), lang);
  const [notice, setNotice] = useState<string | null>(null);
  const key = removed.join("|");
  useEffect(() => {
    if (!removed.length) return;
    setNotice(t("f.scopeRemoved", { x: removed.join(", ") }));
    navigate(withFilters(path, f), { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return { filters: f, notice, dismiss: () => setNotice(null) };
}

export function useFilterNav(path: string) {
  return (next: Filters, opts?: { replace?: boolean }) => navigate(withFilters(path, next), opts);
}

const PILL =
  "inline-flex min-h-9 max-sm:min-h-11 items-center gap-1.5 rounded-full bg-white px-3 text-[13px] font-semibold text-ink shadow-card ring-1 ring-inset ring-line-strong transition-colors hover:ring-slate-400";
const PILL_ON = "bg-brand-50 text-brand-800 ring-brand-300 hover:ring-brand-400";
const selectCls = `${field.select} !min-h-9 max-sm:!min-h-11 max-w-[13rem] !rounded-full !text-[13px] font-semibold`;
const lockedCls = "inline-flex min-h-9 max-sm:min-h-11 items-center gap-1.5 rounded-full bg-slate-100 px-3 text-[13px] font-semibold text-ink-soft ring-1 ring-inset ring-line";

function Dropdown({ label, count, children, locked }: { label: string; count?: number; children: React.ReactNode; locked?: boolean }) {
  const ref = useRef<HTMLDetailsElement>(null);
  // Open towards the side with room, so the panel never runs off the screen edge.
  const [alignRight, setAlignRight] = useState(false);
  const onToggle = () => {
    const el = ref.current;
    if (!el?.open) return;
    const r = el.getBoundingClientRect();
    setAlignRight(r.left + 288 > window.innerWidth - 8);
  };
  useEffect(() => {
    const close = (e: MouseEvent) => {
      if (ref.current?.open && !ref.current.contains(e.target as Node)) ref.current.open = false;
    };
    const esc = (e: KeyboardEvent) => {
      if (e.key === "Escape" && ref.current?.open) {
        ref.current.open = false;
        ref.current.querySelector("summary")?.focus();
      }
    };
    document.addEventListener("click", close);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("click", close);
      document.removeEventListener("keydown", esc);
    };
  }, []);
  if (locked) return null;
  return (
    <details ref={ref} className="group relative" onToggle={onToggle}>
      <summary className={cx(PILL, "cursor-pointer list-none [&::-webkit-details-marker]:hidden", count ? PILL_ON : "")}>
        {label}
        {count ? <span className="grid min-w-5 place-items-center rounded-full bg-brand-700 px-1.5 text-[11px] leading-5 text-white">{count}</span> : null}
        <ChevronDown aria-hidden="true" className="size-4 text-ink-faint transition-transform group-open:rotate-180" />
      </summary>
      <div className={cx("absolute z-40 mt-2 max-h-80 w-72 max-w-[calc(100vw-2rem)] animate-rise-in overflow-auto rounded-xl bg-white p-1.5 shadow-pop ring-1 ring-line", alignRight ? "right-0" : "left-0")}>
        <p className="px-2.5 pt-1.5 pb-1 text-xs font-semibold uppercase tracking-wide text-ink-faint">{label}</p>
        {children}
      </div>
    </details>
  );
}

function CheckList({ name, options, selected, counts, onChange }: {
  name: string;
  options: { value: string; label: string }[];
  selected: string[];
  counts?: Record<string, number>;
  onChange: (v: string[]) => void;
}) {
  return (
    <fieldset>
      <legend className="sr-only">{name}</legend>
      {options.map((o) => (
        <label key={o.value} className="flex min-h-11 cursor-pointer items-center gap-2.5 rounded-lg px-2.5 text-sm hover:bg-slate-100 has-[:checked]:font-semibold">
          <input
            type="checkbox"
            checked={selected.includes(o.value)}
            onChange={(e) => onChange(e.target.checked ? [...selected, o.value] : selected.filter((x) => x !== o.value))}
            className={field.checkbox}
          />
          <span className="flex-1">{o.label}</span>
          {counts && <span className="rounded-md bg-slate-100 px-1.5 text-xs font-semibold tabular-nums text-ink-soft">{formatNumber(counts[o.value] ?? 0)}</span>}
        </label>
      ))}
    </fieldset>
  );
}

type Props = {
  filters: Filters;
  path: string;
  total?: number | null;
  fallbackRange?: DatePreset;
  facets?: Facets | null;
  slaCounts?: Record<string, number> | null;
  /** "Removed filters outside your jurisdiction: …" (set by the page's scope guard). */
  notice?: string | null;
  onDismissNotice?: () => void;
};

export function FilterBar({ filters: f, path, total, fallbackRange, facets, slaCounts, notice, onDismissNotice }: Props) {
  const { api, me, departments } = useConsole();
  const { lang, t } = useI18n();
  const go = useFilterNav(path);
  const set = (patch: Partial<Filters>) => go(updateFilters(f, patch));
  const lock = lockedBy(me.scopes, me.role);
  const [undo, setUndo] = useState<Filters | null>(null);
  const [showMore, setShowMore] = useState(false);
  // Phones: only search + a "Filters" toggle show until opened (controls stay in the DOM, hidden by CSS).
  const [phoneOpen, setPhoneOpen] = useState(false);
  // "Custom range…" opens the From/To inputs even before either date is set.
  const [customOpen, setCustomOpen] = useState(false);
  const [draft, setDraft] = useState<{ from?: string; to?: string }>({ from: f.from, to: f.to });
  const [dateError, setDateError] = useState<string | null>(null);
  useEffect(() => setDraft({ from: f.from, to: f.to }), [f.from, f.to]);

  const effState = f.state ?? lock.state;
  const effDistrict = f.district ?? lock.district;
  const districts = useAsync<Named[]>(() => (effState ? api.districts(effState) : Promise.resolve([])), [api, effState]);
  const areas = useAsync<Named[]>(() => (effDistrict ? api.areas(effDistrict) : Promise.resolve([])), [api, effDistrict]);
  // Officers only get the areas their scope covers (the server may already filter; this keeps it right either way).
  const areaOptions = (areas.data ?? []).filter((a) => !lock.areas || lock.areas.includes(a.code));

  useEffect(() => {
    if (!undo) return;
    const timer = window.setTimeout(() => setUndo(null), 8000);
    return () => window.clearTimeout(timer);
  }, [undo]);

  const hiName = (n: Named | undefined) => (n ? (lang === "hi" && n.name_hi) || n.name : undefined);
  const deptCodes = (departments.length ? departments.map((d) => d.code) : DEFAULT_DEPT_ORDER).filter((c) => !lock.dept || c === lock.dept);
  const districtName = (c?: number) => hiName(districts.data?.find((d) => d.code === c)) ?? (c === lock.district ? lock.districtName : undefined) ?? (c ? `${t("f.district")} ${c}` : "");
  const areaName = (c?: number) => hiName(areas.data?.find((d) => d.code === c)) ?? (c ? `${t("f.area")} ${c}` : "");
  const subName = (code: string) => {
    for (const d of departments) {
      const s = d.subcategories?.find((x) => x.code === code);
      if (s) return (lang === "hi" && s.name_hi) || s.name_en;
    }
    return code.replace(/_/g, " ");
  };

  const chips: { key: string; label: string; remove: () => void }[] = [];
  if (f.state && f.state !== lock.state) chips.push({ key: "state", label: `${t("f.state")}: ${stateName(f.state, lang)}`, remove: () => set({ state: undefined }) });
  if (f.district && f.district !== lock.district) chips.push({ key: "district", label: `${t("f.district")}: ${districtName(f.district)}`, remove: () => set({ district: undefined }) });
  if (f.area) chips.push({ key: "area", label: `${t("f.area")}: ${areaName(f.area)}`, remove: () => set({ area: undefined }) });
  for (const d of f.dept) if (d !== lock.dept) chips.push({ key: `dept-${d}`, label: departmentName(departments, d, lang), remove: () => set({ dept: f.dept.filter((x) => x !== d) }) });
  if (f.sub) chips.push({ key: "sub", label: t("f.sub", { x: subName(f.sub) }), remove: () => set({ sub: undefined }) });
  for (const s of f.status) chips.push({ key: `status-${s}`, label: t(statusKey(s)), remove: () => set({ status: f.status.filter((x) => x !== s) }) });
  for (const p of f.priority) chips.push({ key: `pri-${p}`, label: t(priorityKey(p)), remove: () => set({ priority: f.priority.filter((x) => x !== p) }) });
  if (f.sla) chips.push({ key: "sla", label: t(SLA_KEY[f.sla]), remove: () => set({ sla: undefined }) });
  if (f.range) chips.push({ key: "range", label: t(PRESET_KEY[f.range]), remove: () => set({ range: undefined }) });
  if (f.from || f.to)
    chips.push({ key: "dates", label: `${f.from ? formatDay(f.from) : "…"} – ${f.to ? formatDay(f.to) : "…"}`, remove: () => { setCustomOpen(false); set({ from: undefined, to: undefined }); } });
  if (f.dateField === "resolved") chips.push({ key: "df", label: t("f.datesResolved"), remove: () => set({ dateField: undefined }) });
  for (const l of f.lang) chips.push({ key: `lang-${l}`, label: LANG_LABEL[l]?.[lang === "hi" ? 1 : 0] ?? l, remove: () => set({ lang: f.lang.filter((x) => x !== l) }) });
  for (const s of f.source) chips.push({ key: `src-${s}`, label: t(SOURCE_KEY[s]), remove: () => set({ source: f.source.filter((x) => x !== s) }) });
  if (f.assigned) chips.push({ key: "assigned", label: t("f.assignedMe"), remove: () => set({ assigned: undefined }) });
  if (f.office) chips.push({ key: "office", label: t("f.office", { n: f.office }), remove: () => set({ office: undefined }) });
  if (f.callback) chips.push({ key: "callback", label: t(`f.callback.${f.callback}` as MsgKey), remove: () => set({ callback: undefined }) });
  if (f.q) chips.push({ key: "q", label: `“${f.q}”`, remove: () => set({ q: undefined }) });

  const onState = (v: string) => {
    const code = v ? Number(v) : undefined;
    if (f.district || f.area) setUndo(f);
    set({ state: code });
  };

  const custom = customOpen || !!(f.from || f.to);
  const dateValue = f.range ?? (custom ? "custom" : (fallbackRange ?? ""));
  const today = istDate(new Date());

  /** Apply the custom dates only when they make sense; otherwise explain inline and send nothing. */
  const applyDates = (next: { from?: string; to?: string }) => {
    setDraft(next);
    if ((next.from && next.from > today) || (next.to && next.to > today)) return setDateError(t("date.future"));
    if (next.from && next.to && next.from > next.to) return setDateError(t("date.swap"));
    setDateError(null);
    set({ from: next.from || undefined, to: next.to || undefined });
  };

  const moreCount = f.lang.length + f.source.length + (f.dateField === "resolved" ? 1 : 0);
  const on = "!bg-brand-50 !text-brand-800 !ring-brand-300";

  return (
    <div className="z-20 mb-5 space-y-3 rounded-card bg-white/95 p-3 shadow-card ring-1 ring-line backdrop-blur md:sticky md:top-[67px]" role="region" aria-label="Filters">
      {notice && (
        <p role="status" className="flex items-start gap-2 rounded-xl bg-soon-bg p-2.5 text-[13px] font-medium text-soon-fg ring-1 ring-inset ring-soon-border/60">
          <Info aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          <span className="flex-1">{notice}</span>
          {onDismissNotice && (
            <button type="button" onClick={onDismissNotice} aria-label={t("action.close")} className="grid size-7 place-items-center rounded-md hover:bg-white/60 max-sm:size-11">
              <X aria-hidden="true" className="size-4" />
            </button>
          )}
        </p>
      )}
      <form
        className="flex flex-wrap items-center gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          const q = new FormData(e.currentTarget).get("q");
          const norm = typeof q === "string" ? normalizeQuery(q) : "";
          set({ q: norm || undefined });
        }}
      >
        <span className="relative flex min-w-0 flex-[1_1_15rem] items-center">
          <label htmlFor="f-q" className="sr-only">{t("f.searchLabel")}</label>
          <Search aria-hidden="true" className="pointer-events-none absolute left-3 size-4 text-ink-faint" />
          <input id="f-q" name="q" key={f.q ?? ""} defaultValue={f.q ?? ""} placeholder={t("f.searchPh")} enterKeyHint="search" className={`${field.input} !min-h-9 max-sm:!min-h-12 !rounded-full pl-9 pr-24 text-sm`} />
          <kbd aria-hidden="true" className="pointer-events-none absolute right-[4.6rem] hidden rounded bg-slate-100 px-1.5 text-[11px] font-semibold text-ink-faint ring-1 ring-line lg:block">/</kbd>
          <button type="submit" className="absolute right-1 min-h-7 rounded-full bg-brand-700 px-3 text-xs font-semibold text-white hover:bg-brand-800 max-sm:right-0.5 max-sm:min-h-11 max-sm:min-w-16 max-sm:text-sm">{t("f.search")}</button>
        </span>
        <button type="button" className={cx(PILL, "sm:hidden", (phoneOpen || chips.length > 0) && PILL_ON)} aria-expanded={phoneOpen} onClick={() => setPhoneOpen((o) => !o)}>
          <SlidersHorizontal aria-hidden="true" className="size-4" />
          {t("f.filters")}{chips.length ? ` (${chips.length})` : ""}
        </button>
        <span className={cx("contents", !phoneOpen && "max-sm:hidden")}>
        <span aria-hidden="true" className="mx-1 hidden h-6 w-px bg-line lg:block" />
        {lock.state ? (
          <span className={lockedCls} title="Your jurisdiction">
            <LockIcon aria-hidden="true" className="size-3.5" /> {stateName(lock.state, lang) || lock.stateName}
            <span className="sr-only">{t("f.locked")}</span>
          </span>
        ) : (
          <>
            <label className="sr-only" htmlFor="f-state">{t("f.state")}</label>
            <select id="f-state" className={cx(selectCls, f.state && on)} value={f.state ?? ""} onChange={(e) => onState(e.target.value)}>
              <option value="">{t("f.allStates")}</option>
              {[...STATE_LIST].sort((a, b) => a.name_en.localeCompare(b.name_en)).map((s) => (
                <option key={s.code} value={s.code}>
                  {lang === "hi" ? s.name_hi : s.name_en}
                </option>
              ))}
            </select>
          </>
        )}
        {lock.district ? (
          <span className={lockedCls} title="Your jurisdiction">
            <LockIcon aria-hidden="true" className="size-3.5" /> {districtName(lock.district)}
            <span className="sr-only">{t("f.locked")}</span>
          </span>
        ) : (
          <>
            <label className="sr-only" htmlFor="f-district">{t("f.district")}</label>
            <select id="f-district" className={cx(selectCls, f.district && on)} disabled={!effState || districts.loading} value={f.district ?? ""}
              onChange={(e) => set({ district: e.target.value ? Number(e.target.value) : undefined })}
              title={!effState ? "Choose a state first" : undefined}>
              <option value="">{!effState ? t("f.districtPick") : districts.loading ? t("f.loadingDistricts") : t("f.allDistricts")}</option>
              {districts.data?.map((d) => (
                <option key={d.code} value={d.code}>{hiName(d)}</option>
              ))}
            </select>
          </>
        )}
        <label className="sr-only" htmlFor="f-area">{t("f.area")}</label>
        <select id="f-area" className={cx(selectCls, f.area && on)} disabled={!effDistrict || areas.loading || (lock.areas != null && areaOptions.length === 0)} value={f.area ?? ""}
          onChange={(e) => set({ area: e.target.value ? Number(e.target.value) : undefined })}
          title={!effDistrict ? "Choose a district first" : undefined}>
          <option value="">{!effDistrict ? t("f.areaPick") : areas.loading ? t("f.loadingAreas") : lock.areas ? t("f.myAreas") : t("f.allAreas")}</option>
          {areaOptions.map((d) => (
            <option key={d.code} value={d.code}>{hiName(d)}</option>
          ))}
        </select>
        <span aria-hidden="true" className="mx-1 hidden h-6 w-px bg-line lg:block" />
        {lock.dept ? (
          <span className={lockedCls} title="Your jurisdiction">
            <LockIcon aria-hidden="true" className="size-3.5" /> {departmentName(departments, lock.dept, lang)}
          </span>
        ) : (
          <Dropdown label={t("f.department")} count={f.dept.length}>
            <CheckList name={t("f.department")} selected={f.dept} counts={facets?.department}
              options={deptCodes.map((c) => ({ value: c, label: departmentName(departments, c, lang) }))}
              onChange={(dept) => set({ dept })} />
          </Dropdown>
        )}
        <Dropdown label={t("f.status")} count={f.status.length}>
          <CheckList name={t("f.status")} selected={f.status} counts={facets?.status} options={STATUSES.map((s) => ({ value: s, label: t(statusKey(s)) }))}
            onChange={(status) => set({ status: status as Filters["status"] })} />
        </Dropdown>
        <Dropdown label={t("f.priority")} count={f.priority.length}>
          <CheckList name={t("f.priority")} selected={f.priority} counts={facets?.priority} options={PRIORITIES.map((s) => ({ value: s, label: t(priorityKey(s)) }))}
            onChange={(priority) => set({ priority: priority as Filters["priority"] })} />
        </Dropdown>
        <label className="sr-only" htmlFor="f-sla">{t("f.sla")}</label>
        <select id="f-sla" className={cx(selectCls, f.sla && on)} value={f.sla ?? ""} onChange={(e) => set({ sla: (e.target.value || undefined) as Filters["sla"] })}>
          <option value="">{t("f.slaAny")}</option>
          {SLA_FILTERS.map((s) => {
            const n = facets?.sla?.[s] ?? slaCounts?.[s];
            return (
              <option key={s} value={s}>
                {t(SLA_KEY[s])}{n != null ? ` (${formatNumber(n)})` : ""}
              </option>
            );
          })}
        </select>
        <span className="relative inline-flex items-center">
          <CalendarDays aria-hidden="true" className="pointer-events-none absolute left-3 z-[1] size-4 text-ink-faint" />
          <label className="sr-only" htmlFor="f-date">{t("f.date")}</label>
          <select id="f-date" className={cx(selectCls, "pl-8", (f.range || custom) && on)} value={dateValue}
            onChange={(e) => {
              const v = e.target.value;
              if (v === "custom") {
                setCustomOpen(true);
                setDateError(null);
                // Keep the list as it is until real dates are picked (no request yet).
                if (f.range) set({ range: undefined });
              } else {
                setCustomOpen(false);
                setDateError(null);
                set({ range: (v || undefined) as DatePreset | undefined, from: undefined, to: undefined });
              }
            }}>
            {!fallbackRange && <option value="">{t("date.any")}</option>}
            {DATE_PRESETS.map((p) => (
              <option key={p} value={p}>{t(PRESET_KEY[p])}</option>
            ))}
            <option value="custom">{t("date.custom")}</option>
          </select>
        </span>
        {dateValue === "custom" && (
          <span className="inline-flex flex-wrap items-center gap-1.5 text-[13px] font-medium text-ink-soft">
            <label htmlFor="f-from">{t("date.from")}</label>
            <input id="f-from" type="date" max={draft.to || today} aria-invalid={dateError ? true : undefined} aria-describedby={dateError ? "f-date-error" : undefined}
              className={`${field.input} !min-h-9 max-sm:!min-h-11 !w-auto !rounded-full text-[13px]`} value={draft.from ?? ""} onChange={(e) => applyDates({ ...draft, from: e.target.value || undefined })} />
            <label htmlFor="f-to">{t("date.to")}</label>
            <input id="f-to" type="date" min={draft.from} max={today} aria-invalid={dateError ? true : undefined} aria-describedby={dateError ? "f-date-error" : undefined}
              className={`${field.input} !min-h-9 max-sm:!min-h-11 !w-auto !rounded-full text-[13px]`} value={draft.to ?? ""} onChange={(e) => applyDates({ ...draft, to: e.target.value || undefined })} />
          </span>
        )}
        <button type="button" className={cx(PILL, (showMore || moreCount > 0) && PILL_ON)} aria-expanded={showMore} onClick={() => setShowMore((s) => !s)}>
          <SlidersHorizontal aria-hidden="true" className="size-4" />
          {t("f.more")} {moreCount > 0 ? `(${moreCount})` : ""}
        </button>
        </span>
      </form>
      {dateError && (
        <p id="f-date-error" role="alert" className={field.error}>
          <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          {dateError}
        </p>
      )}
      {showMore && (
        <div className="grid animate-rise-in gap-5 rounded-xl bg-canvas p-4 ring-1 ring-inset ring-line sm:grid-cols-[2fr_1fr_1fr]">
          <div>
            <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-ink-faint">{t("f.language")}</p>
            <div className="grid grid-cols-2 gap-x-2">
              <CheckList name={t("f.language")} selected={f.lang} counts={facets?.language} options={LANGUAGES.map((l) => ({ value: l, label: LANG_LABEL[l]?.[lang === "hi" ? 1 : 0] ?? l }))} onChange={(v) => set({ lang: v })} />
            </div>
          </div>
          <div>
            <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-ink-faint">{t("f.source")}</p>
            <CheckList name={t("f.source")} selected={f.source} counts={facets?.source} options={SOURCES.map((s) => ({ value: s, label: t(SOURCE_KEY[s]) }))} onChange={(v) => set({ source: v as Filters["source"] })} />
          </div>
          <fieldset>
            <legend className="mb-1 text-xs font-semibold uppercase tracking-wide text-ink-faint">{t("f.dateField")}</legend>
            {(["created", "resolved"] as const).map((d) => (
              <label key={d} className="flex min-h-11 items-center gap-2.5 rounded-lg px-2.5 text-sm hover:bg-white">
                <input type="radio" name="date_field" className="size-4 accent-brand-700" checked={(f.dateField ?? "created") === d} onChange={() => set({ dateField: d === "resolved" ? "resolved" : undefined })} />
                {d === "created" ? t("f.filedDate") : t("f.resolvedDate")}
              </label>
            ))}
          </fieldset>
        </div>
      )}
      {(districts.error != null || areas.error != null) && (
        <p role="alert" className="text-sm text-red-900">
          {errorText(districts.error ?? areas.error)}{" "}
          <button type="button" className="font-semibold underline" onClick={() => { districts.reload(); areas.reload(); }}>{t("error.retry")}</button>
        </p>
      )}
      {(chips.length > 0 || total != null) && (
        <div className={cx("flex flex-wrap items-center gap-1.5", chips.length > 0 ? "border-t border-line pt-3" : "-mt-1")} aria-live="polite">
          {chips.map((c) => (
            <span key={c.key} className="inline-flex min-h-7 animate-fade-in items-center gap-0.5 rounded-full bg-brand-50 pl-2.5 text-[13px] font-semibold text-brand-800 ring-1 ring-inset ring-brand-200">
              {c.label}
              <button type="button" onClick={c.remove} aria-label={`Remove filter ${c.label}`} title={t("f.remove", { x: c.label })} className="grid size-7 place-items-center rounded-full text-brand-600 hover:bg-brand-100 hover:text-brand-900 max-sm:size-11">
                <X aria-hidden="true" className="size-3.5" />
              </button>
            </span>
          ))}
          <span className="ml-auto flex items-center gap-3 text-[13px]">
            {chips.length > 0 && (
              <button type="button" className="font-semibold text-ink-soft underline-offset-4 hover:text-ink hover:underline max-sm:min-h-11" onClick={() => { setCustomOpen(false); go({ dept: [], status: [], priority: [], lang: [], source: [], sort: f.sort }); }}>
                {t("f.clearAll")}
              </button>
            )}
            {total != null && (
              <span className={cx("rounded-full bg-slate-100 px-2.5 py-0.5 font-semibold tabular-nums text-ink", dateError && "opacity-50")} data-testid="result-count">
                {t("f.count", { n: formatNumber(total) })}
              </span>
            )}
          </span>
        </div>
      )}
      {undo && (
        <Toast action={<button type="button" className="rounded-md px-2 py-1 font-bold text-accent-200 underline-offset-4 hover:underline" onClick={() => { go(undo); setUndo(null); }}>{t("f.undo")}</button>}>
          {t("f.stateChanged")}
        </Toast>
      )}
    </div>
  );
}
