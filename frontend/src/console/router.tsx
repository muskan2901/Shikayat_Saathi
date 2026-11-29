// Tiny history-API router for /admin (no routing dependency) plus role-aware navigation.
import { useEffect, useState } from "react";
import type { Me, Role } from "./api/types";
import { ClipboardList, Inbox, LayoutDashboard, Settings, Shuffle, UserRound, type LucideIcon } from "lucide-react";
import type { MsgKey } from "./lib/i18n";

export function navigate(to: string, { replace = false } = {}) {
  if (to === window.location.pathname + window.location.search) return;
  if (replace) window.history.replaceState(null, "", to);
  else window.history.pushState(null, "", to);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

export function useLocation() {
  const [loc, setLoc] = useState(() => ({ path: window.location.pathname, search: window.location.search }));
  useEffect(() => {
    const update = () => setLoc({ path: window.location.pathname, search: window.location.search });
    window.addEventListener("popstate", update);
    return () => window.removeEventListener("popstate", update);
  }, []);
  return loc;
}

export type SettingsTab = "departments" | "offices" | "officers" | "followup-rules";
export const SETTINGS_TABS: SettingsTab[] = ["departments", "offices", "officers", "followup-rules"];

export type Route =
  | { page: "overview" }
  | { page: "home" }
  | { page: "complaints" }
  | { page: "complaint"; ticket: string }
  | { page: "settings"; tab: SettingsTab }
  | { page: "profile" }
  | { page: "login" }
  | { page: "not_found" };

export function matchRoute(path: string): Route {
  const p = path.replace(/\/+$/, "") || "/";
  if (p === "/admin" || p === "/admin/overview") return { page: "overview" };
  if (p === "/admin/home") return { page: "home" };
  if (p === "/admin/login") return { page: "login" };
  if (p === "/admin/me") return { page: "profile" };
  if (p === "/admin/complaints" || p === "/admin/triage") return { page: "complaints" };
  const m = p.match(/^\/admin\/complaints\/([^/]+)$/);
  if (m) return { page: "complaint", ticket: decodeURIComponent(m[1]) };
  if (p === "/admin/settings") return { page: "settings", tab: "departments" };
  const s = p.match(/^\/admin\/settings\/([a-z-]+)$/);
  if (s && (SETTINGS_TABS as string[]).includes(s[1])) return { page: "settings", tab: s[1] as SettingsTab };
  return { page: "not_found" };
}

/** Which pages each role may open. The server enforces scope too; the UI never shows what the API would reject. */
const ALLOWED: Record<Role, Route["page"][]> = {
  super_admin: ["overview", "complaints", "complaint", "settings", "profile", "home"],
  dept_admin: ["overview", "home", "complaints", "complaint", "settings", "profile"],
  officer: ["home", "complaints", "complaint", "profile"],
};

export const canOpen = (role: Role, page: Route["page"]) => page === "not_found" || page === "login" || ALLOWED[role].includes(page);

export const homePath = (role: Role) => (role === "officer" ? "/admin/home" : role === "dept_admin" ? "/admin/overview" : "/admin");

export type NavItem = { key: string; to: string; label: MsgKey; icon: LucideIcon; match: (r: Route, search: string) => boolean };

const isTriage = (search: string) => new URLSearchParams(search).get("dept") === "general";

export function navFor(me: Pick<Me, "role">): NavItem[] {
  const overview: NavItem = { key: "overview", to: homePath(me.role) === "/admin" ? "/admin" : "/admin/overview", label: "nav.overview", icon: LayoutDashboard, match: (r) => r.page === "overview" };
  const complaints: NavItem = {
    key: "complaints",
    to: "/admin/complaints",
    label: "nav.complaints",
    icon: Inbox,
    match: (r, s) => (r.page === "complaints" && !isTriage(s)) || r.page === "complaint",
  };
  const triage: NavItem = { key: "triage", to: "/admin/complaints?dept=general", label: "nav.triage", icon: Shuffle, match: (r, s) => r.page === "complaints" && isTriage(s) };
  const home: NavItem = { key: "home", to: "/admin/home", label: "nav.mywork", icon: ClipboardList, match: (r) => r.page === "home" };
  const settings: NavItem = { key: "settings", to: "/admin/settings", label: "nav.settings", icon: Settings, match: (r) => r.page === "settings" };
  const profile: NavItem = { key: "profile", to: "/admin/me", label: "nav.profile", icon: UserRound, match: (r) => r.page === "profile" };
  switch (me.role) {
    case "super_admin":
      return [overview, complaints, triage, settings, profile];
    case "dept_admin":
      return [overview, home, complaints, settings, profile];
    case "officer":
      return [home, complaints, profile];
  }
}

type LinkProps = React.AnchorHTMLAttributes<HTMLAnchorElement> & { to: string };

export function Link({ to, onClick, ...rest }: LinkProps) {
  return (
    <a
      href={to}
      onClick={(e) => {
        onClick?.(e);
        if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
        e.preventDefault();
        navigate(to);
      }}
      {...rest}
    />
  );
}
