import { Fragment } from "react";

// Helplines the assistant mentions. Turning them into tel: links lets a citizen call in one tap.
const HELPLINES = ["112", "1930", "1915"];
const TOKEN = new RegExp(`(https?:\\/\\/[^\\s]+[^\\s.,;:!?)])|(?<![\\d₹,])(${HELPLINES.join("|")})(?![\\d,])`, "g");

const linkClass =
  "font-semibold text-brand-800 underline underline-offset-2 hover:text-brand-900 rounded-sm break-words";

/** Helpline numbers and URLs mentioned in a text, in order, without duplicates. */
export function findContacts(text: string): { numbers: string[]; urls: string[] } {
  const numbers: string[] = [];
  const urls: string[] = [];
  for (const m of text.matchAll(TOKEN)) {
    if (m[1] && !urls.includes(m[1])) urls.push(m[1]);
    if (m[2] && !numbers.includes(m[2])) numbers.push(m[2]);
  }
  return { numbers, urls };
}

/** Text with URLs and helpline numbers as links. Line breaks are preserved by the parent's CSS. */
export function Linkified({ text }: { text: string }) {
  const parts: React.ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(TOKEN)) {
    const i = m.index ?? 0;
    if (i > last) parts.push(text.slice(last, i));
    if (m[1]) {
      parts.push(
        <a key={i} href={m[1]} target="_blank" rel="noopener noreferrer" className={linkClass}>
          {m[1].replace(/^https?:\/\//, "").replace(/\/$/, "")}
        </a>,
      );
    } else {
      parts.push(
        <a key={i} href={`tel:${m[2]}`} className={linkClass}>
          {m[2]}
        </a>,
      );
    }
    last = i + m[0].length;
  }
  if (last < text.length) parts.push(text.slice(last));
  return <>{parts.map((p, i) => <Fragment key={i}>{p}</Fragment>)}</>;
}
