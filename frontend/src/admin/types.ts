// Mirrors backend/app/schemas.py (admin side).
import type { Category, Language, Priority } from "../api/types";

export type Status = "new" | "acknowledged" | "in_progress" | "escalated" | "resolved" | "rejected" | "closed";
export const STATUSES: Status[] = ["new", "acknowledged", "in_progress", "escalated", "resolved", "rejected", "closed"];
export const CATEGORIES: Category[] = ["municipal", "electricity", "cyber_fraud", "consumer"];
export const PRIORITIES: Priority[] = ["critical", "high", "medium", "low"];

export type Complaint = {
  id: number;
  ticket_id: string;
  category: Category;
  subcategory: string | null;
  description: string;
  citizen_name: string;
  phone: string | null;
  location: string;
  ward: string | null;
  language: Language;
  priority: Priority;
  priority_source: "rules" | "admin";
  status: Status;
  incident_at: string | null;
  created_at: string;
  updated_at: string;
  simulated: true;
  disclaimer: string;
  allowed_transitions: Status[];
};

export type ComplaintPage = { items: Complaint[]; total: number; limit: number; offset: number };

export type StatusEvent = {
  id: number;
  complaint_id: number;
  old_status: Status | null;
  new_status: Status;
  note: string | null;
  changed_at: string;
  changed_by: string;
};

export type PriorityEvent = {
  id: number;
  complaint_id: number;
  old_priority: Priority;
  new_priority: Priority;
  old_source: "rules" | "admin";
  reason: string;
  changed_at: string;
  changed_by: string;
};

export type Stats = {
  total: number;
  by_status: Record<Status, number>;
  by_category: Record<Category, number>;
  by_priority: Record<Priority, number>;
  open_critical: number;
  simulated: true;
};

export const DRAFT_BANNER = "DRAFT — NOT SENT TO ANY GOVERNMENT DEPARTMENT";

export type EscalationDraft = {
  complaint_id: number;
  ticket_id: string;
  subject: string;
  recipient: string;
  requested_action: string;
  body: string;
  generated_at: string;
  draft: true;
  sent: false;
  disclaimer: typeof DRAFT_BANNER;
};

export type ComplaintFilters = {
  q?: string;
  category?: Category | "";
  status?: Status | "";
  priority?: Priority | "";
  limit: number;
  offset: number;
};
