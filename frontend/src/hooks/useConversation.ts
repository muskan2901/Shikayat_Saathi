import { useCallback, useEffect, useRef, useState } from "react";
import { ACTION_MESSAGES, ApiError, api } from "../api/client";
import type {
  Action,
  ConversationDetail,
  ConversationState,
  ConversationTurn,
  Language,
  SafetyNotice,
  SummaryItem,
  Ticket,
} from "../api/types";

export const STORAGE_KEY = "shikayat-saathi.session";
const SESSION_TTL_MS = 24 * 60 * 60 * 1000; // a shared phone shouldn't keep showing yesterday's complaint

export type ChatMessage = {
  id: string;
  role: "citizen" | "assistant";
  text: string;
  safety: SafetyNotice[];
  question?: string | null;
  summary?: SummaryItem[] | null;
  ticket?: Ticket | null;
  /** True for replies received in this page view (announced as alerts); false for restored history. */
  live?: boolean;
};

export type ConversationView = {
  sessionId: string | null;
  state: ConversationState | null;
  language: Language | null;
  messages: ChatMessage[];
  actions: Action[];
  optional: boolean;
};

type Failure = { kind: "network" | "conflict" | "other"; message: string; retry: () => void };

const EMPTY: ConversationView = { sessionId: null, state: null, language: null, messages: [], actions: [], optional: false };

let seq = 0;
const nextId = () => `m${Date.now()}-${seq++}`;

/** The reply text with the safety notices removed (they are rendered separately, as alerts). */
export function bodyWithoutSafety(reply: string, safety: SafetyNotice[]): string {
  let body = reply;
  for (const n of safety) body = body.replace(n.text, "");
  return body.trim();
}

function saveSession(id: string) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ id, savedAt: Date.now() }));
  } catch {
    /* storage unavailable (private mode): the conversation still works, it just won't survive reload */
  }
}

export function loadSessionId(): string | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const { id, savedAt } = JSON.parse(raw) as { id?: string; savedAt?: number };
    if (!id || !/^[0-9a-f]{32}$/.test(id) || !savedAt || Date.now() - savedAt > SESSION_TTL_MS) {
      localStorage.removeItem(STORAGE_KEY);
      return null;
    }
    return id;
  } catch {
    return null;
  }
}

function clearSession() {
  try {
    localStorage.removeItem(STORAGE_KEY);
  } catch {
    /* ignore */
  }
}

function fromDetail(d: ConversationDetail): ConversationView {
  const messages: ChatMessage[] = d.messages.map((m, i) => ({
    id: `h${i}`,
    role: m.role,
    text: m.role === "assistant" ? bodyWithoutSafety(m.text, m.safety_notices ?? []) : m.text,
    safety: m.safety_notices ?? [],
    question: m.question ?? null,
    live: false,
  }));
  const lastAssistant = [...d.messages].reverse().find((m) => m.role === "assistant");
  const last = [...messages].reverse().find((m) => m.role === "assistant");
  if (last && d.state === "awaiting_confirmation") last.summary = d.collected;
  if (last && d.state === "completed") last.ticket = d.ticket;
  return {
    sessionId: d.session_id,
    state: d.state,
    language: d.language,
    messages,
    actions: lastAssistant?.actions ?? [],
    optional: (lastAssistant?.actions ?? []).some((a) => a.id === "skip"),
  };
}

type Options = {
  /** Called with each new assistant reply (not for history restored after reload). */
  onReply?: (turn: ConversationTurn) => void;
};

export function useConversation({ onReply }: Options = {}) {
  const [view, setView] = useState<ConversationView>(EMPTY);
  const [busy, setBusy] = useState(false);
  const [restoring, setRestoring] = useState(() => loadSessionId() !== null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [expired, setExpired] = useState(false);
  const onReplyRef = useRef(onReply);
  onReplyRef.current = onReply;
  const viewRef = useRef(view);
  viewRef.current = view;

  // Recover the conversation after a reload.
  useEffect(() => {
    const id = loadSessionId();
    if (!id) return;
    let alive = true;
    api
      .getConversation(id)
      .then((d) => alive && setView(fromDetail(d)))
      .catch((e: unknown) => {
        if (!alive) return;
        if (e instanceof ApiError && (e.status === 404 || e.status === 422)) {
          clearSession();
          setExpired(true);
        } else {
          setFailure({ kind: "network", message: "network", retry: () => window.location.reload() });
        }
      })
      .finally(() => alive && setRestoring(false));
    return () => {
      alive = false;
    };
  }, []);

  const applyTurn = useCallback((turn: ConversationTurn, citizenText: string | null) => {
    saveSession(turn.session_id);
    setView((v) => {
      const messages = [...v.messages];
      if (citizenText !== null) messages.push({ id: nextId(), role: "citizen", text: citizenText, safety: [] });
      messages.push({
        id: nextId(),
        role: "assistant",
        text: bodyWithoutSafety(turn.reply, turn.safety_notices),
        safety: turn.safety_notices,
        question: turn.question,
        summary: turn.summary,
        ticket: turn.ticket,
        live: true,
      });
      return {
        sessionId: turn.session_id,
        state: turn.state,
        language: turn.language,
        messages,
        actions: turn.actions,
        optional: turn.optional,
      };
    });
    onReplyRef.current?.(turn);
  }, []);

  const run = useCallback(
    async (call: () => Promise<ConversationTurn>, citizenText: string | null, again: () => void) => {
      setBusy(true);
      setFailure(null);
      try {
        applyTurn(await call(), citizenText);
        return true;
      } catch (e: unknown) {
        if (e instanceof ApiError && e.status === 404) {
          clearSession();
          setView(EMPTY);
          setExpired(true);
        } else if (e instanceof ApiError && e.status === 409) {
          setFailure({ kind: "conflict", message: e.detail, retry: again });
        } else if (e instanceof ApiError && e.status === 0) {
          setFailure({ kind: "network", message: "network", retry: again });
        } else {
          setFailure({ kind: "other", message: e instanceof Error ? e.message : String(e), retry: again });
        }
        return false;
      } finally {
        setBusy(false);
      }
    },
    [applyTurn],
  );

  /** Send citizen text. Starts a conversation (in `language`) if none exists. */
  const send = useCallback(
    (text: string, language: Language, shown: string = text): Promise<boolean> => {
      const clean = text.trim();
      if (!clean) return Promise.resolve(false);
      const id = viewRef.current.sessionId;
      const again = () => void send(text, language, shown);
      setExpired(false);
      if (!id) return run(() => api.startConversation({ message: clean, language }), shown, again);
      return run(() => api.sendMessage(id, clean), shown, again);
    },
    [run],
  );

  const act = useCallback(
    (action: Action, language: Language): Promise<boolean> => {
      const id = viewRef.current.sessionId;
      if (!id) return Promise.resolve(false);
      if (action.id === "cancel") {
        return run(() => api.cancelConversation(id), action.label, () => void act(action, language));
      }
      const text = ACTION_MESSAGES[action.id];
      if (!text) return Promise.resolve(false);
      return send(text, language, action.label);
    },
    [run, send],
  );

  /** Forget this conversation on this device and start fresh. The server keeps the record. */
  const reset = useCallback(() => {
    clearSession();
    setView(EMPTY);
    setFailure(null);
    setExpired(false);
  }, []);

  return { view, busy, restoring, failure, expired, send, act, reset, dismissFailure: () => setFailure(null) };
}
