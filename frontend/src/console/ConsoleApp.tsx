// National console entry (/admin/*): sign-in, session, role-aware layout and routing.
import { Suspense, lazy, useCallback, useEffect, useMemo, useState } from "react";
import { ApiError, authApi as realAuthApi, createConsoleApi, type AuthMode, type ConsoleApi } from "./api/client";
import type { Department, Me } from "./api/types";
import { ConsoleContext } from "./context";
import { ConsoleLayout } from "./Layout";
import { I18nProvider } from "./lib/i18n";
import { LoginPage, type SignedOutReason } from "./pages/LoginPage";
import { ComplaintDetailPage } from "./pages/ComplaintDetailPage";
import { OfficerHomePage } from "./pages/OfficerHomePage";
import { ProfilePage } from "./pages/ProfilePage";
import { QueuePage } from "./pages/QueuePage";
import { SettingsPage } from "./pages/SettingsPage";
import { canOpen, homePath, Link, matchRoute, navigate, useLocation } from "./router";
import { ErrorBox, Loading } from "./ui/primitives";
import { button, EmptyState } from "../ui/kit";
import { FileQuestion, ShieldOff } from "lucide-react";

// Map + charts are code-split onto the overview only (officer routes stay small, 03 §8).
const OverviewPage = lazy(() => import("./pages/OverviewPage"));

const PIN_KEY = "shikayat-saathi.console.pin";
/**
 * "This browser signed in before" hint (not a credential: the session itself is an HttpOnly cookie).
 * Without it we don't call /auth/me on load, because in this backend build an anonymous /auth/me falls
 * through to the legacy PIN check and counts as a failed PIN attempt (5 page loads → IP locked out).
 */
const HINT_KEY = "shikayat-saathi.console.signed-in";

function readHint(): boolean {
  try {
    return localStorage.getItem(HINT_KEY) === "1";
  } catch {
    return true; // storage blocked: ask the server, it is the source of truth
  }
}
function writeHint(on: boolean) {
  try {
    if (on) localStorage.setItem(HINT_KEY, "1");
    else localStorage.removeItem(HINT_KEY);
  } catch {
    /* storage blocked: we will ask the server on the next load */
  }
}

/** Where to go after sign-in: a deep link opened while signed out (e.g. from a reminder SMS). */
const RETURN_KEY = "shikayat-saathi.console.return";
const safeReturn = (u: string | null | undefined) => (u && u.startsWith("/admin") && !u.startsWith("/admin/login") && !u.startsWith("//") ? u : null);
function rememberReturn(u: string) {
  try {
    sessionStorage.setItem(RETURN_KEY, u);
  } catch {
    /* storage blocked: the ?next= parameter still carries it */
  }
}
function takeReturn(): string | null {
  const fromUrl = safeReturn(new URLSearchParams(window.location.search).get("next"));
  let stored: string | null = null;
  try {
    stored = safeReturn(sessionStorage.getItem(RETURN_KEY));
    sessionStorage.removeItem(RETURN_KEY);
  } catch {
    /* storage blocked */
  }
  return fromUrl ?? stored;
}

function readPin(): string | null {
  try {
    return sessionStorage.getItem(PIN_KEY);
  } catch {
    return null;
  }
}
function writePin(pin: string | null) {
  try {
    if (pin) sessionStorage.setItem(PIN_KEY, pin);
    else sessionStorage.removeItem(PIN_KEY);
  } catch {
    /* storage blocked: the PIN session lasts for this page view only */
  }
}

export type ConsoleDeps = {
  authApi?: typeof realAuthApi;
  createApi?: (auth: AuthMode, hooks: { onUnauthorized: () => void }) => ConsoleApi;
};

type Session = { me: Me; auth: AuthMode };

