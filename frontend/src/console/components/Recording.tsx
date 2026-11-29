// Call recording + transcript as a conversation (03 §5.2 item 4): citizen on the left, Saathi on the right,
// grouped turns, key moments (read-back, ticket filed) marked, slim player on top when there is audio.
import { Check, ClipboardCheck, Copy, FileCheck2, Pause, Play } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { TranscriptTurn } from "../api/types";
import { formatClock } from "../lib/format";
import { useI18n, type MsgKey } from "../lib/i18n";
import { Avatar, BrandMark, cx, field } from "../../ui/kit";

const SPEAKER: Record<string, MsgKey> = { citizen: "rec.citizen", agent: "rec.saathi", officer: "rec.officer" };
const PREVIEW = 6;

/** "No audio · web chat" etc.: a one-line note for the card header. */
export function recordingNote(o: { url?: string | null; available?: boolean; source?: string | null }): MsgKey | null {
  if (o.url) return null;
  if (o.available) return "rec.audioServer";
  return o.source === "web" ? "rec.noAudioWeb" : "rec.noAudio";
}

const READBACK = /(सही है\?|पढ़कर|पुष्टि|confirm|read (it )?back|sahi hai\?|theek hai\?)/i;
const CONFIRMED = /^(हाँ|हां|haan|ha+n?|yes|ji|जी)[\s,।.!]*((सही|sahi|correct|theek)[^?]*)?[।.!]?$/i;

type Moment = { kind: "readback" | "confirmed" | "ticket"; code?: string };

function momentOf(x: TranscriptTurn, ticketSuffix: string | null, prev?: TranscriptTurn): Moment | null {
  const text = x.text ?? "";
  if (x.speaker !== "citizen" && ticketSuffix && text.toUpperCase().includes(ticketSuffix)) return { kind: "ticket", code: ticketSuffix };
  if (x.speaker !== "citizen" && READBACK.test(text)) return { kind: "readback" };
  if (x.speaker === "citizen" && prev && prev.speaker !== "citizen" && READBACK.test(prev.text ?? "") && CONFIRMED.test(text.trim())) return { kind: "confirmed" };
  return null;
}

type Props = {
  url?: string | null;
  transcript?: TranscriptTurn[] | null;
  available?: boolean;
  citizenName?: string | null;
  ticketId?: string;
};

