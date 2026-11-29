// Hand-built SVG/HTML charts for the overview (no chart dependency). One navy sequential scale for magnitude;
// trend series use a validated 3-colour set (dataviz validator: lightness, chroma, CVD ΔE ≥ 9.8, contrast all PASS)
// and are also direct-labelled + dash-encoded, so identity never depends on colour alone.
import { TrendingUp } from "lucide-react";
import { useId, useMemo, useRef, useState } from "react";
import type { HeatRow, RegionRow, TopProblem, TrendPoint } from "../api/types";
import { formatDay, formatHoursAsDays, formatNumber, formatPct } from "../lib/format";
import { cx, table } from "../../ui/kit";

export const SCALE = ["#e8edf7", "#a9bbe3", "#4a68b8", "#2e4fa3", "#14296b"];
const SCALE_TEXT = ["#0e1a2e", "#0e1a2e", "#ffffff", "#ffffff", "#ffffff"];
export const MIN_TO_RATE = 30;
const AXIS = "#5d6a80";
const GRID = "#e9ecf3";

export type MapMetric = "breach_rate" | "breached_per_lakh" | "open" | "median_resolve_hours";
export const METRIC_LABEL: Record<MapMetric, string> = {
  breach_rate: "Breach rate",
  breached_per_lakh: "SLA breached per 1 lakh people",
  open: "Open complaints",
  median_resolve_hours: "Median time to resolve",
};

export function metricValue(r: RegionRow, m: MapMetric): number | null {
  const v = r[m];
  return v == null ? null : Number(v);
}
export function formatMetric(v: number | null, m: MapMetric) {
  if (v == null) return "—";
  if (m === "breach_rate") return formatPct(v);
  if (m === "median_resolve_hours") return formatHoursAsDays(v);
  if (m === "breached_per_lakh") return v.toFixed(1);
  return formatNumber(v);
}

/** 5 equal steps from 0 to the max of the rated rows. Returns -1 for "too few to rate". */
const tooFew = (r: RegionRow) => r.too_few_to_rate ?? r.total < MIN_TO_RATE;

export function binner(rows: RegionRow[], m: MapMetric) {
  const rated = rows.filter((r) => !tooFew(r) || m === "open");
  const max = Math.max(0, ...rated.map((r) => metricValue(r, m) ?? 0));
  return (r: RegionRow | undefined) => {
    if (!r) return -2;
    if (m !== "open" && tooFew(r)) return -1;
    const v = metricValue(r, m);
    if (v == null) return -1;
    if (max <= 0) return 0;
    return Math.min(4, Math.floor((v / max) * 5));
  };
}

const HATCH = "repeating-linear-gradient(135deg, #eef1f6 0 5px, #dde2eb 5px 7px)";

export function ScaleLegend({ metric, max }: { metric: MapMetric; max: number }) {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs font-medium text-ink-soft" aria-hidden="true">
      <span className="flex items-center gap-1.5">
        Low
        <span className="flex overflow-hidden rounded-full ring-1 ring-line">
          {SCALE.map((c, i) => (
            <span key={c} className="inline-block h-2.5 w-7" style={{ background: c }} title={`${formatMetric((max * i) / 5, metric)}–${formatMetric((max * (i + 1)) / 5, metric)}`} />
          ))}
        </span>
        High
      </span>
      <span className="flex items-center gap-1.5">
        <span className="inline-block h-2.5 w-5 rounded-full ring-1 ring-line" style={{ background: HATCH }} />
        Too few to rate (&lt;{MIN_TO_RATE})
      </span>
      <span className="flex items-center gap-1.5">
        <span className="inline-block h-2.5 w-5 rounded-full border border-dashed border-slate-300 bg-white" />
        Not in pilot / no complaints yet
      </span>
    </div>
  );
}

type TileProps = {
  tiles: { code: number; label: string; full: string; row?: number; col?: number }[];
  rows: RegionRow[];
  metric: MapMetric;
  onPick: (code: number) => void;
  grid?: boolean;
  deptName: (c: string | null | undefined) => string;
};

