// Masked "Call citizen" (03 §5.4, 02 §5.3): the officer's phone rings first, then the citizen is bridged in.
// Neither side sees the other's number; the console only ever shows masked digits.
import { useCallback, useEffect, useRef, useState } from "react";
import type { BridgeStatus, CallBlock, CallBridge, CallInfo } from "../api/types";
import { useConsole } from "../context";
import { formatClock, formatDateTime, formatDuration, formatTime, maskPhone } from "../lib/format";
import { type MsgKey, useI18n } from "../lib/i18n";
import { callWindowState, nextWindowStart, retryAt } from "../lib/sla";
import { btn, errorText } from "../ui/primitives";
import { button } from "../../ui/kit";
import { CalendarClock, CircleCheck, Phone, PhoneCall, PhoneMissed, PhoneOff, Smartphone, TriangleAlert } from "lucide-react";

const sec = button({ variant: "secondary", size: "sm" });

export type CallPhase = "idle" | "starting" | "ringing_you" | "connecting" | "in_call" | "ended" | "no_answer" | "you_missed" | "failed";

export function phaseOf(s: BridgeStatus): CallPhase {
  switch (s) {
    case "requested":
    case "dialing_officer":
      return "ringing_you";
    case "dialing_citizen":
      return "connecting";
    case "connected":
      return "in_call";
    case "completed":
      return "ended";
    case "citizen_no_answer":
      return "no_answer";
    case "officer_no_answer":
      return "you_missed";
    case "cancelled":
      return "idle";
    default:
      return "failed";
  }
}

const BLOCK_KEY: Record<CallBlock, MsgKey> = {
  outside_hours: "call.outside",
  opted_out: "call.optedOut",
  limit_reached: "call.limit",
  no_officer_phone: "call.noPhone",
  closed_too_long: "call.closedLong",
  not_assigned: "call.notAssigned",
  active_call: "call.active",
  disabled: "call.disabled",
};

/** Why calling is unavailable right now, or null. The client also enforces the 09:00–20:00 IST window. */
export function callBlock(call: CallInfo, now: Date): CallBlock | null {
  if (call.blocked_reason) return call.blocked_reason;
  const w = callWindowState(now, { start: call.window_start ?? "09:00", end: call.window_end ?? "20:00" });
  if (!w.open) return "outside_hours";
  if (!call.can_call) return "disabled";
  return null;
}

type Props = {
  ticket: string;
  citizenName?: string | null;
  call: CallInfo;
  facts?: { problem?: string | null; landmark?: string | null; lastNote?: string | null };
  now: Date;
  pollMs?: number;
  onChanged?: () => void;
  onAddNote?: () => void;
  onResolve?: () => void;
  size?: "large" | "compact";
  className?: string;
  /** The page already shows the "outside call hours" notice once, so don't repeat it on every card. */
  hideHoursNote?: boolean;
};

