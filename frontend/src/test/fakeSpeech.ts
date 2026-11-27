/* Test doubles for the Web Speech API. Tests drive recognition events by hand. */
import { act } from "@testing-library/react";
import type { SpeechRecognitionEventLike, SpeechRecognitionLike } from "../hooks/useSpeechRecognition";

export class FakeRecognition implements SpeechRecognitionLike {
  static instances: FakeRecognition[] = [];
  static get last(): FakeRecognition {
    const r = FakeRecognition.instances.at(-1);
    if (!r) throw new Error("no recognition started");
    return r;
  }

  lang = "";
  interimResults = false;
  continuous = false;
  maxAlternatives = 1;
  onstart: (() => void) | null = null;
  onresult: ((e: SpeechRecognitionEventLike) => void) | null = null;
  onerror: ((e: { error: string }) => void) | null = null;
  onspeechend: (() => void) | null = null;
  onend: (() => void) | null = null;
  started = false;
  stopped = false;
  aborted = false;
  private results: { transcript: string; confidence: number; isFinal: boolean }[] = [];

  constructor() {
    FakeRecognition.instances.push(this);
  }
  start() {
    this.started = true;
  }
  stop() {
    this.stopped = true;
  }
  abort() {
    this.aborted = true;
  }

  emitStart() {
    act(() => this.onstart?.());
  }
  /** Interim (isFinal=false) or final result. */
  emitResult(transcript: string, { isFinal = false, confidence = 0.9 } = {}) {
    const index = this.results.length > 0 && !this.results.at(-1)!.isFinal ? this.results.length - 1 : this.results.length;
    this.results[index] = { transcript, confidence, isFinal };
    const results = this.results.map((r) =>
      Object.assign([{ transcript: r.transcript, confidence: r.confidence }], { isFinal: r.isFinal }),
    );
    act(() => this.onresult?.({ resultIndex: 0, results }));
  }
  emitError(error: string) {
    act(() => this.onerror?.({ error }));
  }
  emitEnd() {
    act(() => this.onend?.());
  }
  /** Convenience: a full successful utterance. */
  say(text: string, confidence = 0.9) {
    this.emitStart();
    this.emitResult(text.slice(0, Math.ceil(text.length / 2)));
    this.emitResult(text, { isFinal: true, confidence });
    this.emitEnd();
  }
}

type Voice = Pick<SpeechSynthesisVoice, "lang" | "name" | "localService" | "default" | "voiceURI">;

export class FakeUtterance {
  text: string;
  lang = "";
  voice: Voice | null = null;
  rate = 1;
  onend: (() => void) | null = null;
  onerror: (() => void) | null = null;
  constructor(text: string) {
    this.text = text;
  }
}

export class FakeSynth {
  voices: Voice[];
  spoken: FakeUtterance[] = [];
  cancels = 0;
  private listeners = new Set<() => void>();

  constructor(voiceLangs: string[]) {
    this.voices = voiceLangs.map((lang) => ({ lang, name: `Voice ${lang}`, localService: true, default: false, voiceURI: lang }));
  }
  getVoices() {
    return this.voices as SpeechSynthesisVoice[];
  }
  speak(u: FakeUtterance) {
    this.spoken.push(u);
  }
  cancel() {
    this.cancels++;
  }
  addEventListener(_: string, fn: () => void) {
    this.listeners.add(fn);
  }
  removeEventListener(_: string, fn: () => void) {
    this.listeners.delete(fn);
  }
  /** Finish everything queued (fires onend). */
  finishAll() {
    act(() => this.spoken.forEach((u) => u.onend?.()));
  }
  get texts() {
    return this.spoken.map((u) => u.text);
  }
}

const w = window as unknown as Record<string, unknown>;

export function installRecognition() {
  FakeRecognition.instances = [];
  w.webkitSpeechRecognition = FakeRecognition;
}

export function installSynth(voiceLangs: string[] = ["en-IN", "hi-IN"]): FakeSynth {
  const synth = new FakeSynth(voiceLangs);
  Object.defineProperty(window, "speechSynthesis", { value: synth, configurable: true, writable: true });
  w.SpeechSynthesisUtterance = FakeUtterance;
  return synth;
}

export function uninstallSpeech() {
  delete w.webkitSpeechRecognition;
  delete w.SpeechRecognition;
  delete w.SpeechSynthesisUtterance;
  if ("speechSynthesis" in window) delete (window as { speechSynthesis?: unknown }).speechSynthesis;
  FakeRecognition.instances = [];
}
