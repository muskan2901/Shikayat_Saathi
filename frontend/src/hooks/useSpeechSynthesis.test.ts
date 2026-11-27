import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { installSynth } from "../test/fakeSpeech";
import { chunk, pickVoice, toSpeech, useSpeechSynthesis } from "./useSpeechSynthesis";

const voices = (langs: string[]) =>
  langs.map((lang) => ({ lang, name: lang, localService: true, default: false, voiceURI: lang })) as SpeechSynthesisVoice[];

describe("pickVoice", () => {
  it("prefers an exact language match, then the same base language", () => {
    expect(pickVoice(voices(["en-US", "hi-IN"]), "hi-IN")?.lang).toBe("hi-IN");
    expect(pickVoice(voices(["en-US", "en-GB"]), "en-IN")?.lang).toBe("en-US");
    expect(pickVoice(voices(["hi_IN"]), "hi-IN")?.lang).toBe("hi_IN");
    expect(pickVoice(voices(["en-US"]), "hi-IN")).toBeNull();
  });
});

describe("text preparation", () => {
  it("reads URLs as domain names and drops redaction markers", () => {
    expect(toSpeech("Report at https://cybercrime.gov.in/ . Your OTP [REDACTED] was removed")).toBe(
      "Report at cybercrime.gov.in. Your OTP  was removed",
    );
  });
  it("splits long replies into short chunks on sentence boundaries", () => {
    const parts = chunk("One. Two. Three.\n\nFour?", 9);
    expect(parts).toEqual(["One. Two.", "Three.", "Four?"]);
  });
});

describe("useSpeechSynthesis", () => {
  it("is a safe no-op when the browser has no speech synthesis", () => {
    const { result } = renderHook(() => useSpeechSynthesis({ lang: "hi-IN", muted: false }));
    expect(result.current.supported).toBe(false);
    act(() => result.current.speak("नमस्ते"));
    expect(result.current.speaking).toBe(false);
  });

  it("speaks with the voice for the requested language", () => {
    const synth = installSynth(["en-IN", "hi-IN"]);
    const { result } = renderHook(() => useSpeechSynthesis({ lang: "hi-IN", muted: false }));
    act(() => result.current.speak("नमस्ते। आप कैसे हैं?"));
    expect(synth.spoken).toHaveLength(1);
    expect(synth.spoken[0].voice?.lang).toBe("hi-IN");
    expect(synth.spoken[0].lang).toBe("hi-IN");
    expect(result.current.speaking).toBe(true);
    synth.finishAll();
    expect(result.current.speaking).toBe(false);
  });

  it("stays silent and reports it when no Hindi voice is installed", () => {
    const synth = installSynth(["en-US"]);
    const { result } = renderHook(() => useSpeechSynthesis({ lang: "hi-IN", muted: false }));
    expect(result.current.voiceAvailable).toBe(false);
    act(() => result.current.speak("नमस्ते"));
    expect(synth.spoken).toHaveLength(0);
  });

  it("still speaks English-script replies with a default voice", () => {
    const synth = installSynth(["en-US"]);
    const { result } = renderHook(() => useSpeechSynthesis({ lang: "en-IN", muted: false }));
    expect(result.current.voiceAvailable).toBe(true);
    act(() => result.current.speak("Namaste"));
    expect(synth.spoken).toHaveLength(1);
  });

  it("stops the previous reply before speaking a new one", () => {
    const synth = installSynth();
    const { result } = renderHook(() => useSpeechSynthesis({ lang: "en-IN", muted: false }));
    act(() => result.current.speak("First reply."));
    const cancelsBefore = synth.cancels;
    act(() => result.current.speak("Second reply."));
    expect(synth.cancels).toBe(cancelsBefore + 1);
    expect(synth.texts.at(-1)).toBe("Second reply.");
  });

  it("cancel() stops playback", () => {
    const synth = installSynth();
    const { result } = renderHook(() => useSpeechSynthesis({ lang: "en-IN", muted: false }));
    act(() => result.current.speak("Hello."));
    act(() => result.current.cancel());
    expect(synth.cancels).toBeGreaterThan(0);
    expect(result.current.speaking).toBe(false);
  });

  it("muted: does not speak, and muting stops current speech", () => {
    const synth = installSynth();
    const { result, rerender } = renderHook(({ muted }) => useSpeechSynthesis({ lang: "en-IN", muted }), {
      initialProps: { muted: false },
    });
    act(() => result.current.speak("Hello."));
    const cancels = synth.cancels;
    rerender({ muted: true });
    expect(synth.cancels).toBeGreaterThan(cancels);
    act(() => result.current.speak("Second."));
    expect(synth.texts).toEqual(["Hello."]);
  });

  it("replay speaks the last reply again in its own language", () => {
    const synth = installSynth();
    const { result } = renderHook(() => useSpeechSynthesis({ lang: "en-IN", muted: false }));
    act(() => result.current.speak("कहाँ है?", "hi-IN"));
    act(() => result.current.replay());
    expect(synth.texts).toEqual(["कहाँ है?", "कहाँ है?"]);
    expect(synth.spoken[1].lang).toBe("hi-IN");
  });
});
