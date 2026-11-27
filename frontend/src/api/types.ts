// Mirrors backend/app/schemas.py. Keep in sync with the API; no business logic here.

export type Language = "en" | "hi" | "hinglish";
export type Category = "municipal" | "electricity" | "cyber_fraud" | "consumer";
export type Priority = "low" | "medium" | "high" | "critical";
export type ConversationState =
  | "initial"
  | "collecting"
  | "review"
  | "awaiting_confirmation"
  | "completed"
  | "cancelled";

export type SafetyKind = "hazard" | "emergency" | "cyber_fraud" | "sensitive";

export type SafetyNotice = { kind: SafetyKind; text: string };
export type Action = { id: string; label: string };
export type SummaryItem = { field: string; label: string; value: string };

export const TICKET_DISCLAIMER =
  "This is a simulated ticket created for the Shikayat Saathi demo. Your complaint has NOT been submitted to any government department.";

export type Ticket = {
  ticket_id: string;
  category: Category;
  category_label: string;
  priority: Priority;
  priority_label: string;
  summary: string;
  next_steps: string[];
  simulated: true;
  disclaimer: typeof TICKET_DISCLAIMER;
  disclaimer_localized: string;
};

export type ConversationTurn = {
  session_id: string;
  state: ConversationState;
  category: Category | null;
  language: Language;
  reply: string;
  question: string | null;
  current_field: string | null;
  optional: boolean;
  safety_notices: SafetyNotice[];
  actions: Action[];
  summary: SummaryItem[] | null;
  ticket: Ticket | null;
  error: string | null;
};

export type ConversationMessage = {
  role: "citizen" | "assistant";
  text: string;
  created_at: string;
  question?: string | null;
  safety_notices?: SafetyNotice[];
  actions?: Action[];
};

export type ConversationDetail = {
  session_id: string;
  state: ConversationState;
  category: Category | null;
  language: Language;
  current_field: string | null;
  collected: SummaryItem[];
  messages: ConversationMessage[];
  ticket: Ticket | null;
  created_at: string;
  updated_at: string;
};
