import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import App from "./App";
import { TICKET_DISCLAIMER } from "./api/types";
import { STORAGE_KEY } from "./hooks/useConversation";
import {
  CYBER_NOTICE,
  SID,
  cyberTurn,
  detail,
  mockApi,
  ok,
  summaryTurn,
  ticketTurn,
  turn,
} from "./test/fakeApi";
import { FakeRecognition, installRecognition, installSynth } from "./test/fakeSpeech";

const composer = () => screen.getByRole("textbox", { name: /message|sandesh|likhiye|संदेश/i });
const sendButton = () => screen.getByRole("button", { name: /^(send|bhejiye|भेजें)$/i });
const micButton = () => screen.getByRole("button", { name: /speak|bolne|बोलने|listening|sun rahe|voice input/i });

function saveSession(id = SID, savedAt = Date.now()) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify({ id, savedAt }));
}

describe("main screen", () => {
  it("shows branding, language choice, a large microphone, instructions, examples and the disclaimer", () => {
    installRecognition();
    render(<App />);
    expect(screen.getByRole("heading", { level: 1, name: "Shikayat Saathi" })).toBeInTheDocument();
    expect(screen.getByRole("radiogroup")).toBeInTheDocument();
    expect(screen.getAllByRole("radio").map((r) => r.textContent)).toEqual(["हिन्दी", "Hinglish", "English"]);
    expect(micButton()).toHaveClass("h-20", "w-20");
    expect(screen.getByText(/Mic dabaiye aur aaram se boliye/)).toBeInTheDocument();
    const banner = screen.getAllByRole("note")[0];
    expect(banner).toHaveTextContent("simulated");
    expect(banner).toHaveTextContent("not sent to any government department");
    for (const name of ["Street light kharab", "Bijli ka galat bill", "UPI fraud", "Paani bharna"]) {
      expect(screen.getByRole("button", { name: new RegExp(name) })).toBeInTheDocument();
    }
  });

  it("explains that browser speech recognition may send audio to the browser's speech service", async () => {
    render(<App />);
    expect(screen.getByTestId("voice-privacy")).toHaveTextContent("Chrome mein aapki awaaz text banane ke liye Google ko bheji jaati hai");
    await userEvent.setup().click(screen.getByRole("radio", { name: "English" }));
    expect(screen.getByTestId("voice-privacy")).toHaveTextContent("In Chrome, your voice is sent to Google to turn it into text");
    expect(screen.getByTestId("voice-privacy")).toHaveTextContent("not sent to any government department");
  });

  it("never asks for secrets and warns against sharing them", () => {
    render(<App />);
    expect(screen.getByText(/Never share|kabhi share mat kijiye/)).toBeInTheDocument();
  });
});

describe("text fallback (no microphone support)", () => {
  it("disables the mic, explains why, and still lets the citizen type a complaint", async () => {
    const calls = mockApi({ "POST /conversations": ok(turn(), 201) });
    render(<App />);
    expect(micButton()).toBeDisabled();
    expect(micButton()).toHaveAccessibleName(/voice input nahi hai/i);

    const user = userEvent.setup();
    await user.type(composer(), "Meri gali ki light kharab hai");
    await user.click(sendButton());

    expect(await screen.findByText(/Yeh problem kis area ya ward mein hai/)).toBeInTheDocument();
    expect(calls).toEqual([
      { method: "POST", path: "/conversations", body: { message: "Meri gali ki light kharab hai", language: "hinglish" } },
    ]);
    expect(screen.getByText("Meri gali ki light kharab hai")).toBeInTheDocument();
    expect(composer()).toHaveValue("");
  });

  it("Enter sends; Shift+Enter adds a line", async () => {
    const calls = mockApi({ "POST /conversations": ok(turn(), 201) });
    render(<App />);
    const user = userEvent.setup();
    await user.type(composer(), "line one{Shift>}{Enter}{/Shift}line two{Enter}");
    await waitFor(() => expect(calls).toHaveLength(1));
    expect((calls[0].body as { message: string }).message).toBe("line one\nline two");
  });
});

