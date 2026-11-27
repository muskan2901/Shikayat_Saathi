import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { type AdminApi, createAdminApi } from "./api";
import { ComplaintDetailPage } from "./ComplaintDetailPage";
import { ComplaintsPage } from "./ComplaintsPage";
import { DashboardPage } from "./DashboardPage";
import { AdminLayout } from "./Layout";
import { LoginPage } from "./LoginPage";
import { matchRoute, navigate, useLocation } from "./router";
import { clearSession, loadSession, saveSession, touchSession } from "./session";

type Ctx = { api: AdminApi; logout: () => void };
const AdminContext = createContext<Ctx | null>(null);

export function useAdmin(): Ctx {
  const ctx = useContext(AdminContext);
  if (!ctx) throw new Error("useAdmin outside AdminApp");
  return ctx;
}

export type LogoutReason = "manual" | "expired" | "rejected";

export default function AdminApp() {
  // Read storage once: loading an expired session deletes it, so a second read would lose the reason.
  const [initial] = useState(() => loadSession());
  const [pin, setPin] = useState<string | null>(initial && "pin" in initial ? initial.pin : null);
  const [reason, setReason] = useState<LogoutReason | null>(initial && "expired" in initial ? "expired" : null);
  const { path, search } = useLocation();

  const logout = useCallback((why: LogoutReason = "manual") => {
    clearSession();
    setPin(null);
    setReason(why);
  }, []);

  // Idle timeout: check periodically so an unattended screen locks itself.
  useEffect(() => {
    if (!pin) return;
    const t = window.setInterval(() => {
      const s = loadSession();
      if (!s || "expired" in s) logout("expired");
    }, 30_000);
    return () => window.clearInterval(t);
  }, [pin, logout]);

  const api = useMemo(
    () =>
      pin
        ? createAdminApi(pin, {
            onUnauthorized: () => logout("rejected"),
            onSuccess: () => touchSession(pin),
          })
        : null,
    [pin, logout],
  );

  useEffect(() => {
    document.title = "Admin · Shikayat Saathi";
    document.documentElement.lang = "en";
  }, []);

  if (!pin || !api) {
    return (
      <LoginPage
        reason={reason}
        onLogin={(p) => {
          saveSession(p);
          setReason(null);
          setPin(p);
        }}
      />
    );
  }

  const route = matchRoute(path, search);
  return (
    <AdminContext.Provider value={{ api, logout: () => logout("manual") }}>
      <AdminLayout active={route.page}>
        {route.page === "dashboard" && <DashboardPage />}
        {route.page === "complaints" && <ComplaintsPage params={route.params} />}
        {route.page === "complaint" && <ComplaintDetailPage id={route.id} />}
        {route.page === "not_found" && (
          <div className="space-y-3">
            <h1 className="text-2xl font-bold">Page not found</h1>
            <button type="button" className="text-indigo-700 underline" onClick={() => navigate("/admin")}>
              Go to dashboard
            </button>
          </div>
        )}
      </AdminLayout>
    </AdminContext.Provider>
  );
}
