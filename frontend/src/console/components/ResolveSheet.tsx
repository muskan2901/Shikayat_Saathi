// "What did you do?" sheet: a citizen-visible note is required to resolve (03 §6).
import { useState } from "react";
import { useConsole } from "../context";
import { useI18n } from "../lib/i18n";
import { errorText } from "../ui/primitives";
import { button, Dialog, field } from "../../ui/kit";
import { CircleCheck, Phone } from "lucide-react";

export function ResolveSheet({ ticket, onClose, onDone }: { ticket: string; onClose: () => void; onDone: () => void }) {
  const { api } = useConsole();
  const { t } = useI18n();
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    if (!note.trim()) {
      setError("Write what was done. The citizen will hear this note.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.resolve(ticket, note.trim());
      onDone();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog labelledBy={`resolve-${ticket}`} onClose={onClose}>
      <div className="space-y-4">
        <div className="flex items-start gap-3">
          <span aria-hidden="true" className="grid size-10 shrink-0 place-items-center rounded-full bg-met-bg text-met-fg"><CircleCheck className="size-5" /></span>
          <div>
            <h2 id={`resolve-${ticket}`} className="text-lg font-bold">{t("resolve.title")}</h2>
            <p className="text-sm text-ink-soft">{t("resolve.preview")}</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {(["resolve.q1", "resolve.q2", "resolve.q3"] as const).map((k) => (
            <button key={k} type="button" aria-pressed={note === t(k)} className="min-h-11 rounded-full bg-white px-4 text-[15px] font-semibold text-ink ring-1 ring-inset ring-line-strong transition-colors hover:bg-slate-50 aria-pressed:bg-brand-50 aria-pressed:text-brand-800 aria-pressed:ring-brand-300" onClick={() => setNote(t(k))}>
              {t(k)}
            </button>
          ))}
        </div>
        <label htmlFor={`resolve-note-${ticket}`} className="sr-only">{t("resolve.placeholder")}</label>
        <textarea id={`resolve-note-${ticket}`} value={note} onChange={(e) => setNote(e.target.value)} rows={3} placeholder={t("resolve.placeholder")}
          className={`${field.textarea} text-[17px]`} />
        {note.trim() && (
          <p className="flex gap-2 rounded-xl bg-brand-50 p-3 text-sm ring-1 ring-inset ring-brand-100">
            <Phone aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-brand-700" />
            <span><span className="font-semibold">{t("resolve.preview")}</span> “{note.trim()}”</span>
          </p>
        )}
        {error && <p role="alert" className={field.error}>{error}</p>}
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <button type="button" className={button({ variant: "secondary", size: "lg" })} onClick={onClose}>{t("action.cancel")}</button>
          <button type="button" className={button({ variant: "success", size: "lg" })} disabled={busy} onClick={() => void submit()}><CircleCheck aria-hidden="true" className="size-5" />{busy ? "…" : t("resolve.confirm")}</button>
        </div>
      </div>
    </Dialog>
  );
}
