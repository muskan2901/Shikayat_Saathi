// ⌘K / Ctrl+K command menu: jump to a page or quick view, open a ticket by id, or search complaints.
import { ArrowRight, CornerDownLeft, FileSearch, Hash, Languages, LogOut, Search, TriangleAlert, type LucideIcon } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useConsole } from "../context";
import { EMPTY_FILTERS } from "../lib/filters";
import { isFullTicket, isTicketSuffix, normalizeQuery } from "../lib/l10n";
import { useI18n } from "../lib/i18n";
import { navFor, navigate } from "../router";
import { cx } from "../../ui/kit";

type Item = { id: string; group: string; label: string; hint?: string; icon: LucideIcon; run: () => void };

export function CommandMenu({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { api, me, logout } = useConsole();
  const { t, lang, setLang } = useI18n();
  const [q, setQ] = useState("");
  const [active, setActive] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLUListElement>(null);

  useEffect(() => {
    if (!open) return;
    setQ("");
    setActive(0);
    const prev = document.activeElement as HTMLElement | null;
    window.setTimeout(() => input.current?.focus(), 0);
    return () => prev?.focus?.();
  }, [open]);

  const items = useMemo<Item[]>(() => {
    const go = (to: string) => () => {
      onClose();
      navigate(to);
    };
    // Accepts a full id, the 6-character suffix, the spoken form "H B M Z C 9", or a pasted SMS containing the id.
    const term = normalizeQuery(q);
    const out: Item[] = [];
    if (term && isFullTicket(term)) out.push({ id: "ticket", group: "Ticket", label: `Open ${term}`, icon: Hash, run: go(`/admin/complaints/${encodeURIComponent(term)}`) });
    else if (term && isTicketSuffix(term))
      out.push({
        id: "ticket",
        group: "Ticket",
        label: `Open the ticket ending ${term.toUpperCase()}`,
        icon: Hash,
        run: () => {
          onClose();
          // One match opens it directly; otherwise show the matches in the queue.
          api
            .complaints({ ...EMPTY_FILTERS, q: term.toUpperCase() }, 2)
            .then((r) => navigate(r.total === 1 ? `/admin/complaints/${encodeURIComponent(r.items[0].ticket_id)}` : `/admin/complaints?q=${encodeURIComponent(term.toUpperCase())}`))
            .catch((e: unknown) => {
              console.warn(`Ticket lookup for ${term} failed; showing the search results instead.`, e);
              navigate(`/admin/complaints?q=${encodeURIComponent(term.toUpperCase())}`);
            });
        },
      });
    if (term) out.push({ id: "search", group: "Search", label: `Search complaints for “${term}”`, icon: FileSearch, run: go(`/admin/complaints?q=${encodeURIComponent(term)}`) });
    for (const n of navFor(me)) out.push({ id: `nav-${n.key}`, group: "Go to", label: t(n.label), icon: n.icon, run: go(n.to) });
    out.push(
      { id: "v-breached", group: "Quick views", label: "Breached complaints", icon: TriangleAlert, run: go("/admin/complaints?sla=breached") },
      { id: "v-today", group: "Quick views", label: "Due today", icon: ArrowRight, run: go("/admin/complaints?sla=due_today") },
      { id: "v-new", group: "Quick views", label: "New complaints", icon: ArrowRight, run: go("/admin/complaints?status=new") },
      { id: "v-mine", group: "Quick views", label: "Assigned to me", icon: ArrowRight, run: go("/admin/complaints?assigned=me") },
      { id: "lang", group: "Preferences", label: lang === "hi" ? "Switch to English" : "हिंदी में बदलें", icon: Languages, run: () => { setLang(lang === "hi" ? "en" : "hi"); onClose(); } },
      { id: "logout", group: "Preferences", label: t("nav.logout"), icon: LogOut, run: () => { onClose(); logout(); } },
    );
    if (!term) return out;
    const lc = q.trim().toLowerCase();
    return out.filter((i) => i.id === "search" || i.id === "ticket" || i.label.toLowerCase().includes(lc));
  }, [q, me, t, lang, setLang, logout, onClose, api]);

  useEffect(() => setActive(0), [q]);
  useEffect(() => {
    list.current?.querySelector<HTMLElement>(`[data-index="${active}"]`)?.scrollIntoView?.({ block: "nearest" });
  }, [active]);

  if (!open) return null;
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") onClose();
    else if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(items.length - 1, a + 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(0, a - 1)); }
    else if (e.key === "Enter") { e.preventDefault(); items[active]?.run(); }
  };
  let lastGroup = "";
  return (
    <div className="fixed inset-0 z-[60] flex animate-fade-in items-start justify-center bg-ink/40 p-4 pt-[12vh] backdrop-blur-[2px]" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div role="dialog" aria-modal="true" aria-label="Command menu" className="w-full max-w-xl animate-rise-in overflow-hidden rounded-sheet bg-white shadow-pop ring-1 ring-line" onKeyDown={onKey}>
        <div className="flex items-center gap-3 border-b border-line px-4">
          <Search aria-hidden="true" className="size-5 text-ink-faint" />
          <label htmlFor="cmdk" className="sr-only">Search or jump to</label>
          <input
            id="cmdk"
            ref={input}
            role="combobox"
            aria-expanded="true"
            aria-controls="cmdk-list"
            aria-activedescendant={items[active] ? `cmdk-${items[active].id}` : undefined}
            autoComplete="off"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Type a ticket ID, a place, or a page…"
            className="h-14 min-w-0 flex-1 bg-transparent text-base text-ink placeholder:text-ink-faint focus:outline-none"
          />
          <kbd className="rounded-md bg-slate-100 px-1.5 py-0.5 text-[11px] font-semibold text-ink-soft ring-1 ring-inset ring-line">Esc</kbd>
        </div>
        <ul id="cmdk-list" ref={list} role="listbox" aria-label="Commands" className="max-h-[50vh] overflow-auto p-2">
          {items.length === 0 && <li className="px-3 py-6 text-center text-sm text-ink-soft">No matches.</li>}
          {items.map((it, i) => {
            const head = it.group !== lastGroup ? it.group : null;
            lastGroup = it.group;
            const Icon = it.icon;
            return (
              <li key={it.id} role="presentation">
                {head && <p className="px-3 pt-2 pb-1 text-[11px] font-semibold uppercase tracking-wide text-ink-faint">{head}</p>}
                <div
                  id={`cmdk-${it.id}`}
                  role="option"
                  aria-selected={i === active}
                  data-index={i}
                  onMouseMove={() => setActive(i)}
                  onClick={it.run}
                  className={cx("flex min-h-11 cursor-pointer items-center gap-3 rounded-lg px-3 text-sm", i === active ? "bg-brand-50 text-brand-900" : "text-ink")}
                >
                  <Icon aria-hidden="true" className={cx("size-4 shrink-0", i === active ? "text-brand-700" : "text-ink-faint")} />
                  <span className="flex-1 truncate font-medium">{it.label}</span>
                  {i === active && <CornerDownLeft aria-hidden="true" className="size-4 text-brand-600" />}
                </div>
              </li>
            );
          })}
        </ul>
        <p className="flex items-center gap-4 border-t border-line bg-canvas px-4 py-2 text-[11px] text-ink-faint">
          <span><kbd className="font-semibold">↑↓</kbd> move</span>
          <span><kbd className="font-semibold">Enter</kbd> open</span>
          <span><kbd className="font-semibold">Esc</kbd> close</span>
        </p>
      </div>
    </div>
  );
}
