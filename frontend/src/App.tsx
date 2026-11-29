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
import { BrandMark, Tricolour } from "./ui/kit";
import { Lock, Plus, RotateCw, ShieldCheck, Volume2, VolumeX } from "lucide-react";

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
    <div className="flex min-h-dvh flex-col bg-canvas bg-[radial-gradient(ellipse_80%_40%_at_50%_0%,rgb(199_210_240/0.55),transparent)]">
      <Tricolour />
      <SimulatedBanner />

      <header className="px-4 pt-4 pb-2">
        <div className="mx-auto max-w-xl space-y-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-3">
              <BrandMark className={`${active ? "size-10" : "size-11"} shrink-0 drop-shadow-sm`} />
              <div className={`leading-tight ${active ? "max-sm:sr-only" : ""}`}>
                <h1 className="whitespace-nowrap text-lg font-bold tracking-tight text-ink sm:text-xl">Shikayat Saathi</h1>
                <p lang="hi" className="text-sm text-ink-soft">
                  शिकायत साथी
                </p>
              </div>
            </div>
            <div className="flex gap-2">
              {tts.supported && (
                <button
                  type="button"
                  onClick={toggleMute}
                  aria-pressed={muted}
                  aria-label={muted ? ui("unmute", uiLang) : ui("mute", uiLang)}
                  title={muted ? ui("unmute", uiLang) : ui("mute", uiLang)}
                  className="grid size-12 shrink-0 place-items-center rounded-2xl bg-white text-ink-soft shadow-card ring-1 ring-line hover:text-ink aria-pressed:text-vermilion"
                >
                  {muted ? <VolumeX aria-hidden="true" className="size-5" /> : <Volume2 aria-hidden="true" className="size-5" />}
                </button>
              )}
              {active && (
                <button
                  type="button"
                  onClick={newComplaint}
                  className="inline-flex min-h-12 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-2xl bg-brand-700 px-3 text-[15px] font-semibold sm:px-4 sm:text-base text-white shadow-[0_1px_2px_rgb(14_26_46/0.25)] hover:bg-brand-800"
                >
                  <Plus aria-hidden="true" className="size-5" />
                  {ui("newComplaint", uiLang)}
                </button>
              )}
            </div>
          </div>
          <LanguagePicker value={uiLang} onChange={changeLang} />
        </div>
      </header>

      <main className="mx-auto w-full max-w-xl flex-1 space-y-4 px-4 pt-3 pb-6">
        {convo.expired && (
          <p role="status" className="rounded-2xl bg-white p-3 text-base shadow-card ring-1 ring-line">
            {ui("sessionExpired", uiLang)}
          </p>
        )}
        {languageMismatch && (
          <p role="status" className="rounded-2xl bg-sky-50 p-3 text-base text-sky-950 ring-1 ring-inset ring-sky-200">
            {ui("repliesLanguage", uiLang)}
          </p>
        )}
        {!tts.voiceAvailable && tts.supported && !muted && active && (
          <p role="status" className="rounded-2xl bg-white p-3 text-base shadow-card ring-1 ring-line">
            {ui("noVoice", uiLang)}
          </p>
        )}

        {convo.restoring ? (
          <p className="py-6 text-center text-base text-ink-soft" aria-busy="true">
            {ui("thinking", uiLang)}
          </p>
        ) : !active ? (
          <section aria-labelledby="welcome" className="space-y-5">
            <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-brand-700 via-brand-800 to-brand-950 p-4 text-white shadow-raised sm:p-5">
              <div aria-hidden="true" className="pointer-events-none absolute -right-10 -top-12 size-44 rounded-full bg-accent-500/25 blur-2xl" />
              <div aria-hidden="true" className="pointer-events-none absolute -bottom-16 -left-10 size-44 rounded-full bg-brand-400/30 blur-2xl" />
              <h2 id="welcome" className="relative text-xl font-bold leading-snug tracking-tight sm:text-[22px]">
                {ui("tagline", uiLang)}
              </h2>
              <p className="relative mt-2 text-[15px] leading-relaxed text-white/85 sm:text-base">{ui("instructions", uiLang)}</p>
              <p className="relative mt-3 inline-flex items-start gap-2 rounded-2xl bg-white/10 px-3 py-2 text-sm font-semibold ring-1 ring-inset ring-white/15">
                <Lock aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
                {ui("noSecrets", uiLang)}
              </p>
            </div>
            <DemoStarters lang={uiLang} disabled={convo.busy} onPick={(t) => void send(t)} />
            <p className="flex items-start gap-2 px-1 text-[13px] leading-relaxed text-ink-soft" data-testid="voice-privacy">
              <ShieldCheck aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
              <span>{ui("voicePrivacy", uiLang)}</span>
            </p>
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
          <div role="alert" className="space-y-3 rounded-2xl bg-red-50 p-4 text-base text-red-950 ring-1 ring-inset ring-red-200">
            <p>{convo.failure.kind === "network" ? ui("errorNetwork", uiLang) : convo.failure.message}</p>
            <button
              type="button"
              onClick={convo.failure.retry}
              className="inline-flex min-h-11 items-center gap-1.5 rounded-xl bg-white px-4 font-semibold text-red-900 ring-1 ring-inset ring-red-300 hover:bg-red-100"
            >
              <RotateCw aria-hidden="true" className="size-4" />
              {ui("retry", uiLang)}
            </button>
          </div>
        )}
      </main>

      {view.state !== "completed" && (
        <footer ref={footerRef} className="sticky bottom-0 rounded-t-[28px] border-t border-line bg-white/90 px-4 pt-4 pb-[max(0.75rem,env(safe-area-inset-bottom))] shadow-[0_-8px_24px_rgb(14_26_46/0.06)] backdrop-blur-md">
          <div className="mx-auto max-w-xl">
            <Composer lang={uiLang} busy={convo.busy || convo.restoring} onSend={send} onListenStart={tts.cancel} />
          </div>
        </footer>
      )}
    </div>
  );
}