export default function ConsoleApp({ authApi = realAuthApi, createApi = createConsoleApi }: ConsoleDeps) {
  const [session, setSession] = useState<Session | null>(null);
  const [checking, setChecking] = useState(true);
  const [bootError, setBootError] = useState<unknown>(null);
  const [reason, setReason] = useState<SignedOutReason | null>(null);
  const [departments, setDepartments] = useState<Department[]>([]);
  const { path, search } = useLocation();

  // Console look (matches the landing page): neutral palette + grotesk type, scoped via a class on <html>
  // so dialogs and menus rendered outside the layout pick it up too. See .console-theme in index.css.
  useEffect(() => {
    document.documentElement.classList.add("console-theme");
    return () => document.documentElement.classList.remove("console-theme");
  }, []);

  // Restore an existing session: the cookie (or a PIN held in this tab) decides, not local state.
  const restore = useCallback(async () => {
    setChecking(true);
    setBootError(null);
    try {
      const pin = readPin();
      if (!pin && !readHint()) {
        setSession(null);
        return;
      }
      const me = pin ? await authApi.pinMe(pin) : await authApi.me();
      setSession({ me, auth: pin ? { kind: "pin", pin } : { kind: "session" } });
    } catch (e) {
      if (e instanceof ApiError && (e.status === 401 || e.status === 403 || e.status === 429)) {
        writePin(null);
        writeHint(false);
        setSession(null);
      } else {
        setBootError(e);
      }
    } finally {
      setChecking(false);
    }
  }, [authApi]);

  useEffect(() => {
    void restore();
  }, [restore]);

  const signOut = useCallback((why: SignedOutReason) => {
    writePin(null);
    writeHint(false);
    setSession(null);
    setReason(why);
    // An expired session comes back to the same page after signing in again.
    const here = safeReturn(window.location.pathname + window.location.search);
    if (why === "expired" && here) rememberReturn(here);
    navigate(why === "expired" && here ? `/admin/login?next=${encodeURIComponent(here)}` : "/admin/login", { replace: true });
  }, []);

  // Signed out on a deep link: remember it, show the sign-in page at /admin/login?next=….
  useEffect(() => {
    if (checking || session || bootError) return;
    const here = safeReturn(path + search);
    if (here) {
      rememberReturn(here);
      navigate(`/admin/login?next=${encodeURIComponent(here)}`, { replace: true });
    }
  }, [checking, session, bootError, path, search]);

  const api = useMemo(() => (session ? createApi(session.auth, { onUnauthorized: () => signOut("expired") }) : null), [session, createApi, signOut]);

  useEffect(() => {
    if (!api) return;
    let live = true;
    api
      .departments()
      .then((d) => live && setDepartments(d))
      .catch((e: unknown) => console.warn("Department names unavailable; showing department codes instead.", e));
    return () => {
      live = false;
    };
  }, [api]);

  const logout = useCallback(async () => {
    if (api && session?.auth.kind === "session") {
      try {
        await api.logout();
      } catch (e) {
        // The local session is cleared regardless; the server session expires on its own.
        console.warn("Sign-out request failed; the server session will expire on its own.", e);
      }
    }
    signOut("manual");
  }, [api, session, signOut]);

  useEffect(() => {
    document.title = "Console · Shikayat Saathi";
  }, []);

  const route = matchRoute(path);

  // After sign-in, /admin/login (and any page the role can't open) goes to the role's home.
  useEffect(() => {
    if (!session) return;
    if (route.page === "login") navigate(homePath(session.me.role), { replace: true });
    else if (route.page === "overview" && path.replace(/\/+$/, "") === "/admin" && session.me.role !== "super_admin")
      navigate(homePath(session.me.role), { replace: true });
  }, [session, route.page, path]);

  if (checking) return <Loading label="Checking your session…" />;
  if (bootError)
    return (
      <div className="mx-auto max-w-lg p-6">
        <ErrorBox error={bootError} onRetry={() => void restore()} />
      </div>
    );

  if (!session || !api) {
    return (
      <I18nProvider userId={null}>
        <LoginPage
          authApi={authApi}
          reason={reason}
          onSignedIn={(me, auth) => {
            writePin(auth.kind === "pin" ? auth.pin : null);
            writeHint(auth.kind === "session");
            setReason(null);
            setSession({ me, auth });
            const target = takeReturn();
            if (target) navigate(target, { replace: true });
            else if (matchRoute(window.location.pathname).page === "login") navigate(homePath(me.role), { replace: true });
          }}
        />
      </I18nProvider>
    );
  }

  const { me } = session;
  return (
    <ConsoleContext.Provider value={{ api, me, departments, logout: () => void logout() }}>
      <I18nProvider userId={me.id} defaultLang={me.language ?? (me.role === "officer" ? "hi" : "en")}>
        <ConsoleLayout route={route} search={search}>
          {!canOpen(me.role, route.page) ? (
            <div className="mx-auto mt-6 max-w-lg rounded-card bg-white shadow-card ring-1 ring-line">
              <EmptyState
                icon={ShieldOff}
                title={<h1 className="text-xl font-bold">You don't have access to this page</h1>}
                action={<Link to={homePath(me.role)} className={button({ variant: "primary" })}>Go to your home page</Link>}
              >
                Your role ({me.role.replace("_", " ")}) can't open it. If you need it, ask your nodal officer.
              </EmptyState>
            </div>
          ) : (
            <>
              {route.page === "overview" && (
                <Suspense fallback={<Loading label="Loading the overview…" />}>
                  <OverviewPage search={search} />
                </Suspense>
              )}
              {route.page === "home" && <OfficerHomePage />}
              {route.page === "complaints" && <QueuePage search={search} path={path} />}
              {route.page === "complaint" && <ComplaintDetailPage ticket={route.ticket} />}
              {route.page === "settings" && <SettingsPage tab={route.tab} />}
              {route.page === "profile" && <ProfilePage />}
              {route.page === "not_found" && (
                <div className="mx-auto mt-6 max-w-lg rounded-card bg-white shadow-card ring-1 ring-line">
                  <EmptyState
                    icon={FileQuestion}
                    title={<h1 className="text-xl font-bold">Page not found</h1>}
                    action={<Link to={homePath(me.role)} className={button({ variant: "primary" })}>Go to your home page</Link>}
                  >
                    The link may be old or mistyped.
                  </EmptyState>
                </div>
              )}
            </>
          )}
        </ConsoleLayout>
      </I18nProvider>
    </ConsoleContext.Provider>
  );
}