/** Tile-grid map (states placed roughly geographically) or a wrap of tiles (districts/areas). */
export function TileMap({ tiles, rows, metric, onPick, grid = true, deptName }: TileProps) {
  const byCode = useMemo(() => new Map(rows.map((r) => [r.code, r])), [rows]);
  const bin = binner(rows, metric);
  const [hover, setHover] = useState<number | null>(null);
  const h = hover != null ? byCode.get(hover) : undefined;
  const hTile = tiles.find((x) => x.code === hover);
  const cols = grid ? Math.max(...tiles.map((t) => (t.col ?? 0) + 1)) : 0;
  return (
    <div className="space-y-3">
      <div
        className={grid ? "mx-auto grid max-w-[560px] gap-1 sm:gap-1.5" : "flex flex-wrap gap-1.5"}
        style={grid ? { gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` } : undefined}
        onMouseLeave={() => setHover(null)}
      >
        {tiles.map((t) => {
          const r = byCode.get(t.code);
          const b = bin(r);
          const bg = b >= 0 ? SCALE[b] : b === -1 ? HATCH : "#ffffff";
          const fg = b >= 0 ? SCALE_TEXT[b] : b === -1 ? "#46546b" : "#8a94a6";
          const value = r ? (b === -1 ? "few" : formatMetric(metricValue(r, metric), metric)) : "";
          return (
            <button
              key={t.code}
              type="button"
              onClick={() => onPick(t.code)}
              onMouseEnter={() => setHover(t.code)}
              onFocus={() => setHover(t.code)}
              onBlur={() => setHover(null)}
              aria-label={`${t.full}: ${r ? `${METRIC_LABEL[metric]} ${value}, ${formatNumber(r.open)} open (filed in period)` : "not in the pilot yet, no complaints"}. Open ${t.full}.`}
              className={cx(
                "flex min-w-0 flex-col items-center justify-center overflow-hidden rounded-lg p-0.5 text-center leading-tight transition-[transform,box-shadow] duration-150 hover:z-10 hover:-translate-y-0.5 hover:shadow-raised hover:ring-2 hover:ring-ink/70 focus-visible:z-10 sm:p-1",
                grid ? "aspect-square" : "min-h-16 min-w-24 px-3",
                b === -2 && "border border-dashed border-slate-300 hover:ring-1 hover:ring-slate-300 hover:shadow-none hover:translate-y-0",
                b >= 3 && "shadow-[inset_0_-2px_0_rgb(0_0_0/0.12)]",
              )}
              style={{ gridRow: grid ? (t.row ?? 0) + 1 : undefined, gridColumn: grid ? (t.col ?? 0) + 1 : undefined, background: bg, color: fg }}
            >
              <span className={`font-bold ${grid ? "text-[11px] sm:text-[13px]" : "text-sm"} ${b === -2 ? "font-semibold" : ""}`}>{t.label}</span>
              {value && <span className="max-w-full truncate text-[10px] font-semibold tabular-nums opacity-95 sm:text-[12px]">{value}</span>}
            </button>
          );
        })}
      </div>
      <div className="flex min-h-12 items-center rounded-xl bg-canvas px-3 py-2 text-sm ring-1 ring-inset ring-line" aria-live="polite">
        {hTile ? (
          <p>
            <span className="font-semibold">{hTile.full}</span>
            {h ? (
              <span className="text-ink-soft"> · {METRIC_LABEL[metric]} <b className="text-ink">{formatMetric(metricValue(h, metric), metric)}</b> · <b className="text-ink">{formatNumber(h.total)}</b> filed in period{h.open_now != null ? <> · right now <b className="text-ink">{formatNumber(h.open_now)}</b> open, <b className="text-ink">{formatNumber(h.breached_open_now)}</b> breached (any filing date)</> : <>, <b className="text-ink">{formatNumber(h.open)}</b> still open, <b className="text-ink">{formatNumber(h.breached_open)}</b> breached</>}
                {h.worst_department ? ` · Worst: ${deptName(h.worst_department)}` : ""}
                {tooFew(h) && metric !== "open" ? ` · only ${h.total} complaints, too few to rate` : ""}</span>
            ) : (
              <span className="text-ink-soft"> · not in the pilot yet, or no complaints in this period</span>
            )}
          </p>
        ) : (
          <span className="text-ink-faint">Hover or focus a tile for details; click to drill down.</span>
        )}
      </div>
    </div>
  );
}

/** Ranked bar list beside the map: rated regions only (≥ 30 complaints), so small samples never top the list. */
export function RegionRanking({ rows, metric, onPick, limit = 8 }: { rows: RegionRow[]; metric: MapMetric; onPick: (c: number) => void; limit?: number }) {
  const rated = rows.filter((r) => (metric === "open" || !tooFew(r)) && metricValue(r, metric) != null);
  const sorted = [...rated].sort((a, b) => (metricValue(b, metric) ?? 0) - (metricValue(a, metric) ?? 0)).slice(0, limit);
  const max = Math.max(...sorted.map((r) => metricValue(r, metric) ?? 0), 0.0001);
  const few = rows.length - rated.length;
  return (
    <div className="flex h-full flex-col">
      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-ink-faint">Highest {METRIC_LABEL[metric].toLowerCase()}</p>
      {sorted.length === 0 ? (
        <p className="text-sm text-ink-soft">No region has enough complaints to rate yet.</p>
      ) : (
        <ol className="space-y-1">
          {sorted.map((r, i) => {
            const v = metricValue(r, metric) ?? 0;
            return (
              <li key={r.code}>
                <button type="button" onClick={() => onPick(r.code)} className="group w-full rounded-lg px-2 py-1.5 text-left hover:bg-brand-50/70" aria-label={`${r.name}: ${METRIC_LABEL[metric]} ${formatMetric(v, metric)}, ${formatNumber(r.total)} complaints. Open ${r.name}.`}>
                  <span className="flex items-baseline gap-2 text-sm">
                    <span aria-hidden="true" className="w-4 text-right text-xs font-semibold tabular-nums text-ink-faint">{i + 1}</span>
                    <span className="min-w-0 flex-1 truncate font-medium">{r.name}</span>
                    <span className="font-semibold tabular-nums">{formatMetric(v, metric)}</span>
                  </span>
                  <span aria-hidden="true" className="ml-6 mt-1 flex items-center gap-2">
                    <span className="block h-1.5 flex-1 overflow-hidden rounded-full bg-slate-100">
                      <span className="block h-full rounded-full" style={{ width: `${Math.max(3, (v / max) * 100)}%`, background: SCALE[Math.min(4, Math.floor((v / max) * 5))] === SCALE[0] ? SCALE[1] : SCALE[Math.min(4, Math.floor((v / max) * 5))] }} />
                    </span>
                    <span className="w-14 text-right text-[11px] tabular-nums text-ink-faint">{formatNumber(r.total)} filed</span>
                  </span>
                </button>
              </li>
            );
          })}
        </ol>
      )}
      {few > 0 && metric !== "open" && <p className="mt-auto pt-3 text-xs text-ink-faint">{few} more with fewer than {MIN_TO_RATE} complaints: too few to rate.</p>}
    </div>
  );
}

export function RegionTable({ rows, metric, onPick, deptName, caption }: { rows: RegionRow[]; metric: MapMetric; onPick: (c: number) => void; deptName: (c: string | null | undefined) => string; caption: string }) {
  const sorted = [...rows].sort((a, b) => (metricValue(b, metric) ?? -1) - (metricValue(a, metric) ?? -1));
  return (
    <div className="-mx-4 max-h-[28rem] overflow-auto sm:-mx-5">
      <table className={table.table}>
        <caption className="sr-only">{caption}</caption>
        <thead className={table.thead}>
          <tr><th className={table.th}>Region</th><th className={`${table.th} text-right`}>{METRIC_LABEL[metric]}</th><th className={`${table.th} text-right`}>Open</th><th className={`${table.th} text-right`}>Breached</th><th className={table.th}>Worst dept</th></tr>
        </thead>
        <tbody>
          {sorted.map((r) => (
            <tr key={r.code} className={table.tr}>
              <th scope="row" className={`${table.td} font-medium`}><button type="button" className="text-left text-brand-700 underline-offset-4 hover:underline" onClick={() => onPick(r.code)}>{r.name}</button></th>
              <td className={`${table.td} text-right tabular-nums`}>{tooFew(r) && metric !== "open" ? <span className="text-ink-faint">too few</span> : formatMetric(metricValue(r, metric), metric)}</td>
              <td className={`${table.td} text-right tabular-nums`}>{formatNumber(r.open)}</td>
              <td className={`${table.td} text-right tabular-nums`}>{formatNumber(r.breached_open)}</td>
              <td className={`${table.td} text-ink-soft`}>{r.worst_department ? deptName(r.worst_department) : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function HeatTable({ data, deptName, deptShort, onRow, onCell, onCol, limit, rank = "count" }: {
  rank?: "count" | "rate";
  data: { departments: string[]; rows: HeatRow[] };
  deptName: (c: string) => string;
  deptShort: (c: string) => string;
  onRow: (code: number) => void;
  onCell: (code: number, dept: string) => void;
  onCol: (dept: string) => void;
  limit: number | null;
}) {
  const rates = data.rows.flatMap((r) => Object.values(r.cells).map((c) => c.breach_rate ?? 0));
  const max = Math.max(0.0001, ...rates);
  const bin = (v: number | null) => (v == null ? -1 : Math.min(4, Math.floor((v / max) * 5)));
  // Rank by rate only rows with enough complaints; small samples go last and say "too few".
  const rated = (r: HeatRow) => (r.too_few_to_rate != null ? !r.too_few_to_rate : (r.total.total ?? 0) >= MIN_TO_RATE);
  // Default: most open-breached complaints first (a count is never noise). Rate mode ranks only rows with n ≥ 30.
  const rows = [...data.rows].sort((a, b) =>
    rank === "count"
      ? (b.total.breached_open ?? 0) - (a.total.breached_open ?? 0) || (b.total.total ?? 0) - (a.total.total ?? 0)
      : Number(rated(b)) - Number(rated(a)) || (rated(a) ? (b.total.breach_rate ?? 0) - (a.total.breach_rate ?? 0) : (b.total.total ?? 0) - (a.total.total ?? 0)),
  );
  const shown = limit ? rows.slice(0, limit) : rows;
  const cell = (c: HeatCell | undefined) => {
    const b = c && c.total >= 1 ? bin(c.breach_rate) : -1;
    return { background: b >= 0 ? SCALE[b] : "#f6f7fa", color: b >= 0 ? SCALE_TEXT[b] : "#8a94a6" };
  };
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-separate border-spacing-[3px] text-sm">
        <caption className="sr-only">SLA breach rate by region and department</caption>
        <thead>
          <tr>
            <th scope="col" className="pb-1 text-left text-xs font-semibold text-ink-soft">Region</th>
            {data.departments.map((d) => (
              <th key={d} scope="col" className="pb-1 text-xs">
                <button type="button" className="rounded px-1 font-semibold text-ink-soft hover:bg-brand-50 hover:text-brand-800" onClick={() => onCol(d)} title={`Filter overview to ${deptName(d)}`} aria-label={`Filter overview to ${deptName(d)}`}>
                  {deptShort(d)}
                </button>
              </th>
            ))}
            <th scope="col" className="pb-1 text-xs font-semibold text-ink">Total</th>
          </tr>
        </thead>
        <tbody>
          {shown.map((r) => (
            <tr key={r.code}>
              <th scope="row" className="whitespace-nowrap pr-2 text-left font-medium">
                <button type="button" className="text-left text-[13px] text-ink hover:text-brand-700 hover:underline underline-offset-4" onClick={() => onRow(r.code)}>{r.name}</button>
              </th>
              {data.departments.map((d) => {
                const c = r.cells[d];
                return (
                  <td key={d} className="p-0">
                    <button type="button" onClick={() => onCell(r.code, d)} style={cell(c)}
                      className="block min-h-8 w-full min-w-10 rounded-md px-0.5 text-center text-xs font-medium tabular-nums transition-shadow hover:ring-2 hover:ring-ink/70"
                      title={`${r.name} · ${deptName(d)}: ${c ? `${c.breached != null ? `${formatNumber(c.breached)} of ${formatNumber(c.total)} breached (${formatPct(c.breach_rate)})` : `${formatPct(c.breach_rate)} breached of ${formatNumber(c.total)}`}. Click for all ${formatNumber(c.total)}.` : "no complaints"}`}
                      aria-label={`${r.name}, ${deptName(d)}: ${c ? formatPct(c.breach_rate) : "no complaints"}. Open queue.`}>
                      {c && c.total ? formatPct(c.breach_rate) : "·"}
                    </button>
                  </td>
                );
              })}
              <td className="p-0 pl-1">
                {rated(r) ? (
                  <span style={cell(r.total)} className="block min-h-8 min-w-11 rounded-md px-0.5 py-1.5 text-center text-xs font-bold tabular-nums ring-1 ring-inset ring-black/5" title={`${formatNumber(r.total.total)} complaints`}>{formatPct(r.total.breach_rate)}</span>
                ) : (
                  <span style={{ background: HATCH }} className="block min-h-8 min-w-11 rounded-md px-0.5 py-1.5 text-center text-[10px] font-semibold text-ink-soft" title={`Only ${formatNumber(r.total.total)} complaints: too few to rate`}>few</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
type HeatCell = HeatRow["total"];

const SPARK = { brand: "#3450a6", danger: "#b3261e" } as const;

export function Sparkline({ values, label, tone = "brand" }: { values: number[] | null | undefined; label: string; tone?: keyof typeof SPARK }) {
  const gid = "sp" + useId().replace(/[^a-zA-Z0-9]/g, "");
  if (!values || values.length < 2) return null;
  const max = Math.max(...values, 1);
  const min = Math.min(...values, 0);
  const pt = (v: number, i: number) => [(i / (values.length - 1)) * 100, 27 - ((v - min) / (max - min || 1)) * 24] as const;
  const pts = values.map((v, i) => pt(v, i).join(",")).join(" ");
  const [lx, ly] = pt(values[values.length - 1], values.length - 1);
  const c = SPARK[tone];
  return (
    <svg viewBox="0 0 100 30" preserveAspectRatio="none" className="h-8 w-full overflow-visible" role="img" aria-label={`${label}, last ${values.length} days`}>
      <defs>
        <linearGradient id={gid} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor={c} stopOpacity="0.18" />
          <stop offset="1" stopColor={c} stopOpacity="0" />
        </linearGradient>
      </defs>
      <polygon points={`0,30 ${pts} 100,30`} fill={`url(#${gid})`} />
      <polyline points={pts} fill="none" stroke={c} strokeWidth="1.75" vectorEffect="non-scaling-stroke" strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={lx} cy={ly} r="2.5" fill={c} stroke="#fff" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

export const SERIES = [
  { key: "created", label: "Created", color: "#2e4fa3", dash: undefined },
  { key: "resolved", label: "Resolved", color: "#0e8c6a", dash: undefined },
  { key: "breached_open", label: "Open breached", color: "#b3261e", dash: "6 4" },
] as const;

export function movingAverage(xs: number[], n = 7): number[] {
  return xs.map((_, i) => {
    const s = xs.slice(Math.max(0, i - n + 1), i + 1);
    return s.reduce((a, b) => a + b, 0) / s.length;
  });
}

export function TrendChart({ points, smooth, onBrush }: { points: TrendPoint[]; smooth: boolean; onBrush: (from: string, to: string) => void }) {
  const W = 640, H = 270, L = 40, R = 120, T = 14, B = 36;
  const id = "tc" + useId().replace(/[^a-zA-Z0-9]/g, "");
  const svg = useRef<SVGSVGElement>(null);
  const [hover, setHover] = useState<number | null>(null);
  const [drag, setDrag] = useState<{ a: number; b: number } | null>(null);
  const n = points.length;
  const series = SERIES.map((s) => {
    const raw = points.map((p) => p[s.key]);
    return { ...s, values: smooth && s.key !== "breached_open" ? movingAverage(raw) : raw, raw };
  });
  const max = Math.max(1, ...series.flatMap((s) => s.values));
  const niceMax = (() => {
    const p = 10 ** Math.floor(Math.log10(max));
    return Math.ceil(max / p) * p;
  })();
  const x = (i: number) => L + (n <= 1 ? 0 : (i / (n - 1)) * (W - L - R));
  const y = (v: number) => T + (1 - v / niceMax) * (H - T - B);
  const idxAt = (clientX: number) => {
    const r = svg.current?.getBoundingClientRect();
    if (!r || n === 0) return 0;
    const px = ((clientX - r.left) / r.width) * W;
    return Math.max(0, Math.min(n - 1, Math.round(((px - L) / (W - L - R)) * (n - 1))));
  };
  if (n === 0) return <p className="py-8 text-center text-sm text-ink-soft">No complaints in this period.</p>;
  const ticks = [0, niceMax / 4, niceMax / 2, (niceMax * 3) / 4, niceMax];
  const xTicks = [...new Set([0, Math.floor((n - 1) / 2), n - 1])];
  // Direct labels at the line ends, nudged apart so they never overlap.
  const ends = series.map((s) => ({ key: s.key, label: s.label, color: s.color, dash: s.dash, y: y(s.values[n - 1]) })).sort((a, b) => a.y - b.y);
  for (let i = 1; i < ends.length; i++) if (ends[i].y - ends[i - 1].y < 16) ends[i].y = ends[i - 1].y + 16;
  const created = series[0];
  return (
    <div className="relative">
      <svg
        ref={svg}
        viewBox={`0 0 ${W} ${H}`}
        className="w-full touch-pan-y select-none"
        role="img"
        aria-labelledby={`${id}-t`}
        onMouseMove={(e) => {
          const i = idxAt(e.clientX);
          setHover(i);
          if (drag) setDrag({ ...drag, b: i });
        }}
        onMouseLeave={() => { setHover(null); setDrag(null); }}
        onMouseDown={(e) => { const i = idxAt(e.clientX); setDrag({ a: i, b: i }); }}
        onMouseUp={() => {
          if (drag && drag.a !== drag.b) {
            const [a, b] = [Math.min(drag.a, drag.b), Math.max(drag.a, drag.b)];
            onBrush(points[a].day, points[b].day);
          }
          setDrag(null);
        }}
      >
        <title id={`${id}-t`}>Daily complaints created, resolved and open SLA-breached, {formatDay(points[0].day)} to {formatDay(points[n - 1].day)}</title>
        <defs>
          <linearGradient id={`${id}-area`} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0" stopColor={created.color} stopOpacity="0.14" />
            <stop offset="1" stopColor={created.color} stopOpacity="0" />
          </linearGradient>
        </defs>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={L} x2={W - R} y1={y(v)} y2={y(v)} stroke={GRID} strokeDasharray={v === 0 ? undefined : "3 4"} />
            <text x={L - 8} y={y(v) + 4} textAnchor="end" fontSize="11" fill={AXIS} className="tabular-nums">{formatNumber(Math.round(v))}</text>
          </g>
        ))}
        {xTicks.map((i) => (
          <text key={i} x={x(i)} y={H - B + 18} textAnchor={i === 0 ? "start" : i === n - 1 ? "end" : "middle"} fontSize="11" fill={AXIS}>{formatDay(points[i].day).slice(0, -5)}</text>
        ))}
        <text x={(L + W - R) / 2} y={H - 2} textAnchor="middle" fontSize="10.5" fill={AXIS}>Day (IST) · drag across the chart to set the date filter</text>
        <text x={10} y={(T + H - B) / 2} transform={`rotate(-90 10 ${(T + H - B) / 2})`} textAnchor="middle" fontSize="10.5" fill={AXIS}>Complaints per day</text>
        {drag && drag.a !== drag.b && (
          <rect x={x(Math.min(drag.a, drag.b))} y={T} width={Math.abs(x(drag.b) - x(drag.a))} height={H - T - B} fill="#263f8c" opacity="0.1" rx="4" />
        )}
        <polygon fill={`url(#${id}-area)`} points={`${x(0)},${y(0)} ${created.values.map((v, i) => `${x(i)},${y(v)}`).join(" ")} ${x(n - 1)},${y(0)}`} />
        {series.map((s) => (
          <polyline key={s.key} fill="none" stroke={s.color} strokeWidth="2.25" strokeDasharray={s.dash} strokeLinejoin="round" strokeLinecap="round"
            points={s.values.map((v, i) => `${x(i)},${y(v)}`).join(" ")} />
        ))}
        {ends.map((e) => (
          <g key={e.key}>
            <line x1={W - R + 8} x2={W - R + 22} y1={e.y} y2={e.y} stroke={e.color} strokeWidth="2.5" strokeDasharray={e.dash ? "4 3" : undefined} strokeLinecap="round" />
            <text x={W - R + 27} y={e.y + 4} fontSize="11.5" fontWeight="600" fill="#0e1a2e">{e.label}</text>
          </g>
        ))}
        {hover != null && (
          <g>
            <line x1={x(hover)} x2={x(hover)} y1={T} y2={H - B} stroke="#94a0b4" strokeDasharray="3 3" />
            {series.map((s) => <circle key={s.key} cx={x(hover)} cy={y(s.values[hover])} r="4.5" fill={s.color} stroke="#fff" strokeWidth="2" />)}
          </g>
        )}
      </svg>
      {hover != null && (
        <div className="pointer-events-none absolute top-1 w-52 animate-fade-in rounded-xl bg-white/95 p-3 text-xs shadow-pop ring-1 ring-line backdrop-blur"
          style={{ left: `clamp(0px, calc(${(x(hover) / W) * 100}% + 12px), calc(100% - 13rem))` }}>
          <p className="mb-1.5 font-semibold text-ink">{formatDay(points[hover].day)}</p>
          {series.map((s) => (
            <p key={s.key} className="flex items-center gap-2 py-0.5">
              <span aria-hidden="true" className="inline-block h-0.5 w-3 rounded-full" style={{ background: s.color }} />
              <span className="flex-1 text-ink-soft">{s.label}</span>
              <span className="font-semibold tabular-nums text-ink">{formatNumber(s.raw[hover])}</span>
            </p>
          ))}
          {smooth && <p className="mt-1 text-[11px] text-ink-faint">7-day avg: created {series[0].values[hover].toFixed(1)} · resolved {series[1].values[hover].toFixed(1)}</p>}
        </div>
      )}
    </div>
  );
}

export function TrendTable({ points }: { points: TrendPoint[] }) {
  return (
    <div className="-mx-4 max-h-72 overflow-auto sm:-mx-5">
      <table className={`${table.table} text-right tabular-nums`}>
        <caption className="sr-only">Daily trend</caption>
        <thead className={table.thead}><tr><th className={`${table.th} text-left`}>Day</th><th className={`${table.th} text-right`}>Created</th><th className={`${table.th} text-right`}>Resolved</th><th className={`${table.th} text-right`}>Open breached</th></tr></thead>
        <tbody>{points.map((p) => <tr key={p.day} className={table.tr}><th scope="row" className={`${table.td} text-left font-normal`}>{formatDay(p.day)}</th><td className={table.td}>{formatNumber(p.created)}</td><td className={table.td}>{formatNumber(p.resolved)}</td><td className={table.td}>{formatNumber(p.breached_open)}</td></tr>)}</tbody>
      </table>
    </div>
  );
}

export const isRising = (p: TopProblem) => p.rising ?? (p.count >= 20 && p.prev_count > 0 && p.count / p.prev_count > 1.5);

export function TopProblems({ items, deptName, onPick }: { items: TopProblem[]; deptName: (c: string) => string; onPick: (p: TopProblem) => void }) {
  if (!items.length) return <p className="py-8 text-center text-sm text-ink-soft">No complaints in this period.</p>;
  const max = Math.max(...items.map((p) => p.count), 1);
  return (
    <ol className="-mx-2 space-y-0.5">
      {items.slice(0, 10).map((p, i) => {
        const change = p.prev_count ? (p.count - p.prev_count) / p.prev_count : null;
        return (
          <li key={`${p.department_code}-${p.subcategory}`}>
            <button type="button" onClick={() => onPick(p)} className="group w-full rounded-lg px-2 py-1.5 text-left text-sm transition-colors hover:bg-brand-50/70">
              <span className="flex items-baseline gap-2">
                <span aria-hidden="true" className="w-4 shrink-0 text-right text-xs font-semibold tabular-nums text-ink-faint">{i + 1}</span>
                <span className="min-w-0 flex-1 truncate" title={`${deptName(p.department_code)} › ${p.label}`}>
                  <span className="font-medium text-ink">{p.label}</span> <span className="text-xs text-ink-faint">{deptName(p.department_code)}</span>
                </span>
                <span className="flex shrink-0 items-center gap-1.5 tabular-nums">
                  {isRising(p) && (
                    <span className="inline-flex items-center gap-0.5 rounded-full bg-vermilion px-1.5 text-[10px] font-bold uppercase tracking-wide text-white">
                      <TrendingUp aria-hidden="true" className="size-3" />Rising
                    </span>
                  )}
                  <span className="font-semibold">{formatNumber(p.count)}</span>
                  {change != null && <span className={cx("w-12 text-right text-xs", change > 0 ? "text-vermilion-dark" : "text-met-fg")}>{change >= 0 ? "▲" : "▼"}{Math.abs(Math.round(change * 100))}%</span>}
                </span>
              </span>
              <span aria-hidden="true" className="ml-6 mt-1 block h-1.5 overflow-hidden rounded-full bg-slate-100">
                <span className="block h-full rounded-full bg-brand-600 transition-colors group-hover:bg-brand-700" style={{ width: `${Math.max(2, (p.count / max) * 100)}%` }} />
              </span>
            </button>
          </li>
        );
      })}
    </ol>
  );
}
