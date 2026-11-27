import type { ConversationDetail, ConversationTurn, Language } from "./types";

export type Health = {
  status: "ok" | "degraded";
  app: string;
  version: string;
  database: "ok" | "error";
  ai_provider: string;
  simulated: boolean;
};

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(`API ${status}: ${detail}`);
    this.status = status;
    this.detail = detail;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      headers: { "Content-Type": "application/json" },
      ...init,
    });
  } catch {
    throw new ApiError(0, "network");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") detail = body.detail;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

const post = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

/**
 * Action buttons send a plain citizen message that the conversation engine already understands.
 * The engine decides what it means; the UI only supplies an unambiguous phrase.
 * ("cancel" uses the dedicated endpoint instead.)
 */
export const ACTION_MESSAGES: Record<string, string> = {
  confirm: "yes",
  correct: "change",
  skip: "skip",
  start_over: "start over",
  day_past: "yesterday",
  day_future: "tomorrow",
  "category:municipal": "municipal",
  "category:electricity": "electricity",
  "category:cyber_fraud": "cyber fraud",
  "category:consumer": "consumer",
};

export const api = {
  health: () => request<Health>("/health"),
  startConversation: (body: { message?: string; language?: Language }) =>
    post<ConversationTurn>("/conversations", body),
  sendMessage: (sessionId: string, text: string) =>
    post<ConversationTurn>(`/conversations/${sessionId}/messages`, { text }),
  getConversation: (sessionId: string) => request<ConversationDetail>(`/conversations/${sessionId}`),
  cancelConversation: (sessionId: string) => post<ConversationTurn>(`/conversations/${sessionId}/cancel`),
};
