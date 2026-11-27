import { useEffect, useId, useState } from "react";
import type { Priority } from "../api/types";
import { useAdmin } from "./AdminApp";
import { AdminApiError } from "./api";
import {
  CATEGORY_LABEL,
  LANGUAGE_LABEL,
  PRIORITY_LABEL,
  PriorityBadge,
  STATUS_LABEL,
  SourceBadge,
  StatusBadge,
  formatDateTime,
  subcategoryLabel,
} from "./format";
import { Link } from "./router";
import { ErrorBox, Loading } from "./States";
import { type Complaint, type EscalationDraft, PRIORITIES, type Status } from "./types";
import { useAsync } from "./useAsync";

const errText = (e: unknown) => (e instanceof AdminApiError ? e.detail : e instanceof Error ? e.message : String(e));
const field = "w-full rounded-lg border-2 border-slate-300 bg-white px-3 py-2 focus:border-indigo-600";
const primary = "min-h-11 rounded-lg bg-indigo-700 px-4 font-semibold text-white hover:bg-indigo-800 disabled:bg-slate-400";

function Panel({ title, children, id }: { title: string; children: React.ReactNode; id: string }) {
  return (
    <section aria-labelledby={id} className="rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
      <h2 id={id} className="mb-3 text-lg font-bold">{title}</h2>
      {children}
    </section>
  );
}

// ---------------------------------------------------------------- status

function StatusForm({ complaint, onDone }: { complaint: Complaint; onDone: (msg: string) => void }) {
  const { api } = useAdmin();
  const options = complaint.allowed_transitions; // from the backend's transition rules
  const [next, setNext] = useState<Status | "">("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const id = useId();

  useEffect(() => {
    setNext("");
    setNote("");
    setError(null);
  }, [complaint.status]);

  if (options.length === 0) {
    return <p className="text-slate-700">{STATUS_LABEL[complaint.status]} is final. No further status changes are allowed.</p>;
  }

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!next) return setError("Choose a new status.");
    if (note.trim().length < 3) return setError("Add a note explaining the change (at least 3 characters).");
    setBusy(true);
    setError(null);
    try {
      await api.updateStatus(complaint.id, next, note.trim());
      onDone(`Status changed to ${STATUS_LABEL[next]}.`);
    } catch (err) {
      setError(errText(err)); // e.g. 409 if someone else changed it first
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-3" noValidate>
      <div className="space-y-1">
        <label htmlFor={`${id}-status`} className="block font-semibold">New status</label>
        <select id={`${id}-status`} value={next} onChange={(e) => setNext(e.target.value as Status)} className={field}>
          <option value="">Choose…</option>
          {options.map((s) => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}
        </select>
      </div>
      <div className="space-y-1">
        <label htmlFor={`${id}-note`} className="block font-semibold">Note (required)</label>
        <textarea id={`${id}-note`} rows={2} value={note} maxLength={500} onChange={(e) => setNote(e.target.value)}
                  className={field} placeholder="Why is the status changing?" />
      </div>
      {error && <p role="alert" className="rounded-lg bg-red-50 p-2 text-sm text-red-900 ring-1 ring-red-300">{error}</p>}
      <button type="submit" disabled={busy} className={primary}>{busy ? "Saving…" : "Update status"}</button>
    </form>
  );
}

// ---------------------------------------------------------------- priority

function PriorityForm({ complaint, onDone }: { complaint: Complaint; onDone: (msg: string) => void }) {
  const { api } = useAdmin();
  const [next, setNext] = useState<Priority | "">("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const id = useId();

  useEffect(() => {
    setNext("");
    setReason("");
  }, [complaint.priority]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!next) return setError("Choose a priority.");
    if (reason.trim().length < 3) return setError("Give a reason for the override (at least 3 characters).");
    setBusy(true);
    setError(null);
    try {
      await api.overridePriority(complaint.id, next, reason.trim());
      onDone(`Priority changed to ${PRIORITY_LABEL[next]}.`);
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-3" noValidate>
      <p className="flex flex-wrap items-center gap-2">
        Current: <PriorityBadge priority={complaint.priority} /> <SourceBadge source={complaint.priority_source} />
      </p>
      <div className="space-y-1">
        <label htmlFor={`${id}-priority`} className="block font-semibold">Override priority</label>
        <select id={`${id}-priority`} value={next} onChange={(e) => setNext(e.target.value as Priority)} className={field}>
          <option value="">Choose…</option>
          {PRIORITIES.filter((p) => p !== complaint.priority).map((p) => <option key={p} value={p}>{PRIORITY_LABEL[p]}</option>)}
        </select>
      </div>
      <div className="space-y-1">
        <label htmlFor={`${id}-reason`} className="block font-semibold">Reason (required)</label>
        <textarea id={`${id}-reason`} rows={2} value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)}
                  className={field} placeholder="Why should the rule-based priority change?" />
      </div>
      {error && <p role="alert" className="rounded-lg bg-red-50 p-2 text-sm text-red-900 ring-1 ring-red-300">{error}</p>}
      <button type="submit" disabled={busy} className={primary}>{busy ? "Saving…" : "Override priority"}</button>
    </form>
  );
}

