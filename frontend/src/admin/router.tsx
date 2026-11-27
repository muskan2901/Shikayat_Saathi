import { useEffect, useState } from "react";

/** Tiny history-API router for /admin pages (avoids adding a routing dependency). */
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

export type Route =
  | { page: "dashboard" }
  | { page: "complaints"; params: URLSearchParams }
  | { page: "complaint"; id: number }
  | { page: "not_found" };

export function matchRoute(path: string, search: string): Route {
  const p = path.replace(/\/+$/, "") || "/";
  if (p === "/admin") return { page: "dashboard" };
  if (p === "/admin/complaints") return { page: "complaints", params: new URLSearchParams(search) };
  const m = p.match(/^\/admin\/complaints\/(\d+)$/);
  if (m) return { page: "complaint", id: Number(m[1]) };
  return { page: "not_found" };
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
