// Console app shell: collapsible left sidebar (desktop), top bar with breadcrumb, scope pill, language
// toggle and user menu, the SIMULATED strip, and bottom tabs on phones (03 §2, §8).
import { ChevronDown, ChevronRight, ExternalLink, FlaskConical, Globe, LogOut, MapPin, PanelLeftClose, PanelLeftOpen, Search, UserRound } from "lucide-react";
import { CommandMenu } from "./components/CommandMenu";
import { stateName } from "./components/FilterBar";
import { useEffect, useRef, useState } from "react";
import type { Me, Scope } from "./api/types";
import { departmentName, useConsole } from "./context";
import { useI18n } from "./lib/i18n";
import { Link, navFor, type Route } from "./router";
import { Avatar, BrandMark, cx, Segmented } from "../ui/kit";

export { Tricolour } from "../ui/kit";

const ROLE_LABEL: Record<Me["role"], string> = { super_admin: "Super admin", dept_admin: "Department admin", officer: "Officer" };

export function scopeText(me: Me, departments: Parameters<typeof departmentName>[0], lang: "en" | "hi", districtHi?: string | null): string {
  if (me.role === "super_admin") return `${lang === "hi" ? "सुपर एडमिन" : ROLE_LABEL.super_admin} · ${lang === "hi" ? "पूरा भारत" : "All India"}`;
  const s: Scope | undefined = me.scopes[0];
  if (!s) return ROLE_LABEL[me.role];
  const state = lang === "hi" && s.state_code ? stateName(s.state_code, "hi") || s.state_name : s.state_name;
  const district = lang === "hi" && districtHi ? districtHi : s.district_name;
  // Area names are listed per scope; the pill stays short (department · state · district).
  const parts = [s.department_code ? departmentName(departments, s.department_code, lang) : null, state, district, me.scopes.length === 1 && lang === "en" ? s.area_name : null].filter(Boolean);
  const more = me.scopes.length > 1 && !me.scopes.every((x) => x.district_code === s.district_code) ? ` +${me.scopes.length - 1}` : "";
  return (parts.length ? parts.join(" · ") : ROLE_LABEL[me.role]) + more;
}

export function LangToggle({ className }: { className?: string }) {
  const { lang, setLang, t } = useI18n();
  return (
    <Segmented
      label={t("lang.toggle")}
      value={lang}
      onChange={setLang}
      className={className}
      options={[
        { value: "hi", label: "हिंदी", lang: "hi" },
        // Short visible label on phones; the accessible name stays "English".
        { value: "en", label: <><span className="sm:hidden">EN</span><span className="max-sm:hidden">English</span></>, ariaLabel: "English", lang: "en" },
      ]}
    />
  );
}

/** First sentence bold: "SIMULATED DATA." / "नकली (सिम्युलेटेड) डेटा।" */
export function SimulatedText({ text }: { text: string }) {
  const m = text.match(/^(.+?[.।])\s+(.*)$/);
  return m ? (
    <>
      <strong className="font-bold">{m[1]}</strong> {m[2]}
    </>
  ) : (
    <>{text}</>
  );
}

const SIDEBAR_KEY = "shikayat-saathi.console.sidebar";
function readCollapsed() {
  try {
    return localStorage.getItem(SIDEBAR_KEY) === "collapsed";
  } catch {
    return false;
  }
}

function crumbs(route: Route, t: ReturnType<typeof useI18n>["t"], search: string): { label: string; to?: string }[] {
  switch (route.page) {
    case "overview":
      return [{ label: t("nav.overview") }];
    case "home":
      return [{ label: t("nav.mywork") }];
    case "complaints":
      return [{ label: new URLSearchParams(search).get("dept") === "general" ? t("nav.triage") : t("nav.complaints") }];
    case "complaint":
      return [{ label: t("nav.complaints"), to: "/admin/complaints" }, { label: route.ticket }];
    case "settings":
      return [{ label: t("nav.settings") }];
    case "profile":
      return [{ label: t("nav.profile") }];
    default:
      return [];
  }
}

