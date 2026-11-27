/* A fake backend for component tests. Responses follow backend/app/schemas.py. */
import { vi } from "vitest";
import { TICKET_DISCLAIMER, type ConversationDetail, type ConversationTurn } from "../api/types";

export const SID = "0123456789abcdef0123456789abcdef";

export function turn(overrides: Partial<ConversationTurn> = {}): ConversationTurn {
  return {
    session_id: SID,
    state: "collecting",
    category: "municipal",
    language: "hinglish",
    reply: "Samajh gaya, yeh municipal complaint hai.\n\nYeh problem kis area ya ward mein hai? Shehar ka naam bhi bataiye.",
    question: "Yeh problem kis area ya ward mein hai? Shehar ka naam bhi bataiye.",
    current_field: "location",
    optional: false,
    safety_notices: [],
    actions: [],
    summary: null,
    ticket: null,
    error: null,
    ...overrides,
  };
}

export const CYBER_NOTICE =
  "Turant action lijiye: National Cyber Crime Helpline 1930 par call kijiye aur https://cybercrime.gov.in/ par report kijiye.";

export function cyberTurn(): ConversationTurn {
  return turn({
    category: "cyber_fraud",
    current_field: "incident_at",
    safety_notices: [{ kind: "cyber_fraud", text: CYBER_NOTICE }],
    reply: `${CYBER_NOTICE}\n\nSamajh gaya, yeh cyber fraud complaint hai.\n\nYeh kab hua?`,
    question: "Yeh kab hua?",
  });
}

export function summaryTurn(): ConversationTurn {
  return turn({
    state: "awaiting_confirmation",
    current_field: null,
    // Same shape as the backend: statements, intro, label lines, hint, question.
    reply:
      "Dhanyavaad.\n\nMain aapki complaint confirm karna chahta hoon:\n\nCategory: Municipal\nProblem: Street light kharab\n" +
      "Location: Vijay Nagar, Indore\nKab se: 1 mahina\n\nSimulated ticket banane ke liye 'haan' bolein.\n\nKya yeh details sahi hain?",
    question: "Kya yeh details sahi hain?",
    summary: [
      { field: "category", label: "Category", value: "Municipal" },
      { field: "issue_type", label: "Problem", value: "Street light kharab" },
      { field: "location", label: "Location", value: "Vijay Nagar, Indore" },
      { field: "duration", label: "Kab se", value: "1 mahina" },
    ],
    actions: [
      { id: "confirm", label: "Haan, confirm karo" },
      { id: "correct", label: "Badalna hai" },
      { id: "cancel", label: "Cancel karo" },
    ],
  });
}

export function ticketTurn(): ConversationTurn {
  return turn({
    state: "completed",
    current_field: null,
    question: null,
    reply: `Aapka simulated ticket ban gaya hai.\n\nTicket ID: SIM-SS-20251127-0007\n\n${TICKET_DISCLAIMER}`,
    ticket: {
      ticket_id: "SIM-SS-20251127-0007",
      category: "municipal",
      category_label: "Municipal",
      priority: "medium",
      priority_label: "Medium",
      summary: "Street light kharab, Vijay Nagar, Indore, 1 mahina",
      next_steps: ["Official complaint ke liye https://pgportal.gov.in/ use kijiye."],
      simulated: true,
      disclaimer: TICKET_DISCLAIMER,
      disclaimer_localized:
        "Yeh Shikayat Saathi demo ke liye banaya gaya simulated ticket hai. Aapki complaint kisi bhi sarkari vibhag ko NAHI bheji gayi hai.",
    },
  });
}

export function detail(overrides: Partial<ConversationDetail> = {}): ConversationDetail {
  return {
    session_id: SID,
    state: "collecting",
    category: "municipal",
    language: "hinglish",
    current_field: "location",
    collected: [],
    messages: [
      { role: "citizen", text: "Meri gali ki light kharab hai", created_at: "2025-11-27T10:00:00Z" },
      {
        role: "assistant",
        text: "Yeh problem kis area ya ward mein hai? Shehar ka naam bhi bataiye.",
        created_at: "2025-11-27T10:00:00Z",
        question: "Yeh problem kis area ya ward mein hai? Shehar ka naam bhi bataiye.",
        safety_notices: [],
        actions: [],
      },
    ],
    ticket: null,
    created_at: "2025-11-27T10:00:00Z",
    updated_at: "2025-11-27T10:00:00Z",
    ...overrides,
  };
}

type Handler = (body: unknown) => { status?: number; body: unknown };
export type Call = { method: string; path: string; body: unknown };

/** Install fetch returning queued responses per "METHOD /path". Returns the call log. */
export function mockApi(routes: Record<string, Handler | Handler[]>) {
  const calls: Call[] = [];
  const queues = Object.fromEntries(
    Object.entries(routes).map(([k, v]) => [k, Array.isArray(v) ? [...v] : v]),
  ) as Record<string, Handler | Handler[]>;
  const fetchMock = vi.fn(async (input: string, init?: RequestInit) => {
    const method = (init?.method ?? "GET").toUpperCase();
    const path = input.replace(/^\/api/, "");
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ method, path, body });
    const key = `${method} ${path}`;
    const entry = queues[key];
    const handler = Array.isArray(entry) ? (entry.length > 1 ? entry.shift() : entry[0]) : entry;
    if (!handler) return new Response(JSON.stringify({ detail: `no mock for ${key}` }), { status: 500 });
    const { status = 200, body: resBody } = handler(body);
    return new Response(JSON.stringify(resBody), { status, headers: { "Content-Type": "application/json" } });
  });
  vi.stubGlobal("fetch", fetchMock);
  return calls;
}

export const ok = (body: unknown, status = 200): Handler => () => ({ status, body });