export function Recording({ url, transcript, citizenName, ticketId }: Props) {
  const { t, lang } = useI18n();
  const audio = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [rate, setRate] = useState(1);
  const [english, setEnglish] = useState<Record<number, boolean>>({});
  const [loadError, setLoadError] = useState(false);
  const [all, setAll] = useState(false);
  const [copied, setCopied] = useState<"ok" | "fail" | null>(null);

  useEffect(() => {
    if (audio.current) audio.current.playbackRate = rate;
  }, [rate]);
  useEffect(() => {
    if (!copied) return;
    const timer = window.setTimeout(() => setCopied(null), 2500);
    return () => window.clearTimeout(timer);
  }, [copied]);

  const turns = transcript ?? [];
  const timed = turns.some((x) => x.t != null);
  let current = -1;
  if (timed && url) turns.forEach((x, i) => { if (x.t != null && x.t <= time) current = i; });
  const suffix = ticketId ? ticketId.slice(-6).toUpperCase() : null;

  const seek = (s: number) => {
    const a = audio.current;
    if (!a) return;
    a.currentTime = Math.max(0, Math.min(s, a.duration || s));
    if (a.paused) a.play().catch((e: unknown) => { console.warn("Recording couldn't play", e); setLoadError(true); });
  };
  const toggle = () => {
    const a = audio.current;
    if (!a) return;
    if (a.paused) a.play().catch((e: unknown) => { console.warn("Recording couldn't play", e); setLoadError(true); });
    else a.pause();
  };
  const name = (sp: string) => (sp === "citizen" && citizenName ? citizenName : SPEAKER[sp] ? t(SPEAKER[sp]) : sp);
  const copy = async () => {
    const text = turns.map((x) => `${name(x.speaker)}${x.t != null ? ` [${formatClock(x.t)}]` : ""}: ${x.text}`).join("\n");
    try {
      await navigator.clipboard.writeText(text);
      setCopied("ok");
    } catch (e) {
      console.warn("Copying the transcript failed", e);
      setCopied("fail");
    }
  };

  // Group consecutive turns by speaker; keep each turn's index for seeking and highlighting.
  const shown = all ? turns : turns.slice(0, PREVIEW);
  const groups: { speaker: string; items: { x: TranscriptTurn; i: number }[] }[] = [];
  shown.forEach((x, i) => {
    const g = groups[groups.length - 1];
    if (g && g.speaker === x.speaker) g.items.push({ x, i });
    else groups.push({ speaker: x.speaker, items: [{ x, i }] });
  });

  return (
    <div className="space-y-4">
      {url && (
        <div className="flex items-center gap-3 rounded-full bg-canvas py-1.5 pl-1.5 pr-3 ring-1 ring-inset ring-line">
          <audio
            ref={audio}
            src={url}
            preload="metadata"
            onPlay={() => setPlaying(true)}
            onPause={() => setPlaying(false)}
            onTimeUpdate={(e) => setTime(e.currentTarget.currentTime)}
            onLoadedMetadata={(e) => setDuration(e.currentTarget.duration)}
            onError={() => setLoadError(true)}
          >
            <track kind="captions" />
          </audio>
          <button type="button" onClick={toggle} className="grid size-10 shrink-0 place-items-center rounded-full bg-brand-700 text-white shadow-card hover:bg-brand-800 max-sm:size-11" aria-label={playing ? t("rec.pause") : t("rec.play")}>
            {playing ? <Pause aria-hidden="true" className="size-[18px]" /> : <Play aria-hidden="true" className="size-[18px] translate-x-px" />}
          </button>
          <input type="range" min={0} max={duration || 0} step={0.1} value={time} onChange={(e) => seek(Number(e.target.value))} aria-label={t("rec.position")} className="h-1.5 min-w-0 flex-1 accent-brand-700" />
          <span className="shrink-0 text-xs font-medium tabular-nums text-ink-soft">{formatClock(time)} / {formatClock(duration || 0)}</span>
          <label className="sr-only" htmlFor="rate">{t("rec.speed")}</label>
          <select id="rate" value={rate} onChange={(e) => setRate(Number(e.target.value))} className={`${field.select} !min-h-8 shrink-0 !rounded-full !py-0 !pl-2.5 !pr-7 text-xs max-sm:!min-h-11`}>
            {[1, 1.25, 1.5, 2].map((r) => <option key={r} value={r}>{r}×</option>)}
          </select>
        </div>
      )}
      {loadError && <p role="alert" className={field.error}>{t("rec.loadError")}</p>}

      {turns.length === 0 ? (
        <p className="text-sm text-ink-soft">{t("rec.noTranscript")}</p>
      ) : (
        <>
          <ol role="log" aria-label={t("rec.transcript")} className="space-y-5">
            {groups.map((g, gi) => {
              const citizen = g.speaker === "citizen";
              return (
                <li key={gi} className={cx("flex items-end gap-2.5", citizen ? "flex-row" : "flex-row-reverse")}>
                  <span className="mb-5 shrink-0">
                    {citizen ? <Avatar name={citizenName || (lang === "hi" ? "नागरिक" : "Citizen")} size="sm" className="!from-slate-400 !to-slate-600" /> : g.speaker === "agent" ? <BrandMark className="size-7" /> : <Avatar name={t("rec.officer")} size="sm" />}
                  </span>
                  <div className={cx("flex min-w-0 max-w-[85%] flex-col gap-1 sm:max-w-[75%]", citizen ? "items-start" : "items-end")}>
                    <p className={cx("flex items-center gap-1.5 px-1 text-xs text-ink-faint", !citizen && "flex-row-reverse")}>
                      <span className="font-semibold text-ink-soft">{name(g.speaker)}</span>
                      {g.items[0].x.t != null && <span className="tabular-nums">+{formatClock(g.items[0].x.t)}</span>}
                    </p>
                    {g.items.map(({ x, i }, k) => {
                      const m = momentOf(x, suffix, turns[i - 1]);
                      const isNow = i === current;
                      const first = k === 0;
                      const last = k === g.items.length - 1;
                      const showEn = english[i] && x.text_en;
                      const body = (
                        <>
                          <span className="sr-only">{name(g.speaker)}: </span>
                          <span lang={showEn ? "en" : undefined}>{showEn ? x.text_en : x.text}</span>
                        </>
                      );
                      const bubble = cx(
                        "whitespace-pre-line break-words px-3.5 py-2 text-[15px] leading-[1.6] text-ink transition-shadow rounded-2xl",
                        citizen ? "bg-white ring-1 ring-inset ring-line-strong/70" : "bg-brand-50 ring-1 ring-inset ring-brand-100",
                        citizen ? (last ? "rounded-bl-md" : "") : last ? "rounded-br-md" : "",
                        citizen ? (!first ? "rounded-tl-md" : "") : !first ? "rounded-tr-md" : "",
                        isNow && "ring-2 ring-brand-500",
                        m?.kind === "ticket" && "!bg-met-bg !ring-met-border/70",
                      );
                      return (
                        <div key={i} className={cx("flex flex-col gap-1", citizen ? "items-start" : "items-end")} aria-current={isNow ? "true" : undefined}>
                          {timed && x.t != null && url ? (
                            <button type="button" className={cx(bubble, "text-left hover:ring-brand-300")} onClick={() => seek(x.t ?? 0)} title={t("rec.seek")}>
                              {body}
                            </button>
                          ) : (
                            <p className={bubble}>{body}</p>
                          )}
                          {(m || x.text_en) && (
                            <span className={cx("flex flex-wrap items-center gap-2 px-1", !citizen && "flex-row-reverse")}>
                              {m?.kind === "ticket" && (
                                <span className="inline-flex items-center gap-1 rounded-full bg-met-bg px-2 py-0.5 text-[11px] font-semibold text-met-fg ring-1 ring-inset ring-met-border/60">
                                  <FileCheck2 aria-hidden="true" className="size-3.5" />
                                  {t("rec.ticketFiled")} · <span className="font-ticket">{m.code}</span>
                                </span>
                              )}
                              {m?.kind === "readback" && (
                                <span className="inline-flex items-center gap-1 rounded-full bg-accent-50 px-2 py-0.5 text-[11px] font-semibold text-accent-800 ring-1 ring-inset ring-accent-200">
                                  <ClipboardCheck aria-hidden="true" className="size-3.5" />
                                  {t("rec.readback")}
                                </span>
                              )}
                              {m?.kind === "confirmed" && (
                                <span className="inline-flex items-center gap-1 rounded-full bg-met-bg px-2 py-0.5 text-[11px] font-semibold text-met-fg ring-1 ring-inset ring-met-border/60">
                                  <Check aria-hidden="true" className="size-3.5" />
                                  {t("rec.confirmed")}
                                </span>
                              )}
                              {x.text_en && (
                                <button type="button" aria-pressed={!!english[i]} onClick={() => setEnglish((s) => ({ ...s, [i]: !s[i] }))} className="min-h-7 rounded-md px-1 text-[11px] font-semibold text-brand-700 underline-offset-2 hover:underline max-sm:min-h-11">
                                  {english[i] ? t("rec.original") : t("rec.english")}
                                </button>
                              )}
                            </span>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </li>
              );
            })}
          </ol>
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
            {turns.length > PREVIEW ? (
              <button type="button" aria-expanded={all} onClick={() => setAll((v) => !v)} className="min-h-9 rounded-lg px-2 text-sm font-semibold text-brand-700 hover:bg-brand-50 max-sm:min-h-11">
                {all ? t("rec.showLess") : t("rec.showAll", { n: turns.length })}
              </button>
            ) : (
              <span />
            )}
            <button type="button" onClick={() => void copy()} className="inline-flex min-h-9 items-center gap-1.5 rounded-lg px-2 text-sm font-semibold text-ink-soft hover:bg-slate-100 hover:text-ink max-sm:min-h-11">
              {copied === "ok" ? <Check aria-hidden="true" className="size-4 text-met-fg" /> : <Copy aria-hidden="true" className="size-4" />}
              {copied === "ok" ? t("rec.copied") : t("rec.copy")}
            </button>
            {copied === "fail" && <p role="alert" className={`${field.error} w-full`}>{t("rec.copyFailed")}</p>}
            <span role="status" className="sr-only">{copied === "ok" ? t("rec.copied") : ""}</span>
          </div>
        </>
      )}
    </div>
  );
}