// ---------------------------------------------------------------- escalation draft

function EscalationPanel({ complaint }: { complaint: Complaint }) {
  const { api } = useAdmin();
  const [draft, setDraft] = useState<EscalationDraft | null>(null);
  const [recipient, setRecipient] = useState("");
  const [action, setAction] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const id = useId();

  const generate = async () => {
    setBusy(true);
    setError(null);
    setCopied(false);
    try {
      setDraft(await api.escalationDraft(complaint.id, {
        recipient: recipient.trim() || undefined,
        requested_action: action.trim() || undefined,
      }));
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  };

  const copy = async () => {
    if (!draft) return;
    try {
      await navigator.clipboard.writeText(draft.body);
      setCopied(true);
    } catch {
      setError("Copy failed. Select the text and copy it manually.");
    }
  };

  const download = () => {
    if (!draft) return;
    const url = URL.createObjectURL(new Blob([draft.body], { type: "text/plain;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `DRAFT-${draft.ticket_id}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-700">
        Generates a formal letter for review. Nothing is sent, emailed or submitted.
      </p>
      <details className="rounded-lg bg-slate-50 p-3">
        <summary className="cursor-pointer font-semibold">Customise (optional)</summary>
        <div className="mt-3 space-y-3">
          <div className="space-y-1">
            <label htmlFor={`${id}-to`} className="block text-sm font-semibold">Recipient</label>
            <textarea id={`${id}-to`} rows={2} value={recipient} onChange={(e) => setRecipient(e.target.value)} className={field}
                      placeholder="Leave empty for a placeholder by category" />
          </div>
          <div className="space-y-1">
            <label htmlFor={`${id}-action`} className="block text-sm font-semibold">Requested action</label>
            <textarea id={`${id}-action`} rows={2} value={action} onChange={(e) => setAction(e.target.value)} className={field}
                      placeholder="Leave empty for a suggested action" />
          </div>
        </div>
      </details>
      <button type="button" onClick={generate} disabled={busy} className={primary}>
        {busy ? "Generating…" : draft ? "Regenerate draft" : "Generate escalation draft"}
      </button>
      {error && <p role="alert" className="rounded-lg bg-red-50 p-2 text-sm text-red-900 ring-1 ring-red-300">{error}</p>}
      {draft && (
        <article aria-label="Escalation draft" className="overflow-hidden rounded-xl ring-2 ring-red-700">
          <p className="bg-red-700 px-4 py-2 text-center font-bold tracking-wide text-white" data-testid="draft-banner">
            {draft.disclaimer}
          </p>
          <div className="space-y-2 p-4">
            <p className="font-semibold">{draft.subject}</p>
            <pre className="max-h-[32rem] overflow-auto whitespace-pre-wrap rounded-lg bg-slate-50 p-3 font-serif text-sm leading-relaxed text-slate-900"
                 data-testid="draft-body" tabIndex={0}>
              {draft.body}
            </pre>
            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={copy} className="min-h-10 rounded-lg px-3 font-semibold ring-1 ring-slate-400">
                {copied ? "Copied" : "Copy text"}
              </button>
              <button type="button" onClick={download} className="min-h-10 rounded-lg px-3 font-semibold ring-1 ring-slate-400">
                Download .txt
              </button>
            </div>
          </div>
        </article>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- page

export function ComplaintDetailPage({ id }: { id: number }) {
  const { api } = useAdmin();
  const data = useAsync(
    () => Promise.all([api.get(id), api.history(id), api.priorityHistory(id)]),
    [api, id],
  );
  const [notice, setNotice] = useState<string | null>(null);

  const done = (msg: string) => {
    setNotice(msg);
    data.reload(); // fetch complaint and both histories again from the server
  };

  if (data.loading && !data.data) return <Loading label="Loading complaint…" />;
  if (data.error) {
    const notFound = data.error instanceof AdminApiError && data.error.status === 404;
    return (
      <div className="space-y-3">
        {notFound ? <p className="text-lg font-semibold">Complaint {id} was not found.</p> : <ErrorBox error={data.error} onRetry={data.reload} />}
        <Link to="/admin/complaints" className="font-semibold text-indigo-800 underline">← Back to complaints</Link>
      </div>
    );
  }
  if (!data.data) return null;
  const [c, history, priorityHistory] = data.data;

  const facts: [string, React.ReactNode][] = [
    ["Category", CATEGORY_LABEL[c.category]],
    ["Subcategory", subcategoryLabel(c.subcategory)],
    ["Citizen name", c.citizen_name],
    ["Phone", c.phone ?? "Not provided"],
    ["Location", c.location],
    ["Ward", c.ward ?? "—"],
    ["Language", LANGUAGE_LABEL[c.language]],
    ["Incident time", c.incident_at ? formatDateTime(c.incident_at) : "—"],
    ["Created", formatDateTime(c.created_at)],
    ["Last updated", formatDateTime(c.updated_at)],
  ];

  return (
    <div className="space-y-4">
      <Link to="/admin/complaints" className="text-sm font-semibold text-indigo-800 underline">← All complaints</Link>
      <header className="flex flex-wrap items-center gap-3">
        <h1 className="font-mono text-2xl font-bold">{c.ticket_id}</h1>
        <StatusBadge status={c.status} />
        <PriorityBadge priority={c.priority} />
        <SourceBadge source={c.priority_source} />
      </header>
      <p role="note" className="rounded-lg bg-amber-100 p-3 font-semibold text-amber-950 ring-1 ring-amber-300" data-testid="complaint-disclaimer">
        {c.disclaimer}
      </p>
      {notice && <p role="status" className="rounded-lg bg-emerald-50 p-3 text-emerald-900 ring-1 ring-emerald-300">{notice}</p>}

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <Panel title="Description" id="desc-title">
            <p className="whitespace-pre-wrap leading-relaxed" data-testid="description">{c.description}</p>
          </Panel>
          <Panel title="Details" id="facts-title">
            <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
              {facts.map(([k, v]) => (
                <div key={k}>
                  <dt className="text-sm text-slate-700">{k}</dt>
                  <dd className="font-medium break-words">{v}</dd>
                </div>
              ))}
            </dl>
          </Panel>
          <Panel title="Status history" id="history-title">
            <ol className="space-y-3 border-l-2 border-slate-200 pl-4" data-testid="status-history">
              {history.map((h) => (
                <li key={h.id}>
                  <p className="flex flex-wrap items-center gap-2 font-medium">
                    {h.old_status ? <><StatusBadge status={h.old_status} /> <span aria-label="changed to">→</span></> : <span>Created as</span>}
                    <StatusBadge status={h.new_status} />
                  </p>
                  <p className="text-sm text-slate-700">{formatDateTime(h.changed_at)} · by {h.changed_by}</p>
                  {h.note && <p className="mt-1">{h.note}</p>}
                </li>
              ))}
            </ol>
          </Panel>
          <Panel title="Priority history" id="phistory-title">
            {priorityHistory.length === 0 ? (
              <p className="text-slate-700">Priority was set by the rules and has not been overridden.</p>
            ) : (
              <ol className="space-y-3" data-testid="priority-history">
                {priorityHistory.map((p) => (
                  <li key={p.id}>
                    <p className="flex flex-wrap items-center gap-2">
                      <PriorityBadge priority={p.old_priority} /> <span aria-label="changed to">→</span>
                      <PriorityBadge priority={p.new_priority} />
                    </p>
                    <p className="text-sm text-slate-700">{formatDateTime(p.changed_at)} · by {p.changed_by}</p>
                    <p className="mt-1">Reason: {p.reason}</p>
                  </li>
                ))}
              </ol>
            )}
          </Panel>
        </div>
        <div className="space-y-4">
          <Panel title="Update status" id="status-title"><StatusForm complaint={c} onDone={done} /></Panel>
          <Panel title="Priority" id="priority-title"><PriorityForm complaint={c} onDone={done} /></Panel>
          <Panel title="Escalation draft" id="draft-title"><EscalationPanel complaint={c} /></Panel>
        </div>
      </div>
    </div>
  );
}
