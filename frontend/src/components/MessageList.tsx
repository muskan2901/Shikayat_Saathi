import { useEffect, useRef } from "react";
import type { Action, Language } from "../api/types";
import type { ChatMessage } from "../hooks/useConversation";
import { ui } from "../i18n/ui";
import { BrandMark } from "../ui/kit";
import { RotateCcw, Square } from "lucide-react";
import { ActionBar } from "./ActionBar";
import { Linkified } from "./Linkified";
import { SafetyNotices } from "./SafetyNotices";
import { SummaryCard } from "./SummaryCard";
import { TicketCard } from "./TicketCard";

type Props = {
  messages: ChatMessage[];
  lang: Language;
  actions: Action[];
  busy: boolean;
  onAction: (a: Action) => void;
  onNew: () => void;
  speech: { supported: boolean; speaking: boolean; muted: boolean; onReplay: () => void; onStop: () => void };
};

export function MessageList({ messages, lang, actions, busy, onAction, onNew, speech }: Props) {
  const endRef = useRef<HTMLDivElement>(null);
  const lastAssistant = messages.findLastIndex((m) => m.role === "assistant");

  // Scroll the whole page to the end: the sticky composer then sits below the last message
  // instead of covering it (scrolling an element "into view" would put it behind the composer).
  useEffect(() => {
    if (!endRef.current) return;
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    window.scrollTo?.({ top: document.documentElement.scrollHeight, behavior: reduce ? "auto" : "smooth" });
  }, [messages.length, busy]);

  return (
    <div role="log" aria-live="polite" aria-relevant="additions" aria-label="Conversation" className="space-y-4">
      {messages.map((m, i) =>
        m.role === "citizen" ? (
          <div key={m.id} className="flex animate-rise-in justify-end">
            <p className="max-w-[85%] whitespace-pre-line rounded-3xl rounded-br-md bg-brand-700 px-4 py-3 text-base leading-relaxed text-white shadow-[0_1px_2px_rgb(14_26_46/0.2)]">
              <span className="sr-only">{ui("you", lang)}: </span>
              {m.text}
            </p>
          </div>
        ) : (
          <div key={m.id} className="animate-rise-in space-y-3" data-testid="assistant-message">
            <SafetyNotices notices={m.safety} lang={lang} live={m.live === true} />
            {m.ticket ? (
              <TicketCard ticket={m.ticket} lang={lang} onNew={onNew} />
            ) : m.summary && m.summary.length > 0 ? (
              <SummaryCard items={m.summary} question={m.question ?? null} lang={lang} reply={m.text} />
            ) : (
              m.text && (
                <div className="flex items-end gap-2">
                  <BrandMark className="mb-0.5 size-7 shrink-0" />
                  <p className="max-w-[88%] whitespace-pre-line rounded-3xl rounded-bl-md bg-white px-4 py-3 text-base leading-relaxed text-ink shadow-card ring-1 ring-line">
                    <span className="sr-only">{ui("saathi", lang)}: </span>
                    <Linkified text={m.text} />
                  </p>
                </div>
              )
            )}
            {i === lastAssistant && (
              <div className="space-y-3">
                {speech.supported && !speech.muted && (
                  <div className="flex gap-2 pl-9">
                    <button
                      type="button"
                      onClick={speech.onReplay}
                      className="inline-flex min-h-11 items-center gap-1.5 rounded-full bg-white px-3.5 text-sm font-semibold text-brand-800 shadow-card ring-1 ring-inset ring-brand-200 hover:bg-brand-50"
                    >
                      <RotateCcw aria-hidden="true" className="size-4" />
                      {ui("replay", lang)}
                    </button>
                    {speech.speaking && (
                      <button
                        type="button"
                        onClick={speech.onStop}
                        className="inline-flex min-h-11 items-center gap-1.5 rounded-full bg-white px-3.5 text-sm font-semibold text-vermilion shadow-card ring-1 ring-inset ring-red-200 hover:bg-danger-bg"
                      >
                        <Square aria-hidden="true" className="size-3.5 fill-current" />
                        {ui("stop", lang)}
                      </button>
                    )}
                  </div>
                )}
                {!m.ticket && <ActionBar actions={actions} disabled={busy} onAction={onAction} />}
              </div>
            )}
          </div>
        ),
      )}
      {busy && (
        <div className="flex items-end gap-2" aria-busy="true">
          <BrandMark className="mb-0.5 size-7 shrink-0" />
          <p className="inline-flex items-center gap-2 rounded-3xl rounded-bl-md bg-white px-4 py-3 text-[15px] text-ink-soft shadow-card ring-1 ring-line">
            <span aria-hidden="true" className="flex gap-1">{[0, 1, 2].map((i) => <span key={i} className="size-1.5 animate-dots rounded-full bg-brand-500" style={{ animationDelay: `${i * 160}ms` }} />)}</span>
            {ui("thinking", lang)}
          </p>
        </div>
      )}
      <div ref={endRef} />
    </div>
  );
}