export function CallCitizen({ ticket, citizenName, call, facts, now, pollMs = 2000, onChanged, onAddNote, onResolve, size = "large", className = "space-y-2", hideHoursNote = false }: Props) {
  const { api } = useConsole();
  const { t, lang } = useI18n();
  const [phase, setPhase] = useState<CallPhase>("idle");
  const [bridge, setBridge] = useState<CallBridge | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [scheduled, setScheduled] = useState<string | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const timer = useRef<number | null>(null);
  const name = citizenName || (lang === "hi" ? "नागरिक" : "the citizen");

  const block = callBlock(call, now);
  const blockMsg = (b: CallBlock) => {
    if (b === "outside_hours") {
      const w = callWindowState(now, { start: call.window_start ?? "09:00", end: call.window_end ?? "20:00" });
      const next = w.nextOpens === "today" ? (lang === "hi" ? "आज 9:00" : "9:00 today") : lang === "hi" ? "कल 9:00" : "9:00 tomorrow";
      return `${t("call.outside", { next })} (${w.nowText})`;
    }
    if (b === "limit_reached") return t("call.limit", { n: call.calls_today ?? call.max_calls_per_day ?? 3 });
    const known = t(BLOCK_KEY[b]);
    return call.blocked_message && lang === "en" ? call.blocked_message : known;
  };

  const stopPolling = () => {
    if (timer.current) window.clearTimeout(timer.current);
    timer.current = null;
  };
  useEffect(() => stopPolling, []);

  const poll = useCallback(
    (id: string) => {
      timer.current = window.setTimeout(async () => {
        try {
          const b = await api.callBridge(id, ticket);
          setBridge(b);
          const p = phaseOf(b.status);
          setPhase(p);
          if (["ringing_you", "connecting", "in_call"].includes(p)) poll(id);
          else onChanged?.();
        } catch (e) {
          // Keep the officer informed but keep trying: the call itself is not affected by a missed status check.
          console.warn(`Call status check failed for bridge ${id}; retrying`, e);
          setError(errorText(e));
          poll(id);
        }
      }, pollMs);
    },
    [api, pollMs, onChanged, ticket],
  );

  useEffect(() => {
    if (phase !== "in_call") return;
    const start = bridge?.connected_at ? new Date(bridge.connected_at).getTime() : Date.now();
    const tick = () => setElapsed(Math.max(0, (Date.now() - start) / 1000));
    tick();
    const i = window.setInterval(tick, 1000);
    return () => window.clearInterval(i);
  }, [phase, bridge?.connected_at]);

  const start = async () => {
    setError(null);
    setScheduled(null);
    setPhase("starting");
    try {
      const b = await api.callCitizen(ticket);
      setBridge(b);
      const p = phaseOf(b.status);
      setPhase(p);
      if (["ringing_you", "connecting", "in_call"].includes(p)) poll(b.call_bridge_id);
    } catch (e) {
      setPhase("failed");
      setError(errorText(e));
    }
  };

  const cancel = async () => {
    stopPolling();
    if (bridge && api.capabilities.cancelCall) {
      try {
        await api.cancelCall(bridge.call_bridge_id);
      } catch (e) {
        setError(errorText(e));
        return;
      }
    }
    setPhase("idle");
    setBridge(null);
  };

  const schedule = async (at: string) => {
    setError(null);
    try {
      const r = await api.scheduleCall(ticket, at);
      setScheduled(r.scheduled_at ?? at);
      setPhase("idle");
      onChanged?.();
    } catch (e) {
      setError(errorText(e));
    }
  };

  const askSaathi = async () => {
    setError(null);
    try {
      await api.askSaathiToCall(ticket);
      setScheduled(null);
      setPhase("idle");
      onChanged?.();
    } catch (e) {
      setError(errorText(e));
    }
  };

  const triesToday = bridge?.calls_today ?? call.calls_today;
  const maxTries = bridge?.max_calls_per_day ?? call.max_calls_per_day ?? 3;
  const officerPhone = maskPhone(call.officer_phone_last4);
  const big = size === "large";

  const panelOpen = phase !== "idle";

  const note = big ? "" : "col-span-2 order-last";
  return (
    <div className={className}>
      <button
        type="button"
        onClick={() => void start()}
        disabled={!!block || panelOpen}
        aria-describedby={block ? `call-block-${ticket}` : undefined}
        className={`group flex w-full items-center gap-3 font-semibold text-white shadow-[0_1px_2px_rgb(14_26_46/0.2)] transition-[background-color,transform] active:scale-[0.99] disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-600 disabled:shadow-none ${big ? "min-h-16 rounded-xl bg-met-fg px-4 text-lg hover:bg-[#08483a]" : "min-h-12 justify-center rounded-xl bg-met-fg px-4 text-base hover:bg-[#08483a]"}`}
      >
        <span aria-hidden="true" className={`grid shrink-0 place-items-center rounded-full ${big ? "size-10 bg-white/15 group-disabled:bg-slate-300/60" : ""}`}>
          <Phone className={big ? "size-5" : "size-[18px]"} />
        </span>
        <span className="flex flex-col items-start leading-tight">
          {t("call.button")}
          {big && !block && <span className="text-xs font-normal text-white/85">{t("call.sub")}</span>}
        </span>
      </button>
      {block && !(hideHoursNote && block === "outside_hours") && (
        <div id={`call-block-${ticket}`} className={`${note} space-y-2 rounded-lg bg-canvas p-2.5 text-[13px] text-ink-soft ring-1 ring-inset ring-line`} data-testid="call-block">
          <p>{blockMsg(block)}</p>
          {block === "outside_hours" && api.capabilities.scheduleCall && (
            <button type="button" className={sec} onClick={() => void schedule(nextWindowStart(now))}>
              <CalendarClock aria-hidden="true" className="size-4" />{t("call.scheduleFor9")}
            </button>
          )}
        </div>
      )}
      {!block && big && call.last_call && (
        <p className="text-[13px] text-ink-soft">{t("call.last", { outcome: call.last_call.outcome, time: formatTime(call.last_call.at) })}</p>
      )}
      {call.unreachable && <p className={`${note} flex items-center gap-1.5 text-sm font-semibold text-vermilion`}><TriangleAlert aria-hidden="true" className="size-4" />{t("call.unreachable")}</p>}
      {scheduled && (
        <p role="status" className={`${note} flex items-center gap-1.5 text-sm font-semibold text-met-fg`}>
          <CircleCheck aria-hidden="true" className="size-4" />{t("call.scheduled", { time: formatDateTime(scheduled) })}
        </p>
      )}

      {panelOpen && (
        <div
          role="dialog"
          aria-label={t("call.button")}
          aria-live="polite"
          className="fixed inset-x-0 bottom-0 z-50 animate-sheet-in space-y-3 rounded-t-sheet bg-white p-5 pb-[max(1.25rem,env(safe-area-inset-bottom))] text-ink shadow-pop ring-1 ring-line md:inset-x-auto md:bottom-6 md:right-6 md:w-[24rem] md:rounded-sheet"
          data-phase={phase}
        >
          {phase === "starting" && <p className="flex items-center gap-2 font-semibold"><Smartphone aria-hidden="true" className="size-5 text-brand-700 motion-safe:animate-pulse" />…</p>}
          {phase === "ringing_you" && (
            <>
              <p className="flex items-start gap-3 text-lg font-bold"><span aria-hidden="true" className="grid size-10 shrink-0 place-items-center rounded-full bg-brand-50 text-brand-700"><Smartphone className="size-5 motion-safe:animate-pulse" /></span>{t("call.ringing", { phone: officerPhone })}</p>
              <p className="text-sm text-ink-soft">{t("call.callerId")}</p>
              <button type="button" className={sec} onClick={() => void cancel()}>{api.capabilities.cancelCall ? t("action.cancel") : t("action.close")}</button>
            </>
          )}
          {phase === "connecting" && (
            <>
              <p className="flex items-center gap-3 text-lg font-bold"><span aria-hidden="true" className="grid size-10 shrink-0 place-items-center rounded-full bg-met-bg text-met-fg"><PhoneCall className="size-5" /></span>{t("call.connecting", { name })}</p>
              <p aria-hidden="true" className="flex gap-1.5 pl-1">{[0, 1, 2].map((i) => <span key={i} className="size-2 animate-dots rounded-full bg-brand-600" style={{ animationDelay: `${i * 160}ms` }} />)}</p>
              <p className="text-sm text-ink-soft">{t("call.hidden")}</p>
              <button type="button" className={sec} onClick={() => void cancel()}>{api.capabilities.cancelCall ? t("action.cancel") : t("action.close")}</button>
            </>
          )}
          {phase === "in_call" && (
            <>
              <p className="flex items-center gap-2 text-lg font-bold"><span aria-hidden="true" className="relative flex size-2.5"><span className="absolute inline-flex size-full rounded-full bg-vermilion opacity-60 motion-safe:animate-ping" /><span className="relative inline-flex size-2.5 rounded-full bg-vermilion" /></span>{t("call.inCall")} · <span className="tabular-nums">{formatClock(elapsed)}</span></p>
              <div className="space-y-1 rounded-xl bg-canvas p-3 text-sm ring-1 ring-inset ring-line">
                <p className="font-semibold">{name}</p>
                {facts?.problem && <p>{facts.problem}</p>}
                {facts?.landmark && <p>📍 {facts.landmark}</p>}
                {facts?.lastNote && <p className="text-ink-soft">Last note: {facts.lastNote}</p>}
              </div>
              <p className="text-sm text-ink-soft">{t("call.hangup")}</p>
              {onAddNote && <button type="button" className={sec} onClick={onAddNote}>{t("call.addNote")}</button>}
            </>
          )}
          {phase === "ended" && (
            <>
              <p className="flex items-center gap-2 text-lg font-bold text-met-fg"><CircleCheck aria-hidden="true" className="size-5" />{t("call.ended", { duration: formatDuration(bridge?.duration_s) })}</p>
              <div className="flex flex-wrap gap-2">
                {onAddNote && <button type="button" className={sec} onClick={() => { setPhase("idle"); onAddNote(); }}>{t("call.addNote")}</button>}
                {onResolve && <button type="button" className={sec} onClick={() => { setPhase("idle"); onResolve(); }}>{t("call.markResolved")}</button>}
                <button type="button" className={btn.link} onClick={() => setPhase("idle")}>{t("action.close")}</button>
              </div>
            </>
          )}
          {phase === "no_answer" && (
            <>
              <p className="flex items-center gap-2 text-lg font-bold"><PhoneMissed aria-hidden="true" className="size-5 text-vermilion" />{t("call.noAnswer", { name })}</p>
              {api.capabilities.scheduleCall && (
                <>
                  <p className="text-sm font-semibold">{t("call.scheduleRetry")}:</p>
                  <div className="flex flex-wrap gap-2">
                    <button type="button" className={sec} onClick={() => void schedule(retryAt("in1h", new Date()))}>{t("call.in1h")}</button>
                    <button type="button" className={sec} onClick={() => void schedule(retryAt("evening", new Date()))}>{t("call.evening")}</button>
                    <button type="button" className={sec} onClick={() => void schedule(retryAt("tomorrow", new Date()))}>{t("call.tomorrow")}</button>
                  </div>
                </>
              )}
              {api.capabilities.askSaathi && <button type="button" className={btn.link} onClick={() => void askSaathi()}>{t("call.askSaathi")}</button>}
              {!api.capabilities.scheduleCall && <button type="button" className={btn.primary} onClick={() => void start()}>{t("call.tryAgain")}</button>}
              {triesToday != null && <p className="text-sm text-ink-soft">{t("call.tries", { n: triesToday, max: maxTries })}</p>}
              <button type="button" className={`${btn.link} block`} onClick={() => setPhase("idle")}>{t("action.close")}</button>
            </>
          )}
          {phase === "you_missed" && (
            <>
              <p className="flex items-center gap-2 text-lg font-bold"><PhoneOff aria-hidden="true" className="size-5 text-vermilion" />{t("call.youMissed")}</p>
              <div className="flex gap-2">
                <button type="button" className={btn.primary} onClick={() => void start()}>{t("call.tryAgain")}</button>
                <button type="button" className={btn.link} onClick={() => setPhase("idle")}>{t("action.close")}</button>
              </div>
            </>
          )}
          {phase === "failed" && (
            <>
              <p className="font-semibold text-vermilion-dark" role="alert">
                {error ?? t("call.failed", { reason: bridge?.failure_reason ? `${bridge.failure_reason.replace(/\.?$/, ".")}` : "the calling service didn't respond." })}
              </p>
              <div className="flex gap-2">
                <button type="button" className={btn.primary} onClick={() => void start()}>{t("call.tryAgain")}</button>
                <button type="button" className={btn.link} onClick={() => { setPhase("idle"); setError(null); }}>{t("action.close")}</button>
              </div>
            </>
          )}
          {error && phase !== "failed" && <p role="alert" className="text-sm text-red-900">{error}</p>}
        </div>
      )}
    </div>
  );
}
