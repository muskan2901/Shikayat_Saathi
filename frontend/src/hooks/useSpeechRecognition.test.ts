import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { FakeRecognition, installRecognition } from "../test/fakeSpeech";
import { useSpeechRecognition } from "./useSpeechRecognition";

describe("useSpeechRecognition", () => {
  describe("unsupported browser", () => {
    it("reports unsupported and never throws", () => {
      const onFinal = vi.fn();
      const { result } = renderHook(() => useSpeechRecognition({ lang: "hi-IN", onFinal }));
      expect(result.current.supported).toBe(false);
      expect(result.current.error).toBe("unsupported");
      act(() => result.current.start());
      expect(result.current.status).toBe("error");
      expect(onFinal).not.toHaveBeenCalled();
    });
  });

  describe("supported browser", () => {
    beforeEach(installRecognition);

    it("configures the recogniser for the language with interim results", () => {
      const { result } = renderHook(() => useSpeechRecognition({ lang: "hi-IN", onFinal: vi.fn() }));
      act(() => result.current.start());
      const rec = FakeRecognition.last;
      expect(rec.started).toBe(true);
      expect(rec.lang).toBe("hi-IN");
      expect(rec.interimResults).toBe(true);
      expect(rec.continuous).toBe(false);
    });

    it("shows live interim text, then delivers the final transcript once", () => {
      const onFinal = vi.fn();
      const { result } = renderHook(() => useSpeechRecognition({ lang: "en-IN", onFinal }));
      act(() => result.current.start());
      const rec = FakeRecognition.last;
      rec.emitStart();
      expect(result.current.status).toBe("listening");
      rec.emitResult("meri gali ki");
      expect(result.current.interim).toBe("meri gali ki");
      expect(onFinal).not.toHaveBeenCalled(); // partial transcripts are never delivered
      rec.emitResult("meri gali ki light band hai", { isFinal: true, confidence: 0.92 });
      expect(onFinal).not.toHaveBeenCalled(); // only after the session ends
      act(() => rec.onspeechend?.());
      expect(result.current.status).toBe("processing");
      rec.emitEnd();
      expect(onFinal).toHaveBeenCalledTimes(1);
      expect(onFinal).toHaveBeenCalledWith({ text: "meri gali ki light band hai", confidence: 0.92, uncertain: false });
      expect(result.current.status).toBe("idle");
      expect(result.current.interim).toBe("");
    });

    it("flags low-confidence transcripts as uncertain", () => {
      const onFinal = vi.fn();
      const { result } = renderHook(() => useSpeechRecognition({ lang: "en-IN", onFinal }));
      act(() => result.current.start());
      FakeRecognition.last.say("vijay nagar indore", 0.4);
      expect(onFinal).toHaveBeenCalledWith(expect.objectContaining({ uncertain: true }));
    });

    it("treats a zero confidence as 'not reported', not uncertain", () => {
      const onFinal = vi.fn();
      const { result } = renderHook(() => useSpeechRecognition({ lang: "en-IN", onFinal }));
      act(() => result.current.start());
      FakeRecognition.last.say("hello", 0);
      expect(onFinal).toHaveBeenCalledWith({ text: "hello", confidence: null, uncertain: false });
    });

    it("handles microphone permission denial", () => {
      const onFinal = vi.fn();
      const { result } = renderHook(() => useSpeechRecognition({ lang: "en-IN", onFinal }));
      act(() => result.current.start());
      const rec = FakeRecognition.last;
      rec.emitError("not-allowed");
      rec.emitEnd();
      expect(result.current.status).toBe("error");
      expect(result.current.error).toBe("not-allowed");
      expect(onFinal).not.toHaveBeenCalled();
    });

    it.each([
      ["service-not-allowed", "not-allowed"],
      ["audio-capture", "audio-capture"],
      ["network", "network"],
      ["bad-grammar", "other"],
    ])("maps browser error %s to %s", (code, mapped) => {
      const { result } = renderHook(() => useSpeechRecognition({ lang: "en-IN", onFinal: vi.fn() }));
      act(() => result.current.start());
      FakeRecognition.last.emitError(code);
      expect(result.current.error).toBe(mapped);
    });

    it("reports no-speech when the session ends with nothing heard", () => {
      const { result } = renderHook(() => useSpeechRecognition({ lang: "en-IN", onFinal: vi.fn() }));
      act(() => result.current.start());
      FakeRecognition.last.emitStart();
      FakeRecognition.last.emitEnd();
      expect(result.current.error).toBe("no-speech");
    });

    it("switching language aborts the current session and uses the new language next time", () => {
      const onFinal = vi.fn();
      const { result, rerender } = renderHook(({ lang }) => useSpeechRecognition({ lang, onFinal }), {
        initialProps: { lang: "en-IN" },
      });
      act(() => result.current.start());
      const first = FakeRecognition.last;
      first.emitStart();
      rerender({ lang: "hi-IN" });
      expect(first.aborted).toBe(true);
      expect(result.current.status).toBe("idle");
      act(() => result.current.start());
      expect(FakeRecognition.last.lang).toBe("hi-IN");
      expect(onFinal).not.toHaveBeenCalled();
    });

    it("stop() asks the browser to finish and moves to processing", () => {
      const { result } = renderHook(() => useSpeechRecognition({ lang: "en-IN", onFinal: vi.fn() }));
      act(() => result.current.start());
      FakeRecognition.last.emitStart();
      act(() => result.current.stop());
      expect(FakeRecognition.last.stopped).toBe(true);
      expect(result.current.status).toBe("processing");
    });
  });
});
