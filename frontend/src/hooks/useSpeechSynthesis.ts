import { useCallback, useEffect, useRef, useState } from "react";

function synth(): SpeechSynthesis | null {
  return typeof window !== "undefined" && "speechSynthesis" in window ? window.speechSynthesis : null;
}

const norm = (l: string) => l.toLowerCase().replace("_", "-");

/** Best voice for a BCP-47 language: exact match, then same base language, else null. */
export function pickVoice(voices: SpeechSynthesisVoice[], lang: string): SpeechSynthesisVoice | null {
  const want = norm(lang);
  const base = want.split("-")[0];
  const exact = voices.filter((v) => norm(v.lang) === want);
  const sameBase = voices.filter((v) => norm(v.lang).split("-")[0] === base);
  const prefer = (list: SpeechSynthesisVoice[]) => list.find((v) => v.localService) ?? list[0];
  return prefer(exact) ?? prefer(sameBase) ?? null;
}

/** Make reply text pleasant to hear: read URLs as domains and skip redaction markers. */
export function toSpeech(text: string): string {
  return text
    .replace(/https?:\/\/([^\s/]+)[^\s]*/g, "$1")
    .replace(/\[REDACTED\]/g, "")
    .replace(/[ \t]+\./g, ".")
    .trim();
}

/** Short chunks avoid Chrome cutting long utterances off after ~15 seconds. */
export function chunk(text: string, max = 220): string[] {
  const sentences = text.split(/(?<=[.!?।])\s+|\n+/).map((s) => s.trim()).filter(Boolean);
  const out: string[] = [];
  let cur = "";
  for (const s of sentences) {
    if (cur && (cur + " " + s).length > max) {
      out.push(cur);
      cur = s;
    } else {
      cur = cur ? `${cur} ${s}` : s;
    }
  }
  if (cur) out.push(cur);
  return out;
}

type Options = {
  /** BCP-47 language of the text being spoken, e.g. "hi-IN". */
  lang: string;
  muted: boolean;
};

export function useSpeechSynthesis({ lang, muted }: Options) {
  const s = synth();
  const supported = s !== null && typeof window.SpeechSynthesisUtterance !== "undefined";
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>(() => s?.getVoices() ?? []);
  const [speaking, setSpeaking] = useState(false);
  const [lastText, setLastText] = useState<string | null>(null);
  const pendingRef = useRef(0);

  useEffect(() => {
    if (!s) return;
    const update = () => setVoices(s.getVoices());
    update();
    s.addEventListener?.("voiceschanged", update);
    return () => s.removeEventListener?.("voiceschanged", update);
  }, [s]);

  // With no voice list we can't tell, so let the browser try. A Hindi reply read by an English
  // voice is unintelligible, so in that case we stay silent and say so.
  const canSpeak = useCallback(
    (l: string) => supported && (voices.length === 0 || pickVoice(voices, l) !== null || norm(l).startsWith("en")),
    [supported, voices],
  );
  const voiceAvailable = canSpeak(lang);

  const cancel = useCallback(() => {
    pendingRef.current = 0;
    s?.cancel();
    setSpeaking(false);
  }, [s]);

  const say = useCallback(
    (text: string, l: string) => {
      if (!s || muted || !canSpeak(l)) return;
      const voice = pickVoice(voices, l);
      s.cancel(); // a new reply always replaces the previous one
      const parts = chunk(toSpeech(text));
      pendingRef.current = parts.length;
      if (parts.length === 0) return;
      setSpeaking(true);
      for (const part of parts) {
        const u = new window.SpeechSynthesisUtterance(part);
        u.lang = voice?.lang ?? l;
        if (voice) u.voice = voice;
        u.rate = 0.95;
        const done = () => {
          pendingRef.current = Math.max(0, pendingRef.current - 1);
          if (pendingRef.current === 0) setSpeaking(false);
        };
        u.onend = done;
        u.onerror = done;
        s.speak(u);
      }
    },
    [s, muted, canSpeak, voices],
  );

  const [lastLang, setLastLang] = useState(lang);

  /** Speak `text` in `textLang` (defaults to the hook's language). Stops anything already playing. */
  const speak = useCallback(
    (text: string, textLang: string = lang) => {
      setLastText(text);
      setLastLang(textLang);
      say(text, textLang);
    },
    [say, lang],
  );

  const replay = useCallback(() => {
    if (lastText) say(lastText, lastLang);
  }, [lastText, lastLang, say]);

  // Muting stops anything currently playing.
  useEffect(() => {
    if (muted) cancel();
  }, [muted, cancel]);

  useEffect(() => () => s?.cancel(), [s]);

  return { supported, speaking, voiceAvailable, lastText, speak, replay, cancel };
}