describe("voice input", () => {
  beforeEach(installRecognition);

  it("shows the live transcript, puts the final text in an editable box, and never auto-submits", async () => {
    const calls = mockApi({ "POST /conversations": ok(turn(), 201) });
    render(<App />);
    const user = userEvent.setup();

    await user.click(micButton());
    const rec = FakeRecognition.last;
    rec.emitStart();
    expect(micButton()).toHaveAttribute("aria-pressed", "true");
    rec.emitResult("meri gali ki");
    expect(screen.getByTestId("live-transcript")).toHaveTextContent("meri gali ki");

    rec.emitResult("meri gali ki light band hai", { isFinal: true, confidence: 0.95 });
    rec.emitEnd();

    expect(composer()).toHaveValue("meri gali ki light band hai");
    expect(screen.getByText(/Check kijiye humne kya suna/)).toBeInTheDocument();
    expect(calls).toHaveLength(0); // nothing sent until the citizen presses Send

    await user.clear(composer());
    await user.type(composer(), "Meri gali ki street light band hai");
    await user.click(sendButton());
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].body).toEqual({ message: "Meri gali ki street light band hai", language: "hinglish" });
  });

  it("warns when the transcript is uncertain", async () => {
    render(<App />);
    await userEvent.setup().click(micButton());
    FakeRecognition.last.say("vijay nagar", 0.3);
    expect(screen.getByText(/pakka nahi ki humne sahi suna/)).toBeInTheDocument();
  });

  it("explains microphone permission denial and keeps typing available", async () => {
    render(<App />);
    const user = userEvent.setup();
    await user.click(micButton());
    FakeRecognition.last.emitError("not-allowed");
    expect(screen.getByRole("alert")).toHaveTextContent(/Mic ki permission nahi mili/);
    expect(composer()).toBeEnabled();
    await user.type(composer(), "typed instead");
    expect(composer()).toHaveValue("typed instead");
  });

  it("stops speech playback when the citizen starts speaking", async () => {
    const synth = installSynth();
    mockApi({ "POST /conversations": ok(turn(), 201) });
    render(<App />);
    const user = userEvent.setup();
    await user.type(composer(), "Street light kharab hai{Enter}");
    await screen.findByText(/Yeh problem kis area/);
    const cancels = synth.cancels;
    await user.click(micButton());
    expect(synth.cancels).toBeGreaterThan(cancels);
  });
});

describe("language switching", () => {
  beforeEach(installRecognition);

  it("changes interface text, recognition language and the language sent to the API", async () => {
    const calls = mockApi({ "POST /conversations": ok(turn({ language: "hi" }), 201) });
    render(<App />);
    const user = userEvent.setup();

    await user.click(screen.getByRole("radio", { name: "हिन्दी" }));
    expect(screen.getByRole("radio", { name: "हिन्दी" })).toHaveAttribute("aria-checked", "true");
    expect(screen.getByText(/माइक दबाइए और आराम से बोलिए/)).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("hi");

    await user.click(micButton());
    expect(FakeRecognition.last.lang).toBe("hi-IN");
    FakeRecognition.last.say("मेरी गली की लाइट खराब है");
    await user.click(sendButton());
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].body).toEqual({ message: "मेरी गली की लाइट खराब है", language: "hi" });

    await user.click(screen.getByRole("radio", { name: "English" }));
    await user.click(micButton());
    expect(FakeRecognition.last.lang).toBe("en-IN");
  });

  it("supports arrow keys in the language picker", async () => {
    render(<App />);
    const user = userEvent.setup();
    screen.getByRole("radio", { name: "Hinglish" }).focus();
    await user.keyboard("{ArrowRight}");
    expect(screen.getByRole("radio", { name: "English" })).toHaveAttribute("aria-checked", "true");
    expect(screen.getByRole("radio", { name: "English" })).toHaveFocus();
  });

  it("remembers the chosen language", async () => {
    const { unmount } = render(<App />);
    await userEvent.setup().click(screen.getByRole("radio", { name: "English" }));
    unmount();
    render(<App />);
    expect(screen.getByRole("radio", { name: "English" })).toHaveAttribute("aria-checked", "true");
  });

  it("explains that an ongoing complaint keeps its language", async () => {
    mockApi({ "POST /conversations": ok(turn(), 201) });
    render(<App />);
    const user = userEvent.setup();
    await user.type(composer(), "Street light kharab hai{Enter}");
    await screen.findByText(/Yeh problem kis area/);
    await user.click(screen.getByRole("radio", { name: "English" }));
    expect(screen.getByText(/continues in its original language/)).toBeInTheDocument();
  });
});

