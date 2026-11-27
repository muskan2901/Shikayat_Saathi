import { useCallback, useEffect, useRef, useState } from "react";

/* Minimal typings for the Web Speech API (not in every TS DOM lib, and prefixed in Chrome). */
export interface SpeechRecognitionAlternativeLike {
  transcript: string;
  confidence: number;
}
export interface SpeechRecognitionResultLike {
  readonly isFinal: boolean;
  readonly length: number;
  [index: number]: SpeechRecognitionAlternativeLike;
}
export interface SpeechRecognitionEventLike {
  readonly resultIndex: number;
  readonly results: { readonly length: number; [index: number]: SpeechRecognitionResultLike };
}
export interface SpeechRecognitionLike {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  maxAlternatives: number;
  onstart: (() => void) | null;
  onresult: ((e: SpeechRecognitionEventLike) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onspeechend: (() => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}
type RecognitionCtor = new () => SpeechRecognitionLike;

export function getRecognitionCtor(): RecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

export type RecognitionStatus = "idle" | "listening" | "processing" | "error";
export type RecognitionError = "unsupported" | "not-allowed" | "no-speech" | "audio-capture" | "network" | "other";

export type FinalTranscript = {
  text: string;
  /** Browser confidence (0–1), or null when the browser doesn't report one. */
  confidence: number | null;
  /** True when confidence is reported and below the threshold. The UI must ask the citizen to check. */
  uncertain: boolean;
};

type Options = {
  /** BCP-47 language for recognition, e.g. "hi-IN" or "en-IN". */
  lang: string;
  /** Called once per listening session with the final transcript. Never submits anything itself. */
  onFinal: (result: FinalTranscript) => void;
  minConfidence?: number;
};

function mapError(code: string): RecognitionError {
  switch (code) {
    case "not-allowed":
    case "service-not-allowed":
      return "not-allowed";
    case "no-speech":
      return "no-speech";
    case "audio-capture":
      return "audio-capture";
    case "network":
      return "network";
    default:
      return "other";
  }
}

export function useSpeechRecognition({ lang, onFinal, minConfidence = 0.6 }: Options) {
  const Ctor = getRecognitionCtor();
  const supported = Ctor !== null;
  const [status, setStatus] = useState<RecognitionStatus>("idle");
  const [error, setError] = useState<RecognitionError | null>(supported ? null : "unsupported");
  const [interim, setInterim] = useState("");
  const recRef = useRef<SpeechRecognitionLike | null>(null);
  const onFinalRef = useRef(onFinal);
  onFinalRef.current = onFinal;

  const abort = useCallback(() => {
    const rec = recRef.current;
    recRef.current = null;
    if (rec) {
      rec.onstart = rec.onresult = rec.onerror = rec.onspeechend = rec.onend = null;
      rec.abort();
    }
    setInterim("");
    setStatus((s) => (s === "error" ? s : "idle"));
  }, []);

  // Switching language mid-recognition: stop the old session (its transcript would be in the wrong language).
  useEffect(() => abort, [lang, abort]);

  const start = useCallback(() => {
    if (!Ctor) {
      setError("unsupported");
      setStatus("error");
      return;
    }
    abort();
    const rec = new Ctor();
    rec.lang = lang;
    rec.interimResults = true;
    rec.continuous = false;
    rec.maxAlternatives = 1;

    let finalText = "";
    let minConf: number | null = null;
    let failed = false;

    rec.onstart = () => {
      setError(null);
      setStatus("listening");
    };
    rec.onresult = (e) => {
      let live = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const result = e.results[i];
        const alt = result[0];
        if (!alt) continue;
        if (result.isFinal) {
          finalText = `${finalText} ${alt.transcript}`.trim();
          // Some browsers report 0 when they don't know; treat that as "not reported".
          if (alt.confidence > 0) minConf = minConf === null ? alt.confidence : Math.min(minConf, alt.confidence);
        } else {
          live += alt.transcript;
        }
      }
      setInterim(`${finalText} ${live}`.trim());
    };
    rec.onspeechend = () => setStatus((s) => (s === "listening" ? "processing" : s));
    rec.onerror = (e) => {
      if (e.error === "aborted") return;
      failed = true;
      setError(mapError(e.error));
      setStatus("error");
    };
    rec.onend = () => {
      recRef.current = null;
      setInterim("");
      if (!failed) {
        setStatus("idle");
        if (finalText) {
          onFinalRef.current({
            text: finalText,
            confidence: minConf,
            uncertain: minConf !== null && minConf < minConfidence,
          });
        } else {
          setError("no-speech");
          setStatus("error");
        }
      }
    };

    recRef.current = rec;
    setStatus("listening");
    setError(null);
    try {
      rec.start();
    } catch {
      setError("other");
      setStatus("error");
    }
  }, [Ctor, lang, abort, minConfidence]);

  /** Stop listening; whatever was heard is delivered via onFinal. */
  const stop = useCallback(() => {
    const rec = recRef.current;
    if (!rec) return;
    setStatus("processing");
    rec.stop();
  }, []);

  const clearError = useCallback(() => {
    if (supported) {
      setError(null);
      setStatus("idle");
    }
  }, [supported]);

  useEffect(() => () => recRef.current?.abort(), []);

  return { supported, status, error, interim, start, stop, abort, clearError };
}
