import { useEffect, useRef } from "react";
import type { Action, Language } from "../api/types";
import type { ChatMessage } from "../hooks/useConversation";
import { ui } from "../i18n/ui";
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
          <div key={m.id} className="flex justify-end">
            <p className="max-w-[85%] whitespace-pre-line rounded-2xl rounded-br-sm bg-brand-700 px-4 py-3 text-base text-white">
              <span className="sr-only">{ui("you", lang)}: </span>
              {m.text}
            </p>
          </div>
        ) : (
          <div key={m.id} className="space-y-2" data-testid="assistant-message">
            <SafetyNotices notices={m.safety} lang={lang} live={m.live === true} />
            {m.ticket ? (
              <TicketCard ticket={m.ticket} lang={lang} onNew={onNew} />
            ) : m.summary && m.summary.length > 0 ? (
              <SummaryCard items={m.summary} question={m.question ?? null} lang={lang} reply={m.text} />
            ) : (
              m.text && (
                <p className="max-w-[92%] whitespace-pre-line rounded-2xl rounded-bl-sm bg-white px-4 py-3 text-base text-slate-900 shadow-sm ring-1 ring-slate-200">
                  <span className="sr-only">{ui("saathi", lang)}: </span>
                  <Linkified text={m.text} />
                </p>
              )
            )}
            {i === lastAssistant && (
              <div className="space-y-3">
                {speech.supported && !speech.muted && (
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={speech.onReplay}
                      className="min-h-11 rounded-lg px-3 text-sm font-semibold text-brand-900 ring-1 ring-brand-700 hover:bg-brand-50"
                    >
                      <span aria-hidden="true">🔁 </span>
                      {ui("replay", lang)}
                    </button>
                    {speech.speaking && (
                      <button
                        type="button"
                        onClick={speech.onStop}
                        className="min-h-11 rounded-lg px-3 text-sm font-semibold text-red-800 ring-1 ring-red-700 hover:bg-red-50"
                      >
                        <span aria-hidden="true">⏹ </span>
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
        <p className="text-base text-slate-700" aria-busy="true">
          {ui("thinking", lang)}
        </p>
      )}
      <div ref={endRef} />
    </div>
  );
}