function UserMenu() {
  const { me, logout } = useConsole();
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => !ref.current?.contains(e.target as Node) && setOpen(false);
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDoc);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDoc);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);
  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        aria-expanded={open}
        aria-haspopup="true"
        aria-label={`Account: ${me.name}`}
        onClick={() => setOpen((o) => !o)}
        className="flex min-h-11 min-w-11 items-center justify-center gap-2 rounded-full p-0.5 pr-0.5 transition-colors hover:bg-slate-100 lg:pr-2"
      >
        <Avatar name={me.name} size="sm" />
        <span className="hidden max-w-40 truncate text-sm font-semibold lg:inline">{me.name}</span>
        <ChevronDown aria-hidden="true" className="hidden size-4 text-ink-faint lg:inline" />
      </button>
      {open && (
        <div className="absolute right-0 z-50 mt-2 w-64 animate-rise-in overflow-hidden rounded-xl bg-white shadow-pop ring-1 ring-line">
          <div className="flex items-center gap-3 border-b border-line p-3">
            <Avatar name={me.name} />
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold">{me.name}</p>
              <p className="truncate text-xs text-ink-soft">{me.designation ?? ROLE_LABEL[me.role]}</p>
            </div>
          </div>
          <div className="p-1">
            <Link to="/admin/me" onClick={() => setOpen(false)} className="flex min-h-10 items-center gap-2.5 rounded-lg px-3 text-sm font-medium hover:bg-slate-100">
              <UserRound aria-hidden="true" className="size-4 text-ink-soft" />
              {t("nav.profile")}
            </Link>
            <a href="/complaint" className="flex min-h-10 items-center gap-2.5 rounded-lg px-3 text-sm font-medium hover:bg-slate-100">
              <Globe aria-hidden="true" className="size-4 text-ink-soft" />
              {t("nav.citizenApp")}
            </a>
            <button type="button" onClick={logout} className="flex min-h-10 w-full items-center gap-2.5 rounded-lg px-3 text-sm font-medium text-vermilion hover:bg-danger-bg">
              <LogOut aria-hidden="true" className="size-4" />
              {t("nav.logout")}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export function ConsoleLayout({ route, search, children }: { route: Route; search: string; children: React.ReactNode }) {
  const { api, me, departments } = useConsole();
  const { t, lang } = useI18n();
  const nav = navFor(me);
  // Hindi district name for the scope pill (the session only carries the English one).
  const scopeState = me.scopes[0]?.state_code ?? null;
  const scopeDistrict = me.scopes[0]?.district_code ?? null;
  const [districtHi, setDistrictHi] = useState<string | null>(null);
  useEffect(() => {
    if (lang !== "hi" || !scopeState || !scopeDistrict || me.role === "super_admin") return;
    let live = true;
    api
      .districts(scopeState)
      .then((ds) => live && setDistrictHi(ds.find((d) => d.code === scopeDistrict)?.name_hi ?? null))
      .catch((e: unknown) => console.warn("Hindi district name unavailable; showing the English name.", e));
    return () => {
      live = false;
    };
  }, [api, lang, scopeState, scopeDistrict, me.role]);
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const toggle = () =>
    setCollapsed((c) => {
      try {
        localStorage.setItem(SIDEBAR_KEY, c ? "open" : "collapsed");
      } catch {
        /* storage blocked: the choice lasts for this page view */
      }
      return !c;
    });
  const trail = crumbs(route, t, search);
  const [cmdk, setCmdk] = useState(false);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdk((o) => !o);
        return;
      }
      // "/" jumps to search (the page's search box if there is one, else the command menu), unless typing already.
      const el = e.target as HTMLElement | null;
      const typing = el && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName));
      if (e.key === "/" && !typing && !e.metaKey && !e.ctrlKey && !e.altKey) {
        e.preventDefault();
        const box = document.getElementById("f-q") as HTMLInputElement | null;
        if (box && box.offsetParent !== null) {
          box.focus();
          box.select();
        } else setCmdk(true);
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div className="flex min-h-dvh bg-canvas text-ink">
      <a href="#console-main" className="fixed left-3 -top-24 z-[60] inline-flex min-h-11 items-center rounded-lg bg-white px-4 font-semibold shadow-pop focus:top-3">
        {t("nav.skip")}
      </a>

      {/* Desktop / tablet sidebar */}
      <aside className={cx("relative z-30 hidden shrink-0 self-stretch border-r border-line bg-white transition-[width] duration-300 ease-[cubic-bezier(0.2,0.8,0.2,1)] md:block", collapsed ? "w-[72px]" : "w-64")}>
       <div className="sticky top-0 flex h-dvh flex-col">
        <div className={cx("flex h-14 shrink-0 items-center gap-2.5 border-b border-line", collapsed ? "justify-center px-2" : "px-4")}>
          <BrandMark className="size-8 shrink-0" />
          {!collapsed && (
            <div className="min-w-0 leading-tight">
              <p className="truncate text-[15px] font-bold tracking-tight">{t("app.name")}</p>
              <p className="truncate text-xs text-ink-soft">{t("app.console")}</p>
            </div>
          )}
        </div>
        <nav aria-label="Console" className="flex min-h-0 flex-1 flex-col overflow-y-auto p-3">
          <ul className="space-y-0.5">
            {nav.map((n) => {
              const active = n.match(route, search);
              const Icon = n.icon;
              return (
                <li key={n.key}>
                  <Link
                    to={n.to}
                    aria-current={active ? "page" : undefined}
                    title={collapsed ? t(n.label) : undefined}
                    className={cx(
                      "group relative flex min-h-10 items-center gap-3 rounded-lg text-sm font-semibold transition-[background-color,color,transform] duration-200 active:scale-[0.98]",
                      collapsed ? "justify-center px-0" : "px-3",
                      active ? "bg-brand-50 text-brand-800" : "text-ink-soft hover:bg-slate-100 hover:text-ink",
                    )}
                  >
                    {active && <span aria-hidden="true" className="absolute -left-3 top-2 bottom-2 w-1 origin-center animate-[nav-mark_320ms_cubic-bezier(0.2,0.8,0.2,1)_both] rounded-r-full bg-brand-700" />}
                    <Icon aria-hidden="true" className={cx("size-[18px] shrink-0 transition-transform duration-300 group-hover:scale-110", active ? "text-brand-700" : "text-ink-faint group-hover:text-ink-soft")} />
                    <span className={collapsed ? "sr-only" : "truncate"}>{t(n.label)}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
          <div className="mt-auto space-y-2 pt-4">
            <a
              href="/complaint"
              title={collapsed ? t("nav.citizenApp") : undefined}
              className={cx("flex min-h-10 items-center gap-3 rounded-lg text-sm font-medium text-ink-soft hover:bg-slate-100 hover:text-ink", collapsed ? "justify-center" : "px-3")}
            >
              <ExternalLink aria-hidden="true" className="size-[18px] shrink-0 text-ink-faint" />
              <span className={collapsed ? "sr-only" : ""}>{t("nav.citizenApp")}</span>
            </a>
          </div>
        </nav>
        <div className={cx("flex shrink-0 items-center border-t border-line p-3", collapsed ? "justify-center" : "justify-between")}>
          {!collapsed && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-accent-50 px-2.5 py-1 text-xs font-bold uppercase tracking-wide text-accent-800 ring-1 ring-inset ring-accent-200">
              <FlaskConical aria-hidden="true" className="size-3.5" />
              Demo
            </span>
          )}
          <button
            type="button"
            onClick={toggle}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="grid size-9 place-items-center rounded-lg text-ink-faint hover:bg-slate-100 hover:text-ink"
          >
            {collapsed ? <PanelLeftOpen aria-hidden="true" className="size-[18px]" /> : <PanelLeftClose aria-hidden="true" className="size-[18px]" />}
          </button>
        </div>
       </div>
      </aside>

      <div className="flex min-h-dvh min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-2 border-b border-line bg-white/90 px-3 backdrop-blur-md sm:gap-3 md:px-6">
          <span className="flex items-center gap-2 md:hidden">
            <BrandMark className="size-8" />
            <span className="sr-only">{t("app.name")}</span>
          </span>
          <nav aria-label="Breadcrumb" className="hidden min-w-0 shrink md:block">
            <ol className="flex items-center gap-1.5 text-sm">
              <li className="shrink-0 whitespace-nowrap text-ink-faint">{t("app.console")}</li>
              {trail.map((c, i) => (
                <li key={i} className="flex min-w-0 items-center gap-1.5">
                  <ChevronRight aria-hidden="true" className="size-3.5 shrink-0 text-slate-400" />
                  {c.to ? (
                    <Link to={c.to} className="whitespace-nowrap font-medium text-ink-soft hover:text-ink">{c.label}</Link>
                  ) : (
                    <span aria-current="page" className="truncate font-semibold text-ink">{c.label}</span>
                  )}
                </li>
              ))}
            </ol>
          </nav>
          <div className="ml-auto flex min-w-0 items-center gap-2 sm:gap-3">
            <button
              type="button"
              onClick={() => setCmdk(true)}
              aria-label="Open command menu"
              aria-keyshortcuts="Control+K Meta+K"
              className="hidden min-h-9 w-56 items-center gap-2 rounded-full bg-slate-100 px-3 text-[13px] text-ink-faint ring-1 ring-inset ring-line transition-colors hover:bg-slate-200/70 hover:text-ink-soft xl:flex"
            >
              <Search aria-hidden="true" className="size-4" />
              <span className="flex-1 text-left">Search or jump to…</span>
              <kbd className="rounded bg-white px-1.5 text-[11px] font-semibold text-ink-soft ring-1 ring-line">⌘K</kbd>
            </button>
            <button type="button" onClick={() => setCmdk(true)} aria-label="Open command menu" className="grid size-11 shrink-0 place-items-center rounded-full text-ink-soft hover:bg-slate-100 xl:hidden">
              <Search aria-hidden="true" className="size-[18px]" />
            </button>
            <p
              className="flex min-w-0 items-center gap-1.5 rounded-full bg-brand-50 px-2.5 py-1 text-xs font-semibold text-brand-800 ring-1 ring-inset ring-brand-100 sm:text-[13px]"
              data-testid="scope-pill"
              title={scopeText(me, departments, lang, districtHi)}
            >
              <MapPin aria-hidden="true" className="size-3.5 shrink-0 text-brand-600" />
              <span className="truncate">{scopeText(me, departments, lang, districtHi)}</span>
            </p>
            <LangToggle className="shrink-0" />
            <UserMenu />
          </div>
        </header>
        <div role="note" className="flex items-start gap-2 border-b border-accent-200 bg-accent-50 px-4 py-2 text-[13px] text-accent-800 md:px-6">
          <FlaskConical aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          <p>
            <SimulatedText text={t("simulated")} />
          </p>
        </div>
        <main id="console-main" className="mx-auto w-full max-w-[1440px] flex-1 px-3 pt-5 pb-28 sm:px-4 md:px-6 md:pb-10 lg:px-8">
          {/* Re-keyed per page, so each navigation fades and lifts the new page in. */}
          <div key={JSON.stringify(route)} className="animate-page-in">
            {children}
          </div>
        </main>
      </div>

      <CommandMenu open={cmdk} onClose={() => setCmdk(false)} />
      {/* Phone: bottom tabs, labels always visible (03 §2). */}
      <nav aria-label="Console (mobile)" className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur-md md:hidden">
        <ul className="flex">
          {nav.map((n) => {
            const active = n.match(route, search);
            const Icon = n.icon;
            return (
              <li key={n.key} className="flex-1">
                <Link
                  to={n.to}
                  aria-current={active ? "page" : undefined}
                  className={cx("flex h-16 flex-col items-center justify-center gap-1 text-xs font-semibold", active ? "text-brand-800" : "text-ink-soft")}
                >
                  <span aria-hidden="true" className={cx("grid h-7 w-14 place-items-center rounded-full transition-colors", active ? "bg-brand-100" : "")}>
                    <Icon className="size-5" strokeWidth={active ? 2.4 : 2} />
                  </span>
                  {t(n.label)}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
    </div>
  );
}
