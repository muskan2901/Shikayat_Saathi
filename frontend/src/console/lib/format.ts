// Formatting shared by every console page. All times are shown in IST, numbers in the Indian system.

const TZ = "Asia/Kolkata";

const DAY = new Intl.DateTimeFormat("en-CA", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit" });
const PARTS = new Intl.DateTimeFormat("en-GB", {
  timeZone: TZ,
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});
const NUM = new Intl.NumberFormat("en-IN");
const NUM1 = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 1 });

/** IST calendar day as YYYY-MM-DD. */
export const istDate = (d: Date) => DAY.format(d);

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const MONTHS_HI = ["जन॰", "फ़र॰", "मार्च", "अप्रैल", "मई", "जून", "जुल॰", "अग॰", "सित॰", "अक्टू॰", "नव॰", "दिस॰"];

/** Month names follow the interface language (set by the console's I18nProvider). Digits stay Latin (03 §6). */
let dateLang: "en" | "hi" = "en";
export const setDateLanguage = (l: "en" | "hi") => {
  dateLang = l;
};
const MONTH_NUM = new Intl.DateTimeFormat("en-GB", { timeZone: TZ, month: "numeric" });

function parts(d: Date) {
  const o: Record<string, string> = {};
  for (const p of PARTS.formatToParts(d)) o[p.type] = p.value;
  // Fixed 3-letter months ("Sep", not the locale's "Sept") as in the design (03 §8).
  o.month = (dateLang === "hi" ? MONTHS_HI : MONTHS)[Number(MONTH_NUM.format(d)) - 1] ?? o.month;
  return o;
}

/** "28 Nov 2026, 10:42 IST" */
export function formatDateTime(iso: string | Date): string {
  const d = typeof iso === "string" ? new Date(iso) : iso;
  if (Number.isNaN(d.getTime())) return "—";
  const p = parts(d);
  return `${p.day} ${p.month} ${p.year}, ${p.hour}:${p.minute} IST`;
}

/** "28 Nov 2026" */
export function formatDay(iso: string | Date): string {
  const d = typeof iso === "string" ? new Date(iso.length === 10 ? `${iso}T00:00:00+05:30` : iso) : iso;
  if (Number.isNaN(d.getTime())) return "—";
  const p = parts(d);
  return `${p.day} ${p.month} ${p.year}`;
}

/** "10:42" (IST), for feeds and timelines where the day is obvious. */
export function formatTime(iso: string | Date): string {
  const d = typeof iso === "string" ? new Date(iso) : iso;
  if (Number.isNaN(d.getTime())) return "—";
  const p = parts(d);
  return `${p.hour}:${p.minute}`;
}

/** IST hour and minute of a moment. */
export function istClock(d: Date): { h: number; m: number } {
  const p = parts(d);
  return { h: Number(p.hour), m: Number(p.minute) };
}

/** Indian numbering: 1,23,456. */
export const formatNumber = (n: number | null | undefined) => (n == null || Number.isNaN(n) ? "—" : NUM.format(n));
export const formatPct = (r: number | null | undefined, digits = 0) =>
  r == null || Number.isNaN(r) ? "—" : `${(r * 100).toFixed(digits)}%`;
export const formatHoursAsDays = (h: number | null | undefined) =>
  h == null ? "—" : h < 24 ? `${NUM1.format(h)} h` : `${NUM1.format(h / 24)} days`;

/** "2 d 4 h", "5 h", "12 m". */
export function formatSpan(ms: number, lang: "en" | "hi" = "en"): string {
  const mins = Math.max(0, Math.round(ms / 60_000));
  const d = Math.floor(mins / 1440);
  const h = Math.floor((mins % 1440) / 60);
  const m = mins % 60;
  const u = lang === "hi" ? { d: " दिन", h: " घंटे", m: " मिनट" } : { d: " d", h: " h", m: " m" };
  if (d > 0) return h > 0 && d < 3 ? `${d}${u.d} ${h}${u.h}` : `${d}${u.d}`;
  if (h > 0) return `${h}${u.h}`;
  return `${m}${u.m}`;
}

/** "4 m 05 s" */
export function formatDuration(s: number | null | undefined): string {
  if (s == null) return "—";
  const m = Math.floor(s / 60);
  const sec = String(Math.round(s % 60)).padStart(2, "0");
  return m ? `${m} m ${sec} s` : `${Math.round(s)} s`;
}

/** "02:14" */
export const formatClock = (s: number) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

/**
 * The only way a phone number is ever shown: masked, from the last digits the API sends.
 * The console never receives or renders a full number (decision: no reveal, super admin included).
 */
export function maskPhone(last4: string | null | undefined): string {
  const digits = (last4 ?? "").replace(/\D/g, "").slice(-3);
  return digits.length === 3 ? `+91 ••••• ••${digits}` : "+91 ••••• •••••";
}

export const titleCase = (s: string | null | undefined) =>
  s ? s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase()) : "—";
