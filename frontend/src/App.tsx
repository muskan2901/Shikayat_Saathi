import { useCallback, useEffect, useRef, useState } from "react";
import type { Action, ConversationTurn, Language } from "./api/types";
import { Composer } from "./components/Composer";
import { DemoStarters } from "./components/DemoStarters";
import { LanguagePicker } from "./components/LanguagePicker";
import { MessageList } from "./components/MessageList";
import { SimulatedBanner } from "./components/SimulatedBanner";
import { useConversation } from "./hooks/useConversation";
import { useSpeechSynthesis } from "./hooks/useSpeechSynthesis";
import { LANGUAGES, speechLang, ui } from "./i18n/ui";

const LANG_KEY = "shikayat-saathi.language";
const MUTE_KEY = "shikayat-saathi.muted";

function stored<T extends string>(key: string, allowed: readonly T[], fallback: T): T {
  try {
    const v = localStorage.getItem(key);
    return v && (allowed as readonly string[]).includes(v) ? (v as T) : fallback;
  } catch {
    return fallback;
  }
}

function persist(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* storage unavailable */
  }
}

export default function App() {
  const [uiLang, setUiLang] = useState<Language>(() => stored(LANG_KEY, ["en", "hi", "hinglish"] as const, "hinglish"));
  const [muted, setMuted] = useState(() => stored(MUTE_KEY, ["true", "false"] as const, "false") === "true");

  const [replyLang, setReplyLang] = useState<Language>(uiLang);
  const tts = useSpeechSynthesis({ lang: speechLang(replyLang), muted });

  const onReply = useCallback(
    (turn: ConversationTurn) => {
      setReplyLang(turn.language);
      tts.speak(turn.reply, speechLang(turn.language));
    },
    [tts],
  );
  const convo = useConversation({ onReply });
  const { view } = convo;
  const active = view.sessionId !== null;
  const convoLang = view.language ?? uiLang;

  // Replies are spoken in the conversation's language, which may differ from the picker.
  useEffect(() => {
    if (view.language) setReplyLang(view.language);
  }, [view.language]);

  useEffect(() => {
    document.documentElement.lang = LANGUAGES.find((l) => l.id === uiLang)?.htmlLang ?? "en";
  }, [uiLang]);

  const changeLang = (l: Language) => {
    setUiLang(l);
    persist(LANG_KEY, l);
  };
  const toggleMute = () => {
    setMuted((m) => {
      persist(MUTE_KEY, String(!m));
      return !m;
    });
  };
  const newComplaint = () => {
    tts.cancel();
    convo.reset();
  };

  const send = (text: string) => convo.send(text, uiLang);
  const act = (a: Action) => {
    tts.cancel();
    return void convo.act(a, uiLang);
  };

  const languageMismatch = active && view.language !== null && view.language !== uiLang;

  // The composer is sticky; tell the page how tall it is so nothing scrolls or focuses underneath it.
  const footerRef = useRef<HTMLElement>(null);
  useEffect(() => {
    const el = footerRef.current;
    const root = document.documentElement;
    if (!el || typeof ResizeObserver === "undefined") {
      root.style.removeProperty("--composer-h");
      return;
    }
    const ro = new ResizeObserver(() => root.style.setProperty("--composer-h", `${el.offsetHeight}px`));
    ro.observe(el);
    return () => {
      ro.disconnect();
      root.style.removeProperty("--composer-h");
    };
  }, [view.state]);

  return (
    <div className="flex min-h-dvh flex-col bg-slate-50">
      <SimulatedBanner />

      <header className="bg-brand-700 px-4 pt-4 pb-3 text-white">
        <div className="mx-auto max-w-lg space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h1 className="text-2xl font-bold">Shikayat Saathi</h1>
              <p lang="hi" className="text-brand-100">
                शिकायत साथी
              </p>
            </div>
            <div className="flex gap-2">
              {tts.supported && (
                <button
                  type="button"
                  onClick={toggleMute}
                  aria-pressed={muted}
                  aria-label={muted ? ui("unmute", uiLang) : ui("mute", uiLang)}
                  title={muted ? ui("unmute", uiLang) : ui("mute", uiLang)}
                  className="grid h-12 w-12 place-items-center rounded-xl bg-white/15 text-2xl hover:bg-white/25"
                >
                  <span aria-hidden="true">{muted ? "🔇" : "🔊"}</span>
                </button>
              )}
              {active && (
                <button
                  type="button"
                  onClick={newComplaint}
                  className="min-h-12 rounded-xl bg-white px-3 text-base font-semibold text-brand-900 hover:bg-brand-50"
                >
                  {ui("newComplaint", uiLang)}
                </button>
              )}
            </div>
          </div>
          <LanguagePicker value={uiLang} onChange={changeLang} />
        </div>
      </header>

      <main className="mx-auto w-full max-w-lg flex-1 space-y-4 px-4 py-4">
        {convo.expired && (
          <p role="status" className="rounded-xl bg-slate-200 p-3 text-base">
            {ui("sessionExpired", uiLang)}
          </p>
        )}
        {languageMismatch && (
          <p role="status" className="rounded-xl bg-sky-50 p-3 text-base text-sky-950 ring-1 ring-sky-200">
            {ui("repliesLanguage", uiLang)}
          </p>
        )}
        {!tts.voiceAvailable && tts.supported && !muted && active && (
          <p role="status" className="rounded-xl bg-slate-100 p-3 text-base">
            {ui("noVoice", uiLang)}
          </p>
        )}

        {convo.restoring ? (
          <p className="text-base text-slate-700" aria-busy="true">
            {ui("thinking", uiLang)}
          </p>
        ) : !active ? (
          <section aria-labelledby="welcome" className="space-y-4">
            <div className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
              <h2 id="welcome" className="text-xl font-bold text-brand-900">
                {ui("tagline", uiLang)}
              </h2>
              <p className="mt-2 text-base leading-relaxed text-slate-800">{ui("instructions", uiLang)}</p>
              <p className="mt-2 text-sm font-semibold text-slate-800">
                <span aria-hidden="true">🔒 </span>
                {ui("noSecrets", uiLang)}
              </p>
              <p className="mt-2 text-sm text-slate-700" data-testid="voice-privacy">
                {ui("voicePrivacy", uiLang)}
              </p>
            </div>
            <DemoStarters lang={uiLang} disabled={convo.busy} onPick={(t) => void send(t)} />
          </section>
        ) : (
          <MessageList
            messages={view.messages}
            lang={convoLang}
            actions={view.actions}
            busy={convo.busy}
            onAction={act}
            onNew={newComplaint}
            speech={{
              supported: tts.supported && tts.voiceAvailable,
              speaking: tts.speaking,
              muted,
              onReplay: tts.replay,
              onStop: tts.cancel,
            }}
          />
        )}

        {convo.failure && (
          <div role="alert" className="space-y-2 rounded-xl bg-red-50 p-3 text-base text-red-950 ring-1 ring-red-300">
            <p>{convo.failure.kind === "network" ? ui("errorNetwork", uiLang) : convo.failure.message}</p>
            <button
              type="button"
              onClick={convo.failure.retry}
              className="min-h-11 rounded-lg bg-white px-3 font-semibold text-red-900 ring-1 ring-red-700"
            >
              {ui("retry", uiLang)}
            </button>
          </div>
        )}
      </main>

      {view.state !== "completed" && (
        <footer ref={footerRef} className="sticky bottom-0 border-t border-slate-200 bg-white/95 px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] backdrop-blur">
          <div className="mx-auto max-w-lg">
            <Composer lang={uiLang} busy={convo.busy || convo.restoring} onSend={send} onListenStart={tts.cancel} />
          </div>
        </footer>
      )}
    </div>
  );
}