describe("conversation flow through the API", () => {
  it("demo starter sends the real opener and renders urgent safety guidance with call links", async () => {
    const calls = mockApi({ "POST /conversations": ok(cyberTurn(), 201) });
    render(<App />);
    await userEvent.setup().click(screen.getByRole("button", { name: /UPI fraud/ }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveAttribute("data-kind", "cyber_fraud");
    expect(alert).toHaveTextContent(/Zaroori safety salah/);
    expect(within(alert).getByRole("link", { name: "1930" })).toHaveAttribute("href", "tel:1930");
    expect(within(alert).getByRole("link", { name: "cybercrime.gov.in" })).toHaveAttribute(
      "href",
      "https://cybercrime.gov.in/",
    );
    expect(within(alert).getByRole("link", { name: /1930 par call karein/ })).toHaveAttribute("href", "tel:1930");
    expect(within(alert).getByRole("link", { name: /cybercrime.gov.in kholiye/ })).toHaveAttribute(
      "href",
      "https://cybercrime.gov.in/",
    );
    // The notice is shown once, as an alert, not repeated inside the reply bubble.
    expect(screen.getAllByText(/National Cyber Crime Helpline/)).toHaveLength(1);
    expect(calls[0].body).toEqual({
      message: expect.stringContaining("UPI se mere account se 15,000 rupaye kat gaye"),
      language: "hinglish",
    });
    expect(CYBER_NOTICE).toContain("1930");
  });

  it("shows the summary, confirms with an explicit action, and shows the simulated ticket", async () => {
    const calls = mockApi({
      "POST /conversations": ok(turn(), 201),
      [`POST /conversations/${SID}/messages`]: [ok(summaryTurn()), ok(ticketTurn())],
    });
    render(<App />);
    const user = userEvent.setup();
    await user.type(composer(), "Meri gali ki light kharab hai{Enter}");
    await screen.findByText(/Yeh problem kis area/);
    await user.type(composer(), "Vijay Nagar, Indore{Enter}");

    const summary = await screen.findByRole("region", { name: /Aapki complaint/ });
    expect(within(summary).getByText("Vijay Nagar, Indore")).toBeInTheDocument();
    expect(within(summary).getByText("Kya yeh details sahi hain?")).toBeInTheDocument();
    expect(screen.queryByTestId("ticket-id")).not.toBeInTheDocument(); // nothing created yet

    await user.click(screen.getByRole("button", { name: "Haan, confirm karo" }));
    await waitFor(() => expect(calls).toHaveLength(3));
    expect(calls[2]).toEqual({ method: "POST", path: `/conversations/${SID}/messages`, body: { text: "yes" } });

    expect(await screen.findByTestId("ticket-id")).toHaveTextContent("SIM-SS-20251127-0007");
    expect(screen.getByTestId("ticket-disclaimer")).toHaveTextContent(TICKET_DISCLAIMER);
    expect(screen.getByText(/NAHI bheji gayi hai/)).toBeInTheDocument();
    expect(screen.getByText(/Simulated · Demo only/)).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument(); // conversation is over
  });

  it("shows what changed above the summary after a correction", async () => {
    const corrected = summaryTurn();
    corrected.reply = corrected.reply.replace(/^Dhanyavaad\./, "Update kar diya: Location ab Vijay Nagar, Bhopal hai.");
    mockApi({ "POST /conversations": ok(corrected, 201) });
    render(<App />);
    await userEvent.setup().type(composer(), "Location Indore nahi, Bhopal hai{Enter}");
    expect(await screen.findByTestId("summary-lead")).toHaveTextContent("Update kar diya: Location ab Vijay Nagar, Bhopal hai.");
    expect(screen.getByTestId("summary-lead")).not.toHaveTextContent("confirm karna chahta");
  });

  it("summary and ticket cards have unique heading ids", async () => {
    mockApi({
      "POST /conversations": ok(summaryTurn(), 201),
      [`POST /conversations/${SID}/messages`]: ok(summaryTurn()),
    });
    render(<App />);
    const user = userEvent.setup();
    await user.type(composer(), "Garbage not collected{Enter}");
    await screen.findByTestId("summary-card");
    await user.type(composer(), "repeat{Enter}");
    await waitFor(() => expect(screen.getAllByTestId("summary-card")).toHaveLength(2));
    const ids = [...document.querySelectorAll("[id]")].map((e) => e.id);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it("correct action sends a change request", async () => {
    const calls = mockApi({
      "POST /conversations": ok(summaryTurn(), 201),
      [`POST /conversations/${SID}/messages`]: ok(turn({ state: "review", actions: [] })),
    });
    render(<App />);
    const user = userEvent.setup();
    await user.type(composer(), "Garbage not collected in Koramangala, Bengaluru for 6 days{Enter}");
    await user.click(await screen.findByRole("button", { name: "Badalna hai" }));
    await waitFor(() => expect(calls.at(-1)?.body).toEqual({ text: "change" }));
  });

  it("cancel button calls the cancel endpoint and never creates a ticket", async () => {
    const cancelled = turn({ state: "cancelled", reply: "Koi ticket nahi bana.", question: null,
      actions: [{ id: "start_over", label: "Shuru se" }] });
    const calls = mockApi({
      "POST /conversations": ok(summaryTurn(), 201),
      [`POST /conversations/${SID}/cancel`]: ok(cancelled),
    });
    render(<App />);
    const user = userEvent.setup();
    await user.type(composer(), "Garbage not collected{Enter}");
    await user.click(await screen.findByRole("button", { name: "Cancel karo" }));
    expect(await screen.findByText("Koi ticket nahi bana.")).toBeInTheDocument();
    expect(calls.at(-1)).toEqual({ method: "POST", path: `/conversations/${SID}/cancel`, body: undefined });
    expect(screen.queryByTestId("ticket-id")).not.toBeInTheDocument();
  });

  it("shows a retry option when the server is unreachable", async () => {
    let attempt = 0;
    const calls = mockApi({ "POST /conversations": ok(turn(), 201) });
    const realFetch = globalThis.fetch;
    globalThis.fetch = (async (...args: Parameters<typeof fetch>) => {
      attempt++;
      if (attempt === 1) throw new TypeError("Failed to fetch");
      return realFetch(...args);
    }) as typeof fetch;
    render(<App />);
    const user = userEvent.setup();
    await user.type(composer(), "Street light kharab hai{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent(/connect nahi ho paaya/);
    expect(composer()).toHaveValue("Street light kharab hai"); // draft kept
    await user.click(screen.getByRole("button", { name: /Dobara try/ }));
    expect(await screen.findByText(/Yeh problem kis area/)).toBeInTheDocument();
    expect(calls).toHaveLength(1);
  });

  it("shows the server's message for a 409 (ticket still being created)", async () => {
    mockApi({
      "POST /conversations": ok(summaryTurn(), 201),
      [`POST /conversations/${SID}/messages`]: () => ({
        status: 409,
        body: { detail: "Your simulated ticket is still being created. Please try again in a moment." },
      }),
    });
    render(<App />);
    const user = userEvent.setup();
    await user.type(composer(), "Garbage not collected{Enter}");
    await user.click(await screen.findByRole("button", { name: "Haan, confirm karo" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("still being created");
  });
});

describe("reload and session recovery", () => {
  it("restores the conversation from the server after a reload, without speaking it again", async () => {
    const synth = installSynth();
    saveSession();
    const calls = mockApi({ [`GET /conversations/${SID}`]: ok(detail()) });
    render(<App />);
    expect(await screen.findByText("Meri gali ki light kharab hai")).toBeInTheDocument();
    expect(screen.getByText(/Yeh problem kis area ya ward mein hai/)).toBeInTheDocument();
    expect(calls).toEqual([{ method: "GET", path: `/conversations/${SID}`, body: undefined }]);
    expect(synth.spoken).toHaveLength(0);
  });

  it("restores the summary and confirm/correct/cancel actions", async () => {
    saveSession();
    const actions = summaryTurn().actions;
    mockApi({
      [`GET /conversations/${SID}`]: ok(
        detail({
          state: "awaiting_confirmation",
          current_field: null,
          collected: summaryTurn().summary!,
          messages: [
            { role: "citizen", text: "Street light kharab", created_at: "2025-11-27T10:00:00Z" },
            { role: "assistant", text: "Main aapki complaint confirm karna chahta hoon: ...", created_at: "2025-11-27T10:00:00Z",
              question: "Kya yeh details sahi hain?", safety_notices: [], actions },
          ],
        }),
      ),
    });
    render(<App />);
    expect(await screen.findByRole("region", { name: /Aapki complaint/ })).toBeInTheDocument();
    for (const a of actions) expect(screen.getByRole("button", { name: a.label })).toBeInTheDocument();
  });

  it("restores a completed ticket with the exact disclaimer", async () => {
    saveSession();
    const t = ticketTurn();
    mockApi({
      [`GET /conversations/${SID}`]: ok(
        detail({
          state: "completed",
          ticket: t.ticket,
          messages: [
            { role: "citizen", text: "haan", created_at: "2025-11-27T10:00:00Z" },
            { role: "assistant", text: t.reply, created_at: "2025-11-27T10:00:00Z", safety_notices: [], actions: [] },
          ],
        }),
      ),
    });
    render(<App />);
    expect(await screen.findByTestId("ticket-disclaimer")).toHaveTextContent(TICKET_DISCLAIMER);
  });

  it("restored safety notices are shown, but not re-announced as alerts", async () => {
    saveSession();
    mockApi({
      [`GET /conversations/${SID}`]: ok(
        detail({
          messages: [
            { role: "citizen", text: "UPI fraud", created_at: "2025-11-27T10:00:00Z" },
            { role: "assistant", text: `${CYBER_NOTICE}\n\nYeh kab hua?`, created_at: "2025-11-27T10:00:00Z",
              question: "Yeh kab hua?", safety_notices: [{ kind: "cyber_fraud", text: CYBER_NOTICE }], actions: [] },
          ],
        }),
      ),
    });
    render(<App />);
    expect(await screen.findByText(/National Cyber Crime Helpline/)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByText("Yeh kab hua?")).toBeInTheDocument();
  });

  it("starts fresh, with a notice, when the stored session no longer exists", async () => {
    saveSession();
    mockApi({ [`GET /conversations/${SID}`]: () => ({ status: 404, body: { detail: "not found" } }) });
    render(<App />);
    expect(await screen.findByText(/pichhli conversation nahi mili/)).toBeInTheDocument();
    expect(localStorage.getItem(STORAGE_KEY)).toBeNull();
    expect(screen.getByRole("button", { name: /UPI fraud/ })).toBeInTheDocument();
  });

  it("ignores sessions older than a day", () => {
    saveSession(SID, Date.now() - 25 * 60 * 60 * 1000);
    const calls = mockApi({});
    render(<App />);
    expect(calls).toHaveLength(0);
    expect(localStorage.getItem(STORAGE_KEY)).toBeNull();
  });

  it("New complaint forgets the stored session", async () => {
    saveSession();
    mockApi({ [`GET /conversations/${SID}`]: ok(detail()) });
    render(<App />);
    await userEvent.setup().click(await screen.findByRole("button", { name: "Nayi complaint" }));
    expect(localStorage.getItem(STORAGE_KEY)).toBeNull();
    expect(screen.getByRole("button", { name: /UPI fraud/ })).toBeInTheDocument();
  });
});

describe("speech playback controls", () => {
  it("speaks each reply, and offers replay, stop and mute", async () => {
    const synth = installSynth(["en-IN", "hi-IN"]);
    mockApi({
      "POST /conversations": ok(turn(), 201),
      [`POST /conversations/${SID}/messages`]: ok(turn({ reply: "Yeh problem kab se hai?", question: "Yeh problem kab se hai?" })),
    });
    render(<App />);
    const user = userEvent.setup();
    await user.type(composer(), "Street light kharab hai{Enter}");
    await screen.findByText(/Yeh problem kis area/);
    expect(synth.texts.join(" ")).toContain("Yeh problem kis area ya ward mein hai?");
    expect(synth.spoken[0].lang).toBe("en-IN"); // Hinglish replies use an Indian English voice

    await user.click(screen.getByRole("button", { name: /Bolna rokiye/ }));
    expect(screen.queryByRole("button", { name: /Bolna rokiye/ })).not.toBeInTheDocument();

    const before = synth.spoken.length;
    await user.click(screen.getByRole("button", { name: /Dobara suniye/ }));
    expect(synth.spoken.length).toBeGreaterThan(before);

    const mute = screen.getByRole("button", { name: /Awaaz band karein/ });
    await user.click(mute);
    expect(screen.getByRole("button", { name: /Awaaz chalu karein/ })).toHaveAttribute("aria-pressed", "true");
    const afterMute = synth.spoken.length;
    await user.type(composer(), "Vijay Nagar, Indore{Enter}");
    await screen.findByText("Yeh problem kab se hai?");
    expect(synth.spoken.length).toBe(afterMute);
    expect(localStorage.getItem("shikayat-saathi.muted")).toBe("true");
  });

  it("Hindi replies with no Hindi voice are shown as text with an explanation", async () => {
    const synth = installSynth(["en-US"]);
    mockApi({ "POST /conversations": ok(turn({ language: "hi", reply: "यह समस्या कहाँ है?", question: "यह समस्या कहाँ है?" }), 201) });
    render(<App />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("radio", { name: "हिन्दी" }));
    await user.type(composer(), "स्ट्रीट लाइट खराब है{Enter}");
    expect(await screen.findByText("यह समस्या कहाँ है?")).toBeInTheDocument();
    expect(synth.spoken).toHaveLength(0);
    expect(screen.getByText(/इस भाषा की आवाज़ नहीं है/)).toBeInTheDocument();
  });
});

describe("accessibility", () => {
  it("assistant replies are in a polite live log; controls are buttons with names", async () => {
    mockApi({ "POST /conversations": ok(turn(), 201) });
    render(<App />);
    await userEvent.setup().type(composer(), "Street light kharab hai{Enter}");
    const log = await screen.findByRole("log");
    expect(log).toHaveAttribute("aria-live", "polite");
    expect(within(log).getByText(/Yeh problem kis area/)).toBeInTheDocument();
    for (const b of screen.getAllByRole("button")) expect(b).toHaveAccessibleName();
  });

  it("every control is reachable by keyboard", async () => {
    installRecognition();
    render(<App />);
    const user = userEvent.setup();
    const reached = new Set<string>();
    for (let i = 0; i < 15; i++) {
      await user.tab();
      const el = document.activeElement as HTMLElement;
      reached.add(el.tagName === "TEXTAREA" ? "TEXTAREA" : (el.getAttribute("aria-label") ?? el.textContent ?? ""));
    }
    expect([...reached].some((n) => /Bolne ke liye dabaiye/.test(n))).toBe(true);
    expect([...reached].some((n) => /UPI fraud/.test(n))).toBe(true);
    expect([...reached]).toContain("TEXTAREA");
  });
});
