// Language-aware display names for rows coming from the API (Hindi names when the API sends them).
import type { ComplaintRow } from "../api/types";

/** "बिजली विभाग (DISCOM)" → "बिजली विभाग": drop a Latin-only aside from a Hindi name. */
export const cleanHi = (s: string | null | undefined) => (s ? s.replace(/\s*\([A-Za-z0-9 .&/-]+\)\s*$/, "").trim() || s : s);

type Lang = "en" | "hi";

export function placeName(r: Pick<ComplaintRow, "area_name" | "area_name_hi" | "district_name" | "district_name_hi" | "state_name" | "state_name_hi">, key: "area" | "district" | "state", lang: Lang): string | null {
  const en = r[`${key}_name`];
  const hi = r[`${key}_name_hi`];
  return (lang === "hi" && hi) || en || null;
}

/** "Vijay Nagar, Indore" in the UI language. */
export function placeLine(r: ComplaintRow, lang: Lang, parts: ("area" | "district" | "state")[] = ["area", "district"]): string {
  const xs = parts.map((k) => placeName(r, k, lang)).filter(Boolean) as string[];
  if (!xs.length && r.location_text) return r.location_text;
  return xs.join(", ");
}

export function subcategoryName(r: Pick<ComplaintRow, "subcategory" | "subcategory_name" | "subcategory_name_hi">, lang: Lang): string {
  return (lang === "hi" && r.subcategory_name_hi) || r.subcategory_name || (r.subcategory ?? "").replace(/_/g, " ");
}

/** Card title: in Hindi the problem type (Hindi label); in English the English summary. */
export function rowTitle(r: ComplaintRow, lang: Lang): string {
  if (lang === "hi") return r.subcategory_name_hi || r.description || r.summary_en || "—";
  return r.summary_en || r.description || "—";
}

const TICKET = /\b(?:SIM-SS-\d{8}-\d{4}|SS-[A-Z]{2,3}-\d{6}-[A-Z0-9]{6})\b/i;

/**
 * Normalise what someone typed or pasted into search:
 * a full ticket id anywhere in the text (e.g. a pasted SMS) → that id; the spoken form "H B M Z C 9" → "HBMZC9".
 */
export function normalizeQuery(raw: string): string {
  const s = raw.trim().replace(/\s+/g, " ");
  if (!s) return "";
  const m = s.match(TICKET);
  if (m) return m[0].toUpperCase();
  const spaced = s.replace(/[-–]/g, " ");
  if (/^([A-Z0-9] ){3,7}[A-Z0-9]$/i.test(spaced)) return spaced.replace(/ /g, "").toUpperCase();
  return s;
}

export const isFullTicket = (q: string) => TICKET.test(q) && q.toUpperCase() === q.match(TICKET)?.[0].toUpperCase();
/** A ticket suffix like "HBMZC9" (letters and digits, 4–8 chars, at least one digit). */
export const isTicketSuffix = (q: string) => /^[A-Z0-9]{4,8}$/i.test(q) && /\d/.test(q) && /[A-Z]/i.test(q);
