import { useRef, useState } from "react";
import type { Language } from "../api/types";
import { type RecognitionError, useSpeechRecognition } from "../hooks/useSpeechRecognition";
import { speechLang, ui, type UiKey } from "../i18n/ui";

const ERROR_KEY: Record<RecognitionError, UiKey> = {
  unsupported: "micUnsupported",
  "not-allowed": "micDenied",
  "no-speech": "micNoSpeech",
  "audio-capture": "micNoDevice",
  network: "micNetwork",
  other: "micError",
};

type Props = {
  lang: Language;
  busy: boolean;
  /** Returns true when the message was accepted, so the draft can be cleared. */
  onSend: (text: string) => Promise<boolean>;
  /** Called before listening starts, e.g. to stop speech playback so the mic doesn't hear it. */
  onListenStart: () => void;
};

/**
 * Voice-first input. Speech is transcribed into an editable box and is never sent automatically:
 * the citizen reviews it and presses Send.
 */
export function Composer({ lang, busy, onSend, onListenStart }: Props) {
  const [draft, setDraft] = useState("");
  const [hint, setHint] = useState<"check" | "uncertain" | null>(null);
  const boxRef = useRef<HTMLTextAreaElement>(null);

  const rec = useSpeechRecognition({
    lang: speechLang(lang),
    onFinal: ({ text, uncertain }) => {
      setDraft((d) => (d.trim() ? `${d.trim()} ${text}` : text));
      setHint(uncertain ? "uncertain" : "check");
      boxRef.current?.focus();
    },
  });

  const listening = rec.status === "listening";
  const processing = rec.status === "processing";

  const toggleMic = () => {
    if (listening || processing) {
      rec.stop();
      return;
    }
    onListenStart();
    rec.start();
  };

  const submit = async () => {
    if (!draft.trim() || busy) return;
    if (await onSend(draft)) {
      setDraft("");
      setHint(null);
    }
  };

  const micLabel = !rec.supported ? ui("micUnsupported", lang) : listening ? ui("listening", lang) : processing ? ui("processing", lang) : ui("tapToSpeak", lang);

  return (
    <div className="space-y-3">
      <div className="flex flex-col items-center gap-2">
        <button
          type="button"
          onClick={toggleMic}
          disabled={!rec.supported || busy}
          aria-pressed={listening}
          aria-label={micLabel}
          aria-describedby="mic-status"
          className={`relative grid h-20 w-20 place-items-center rounded-full text-white shadow-lg transition-colors focus-visible:outline-offset-4 disabled:cursor-not-allowed disabled:bg-slate-400 ${
            listening ? "bg-red-700 hover:bg-red-800" : "bg-brand-700 hover:bg-brand-800"
          }`}
        >
          {listening && (
            <span aria-hidden="true" className="absolute inset-0 rounded-full bg-red-500/40 motion-safe:animate-ping" />
          )}
          <svg aria-hidden="true" viewBox="0 0 24 24" className="relative h-10 w-10" fill="currentColor">
            {listening ? (
              <rect x="7" y="7" width="10" height="10" rx="2" />
            ) : (
              <path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3Zm-7 9a1 1 0 0 1 2 0 5 5 0 0 0 10 0 1 1 0 0 1 2 0 7 7 0 0 1-6 6.92V21h3a1 1 0 0 1 0 2H8a1 1 0 0 1 0-2h3v-2.08A7 7 0 0 1 5 12Z" />
            )}
          </svg>
        </button>
        <p id="mic-status" role="status" aria-live="polite" className="min-h-6 text-center text-base font-medium text-slate-800">
          {rec.supported && rec.error ? "" : rec.supported ? micLabel : ""}
        </p>
        {rec.error && (
          // "Unsupported" is a standing fact, not an event, so it isn't announced as an alert.
          <p
            role={rec.error === "unsupported" ? "note" : "alert"}
            className="w-full rounded-lg bg-amber-50 px-3 py-2 text-center text-base text-amber-950 ring-1 ring-amber-300"
          >
            {ui(ERROR_KEY[rec.error], lang)}
          </p>
        )}
      </div>

      {(listening || processing) && rec.interim && (
        <p aria-live="polite" className="rounded-lg bg-slate-100 px-3 py-2 text-base italic text-slate-800" data-testid="live-transcript">
          <span className="font-semibold not-italic">{ui("heard", lang)}: </span>
          {rec.interim}
        </p>
      )}

      <form
        className="flex items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <label htmlFor="composer" className="sr-only">
          {ui("typeHere", lang)}
        </label>
        <textarea
          id="composer"
          ref={boxRef}
          rows={2}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              void submit();
            }
          }}
          placeholder={ui("typeHere", lang)}
          aria-describedby={hint ? "transcript-hint" : undefined}
          className="min-h-14 flex-1 resize-none rounded-xl border-2 border-slate-400 bg-white px-3 py-2 text-base text-slate-900 placeholder:text-slate-600 focus:border-brand-700"
        />
        <button
          type="submit"
          disabled={busy || !draft.trim()}
          className="min-h-14 min-w-20 rounded-xl bg-brand-700 px-4 text-base font-semibold text-white hover:bg-brand-800 disabled:bg-slate-400"
        >
          {ui("send", lang)}
        </button>
      </form>
      {hint && (
        <p
          id="transcript-hint"
          className={`text-sm ${hint === "uncertain" ? "font-semibold text-amber-900" : "text-slate-700"}`}
        >
          {ui(hint === "uncertain" ? "uncertain" : "checkTranscript", lang)}
        </p>
      )}
    </div>
  );
}
