import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import type { ConsoleApi } from "./api/client";
import type { Department, Me } from "./api/types";
import { cleanHi } from "./lib/l10n";

export type ConsoleCtx = {
  api: ConsoleApi;
  me: Me;
  departments: Department[];
  logout: () => void;
};

export const ConsoleContext = createContext<ConsoleCtx | null>(null);

export function useConsole(): ConsoleCtx {
  const ctx = useContext(ConsoleContext);
  if (!ctx) throw new Error("useConsole() used outside <ConsoleApp>");
  return ctx;
}

export type AsyncState<T> = { data: T | null; loading: boolean; error: unknown; reload: () => void };

/** Run `load` whenever `deps` change; results from superseded calls are ignored. Keeps the last data while reloading. */
export function useAsync<T>(load: () => Promise<T>, deps: unknown[]): AsyncState<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [tick, setTick] = useState(0);
  const callId = useRef(0);
  const loadRef = useRef(load);
  loadRef.current = load;

  useEffect(() => {
    const id = ++callId.current;
    setLoading(true);
    setError(null);
    // Promise.resolve().then(): a loader that throws synchronously still lands in .catch (shown as an error box).
    Promise.resolve()
      .then(() => loadRef.current())
      .then((d) => {
        if (id === callId.current) setData(d);
      })
      .catch((e: unknown) => {
        if (id === callId.current) setError(e);
      })
      .finally(() => {
        if (id === callId.current) setLoading(false);
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { data, loading, error, reload };
}

export function departmentName(departments: Department[], code: string | null | undefined, lang: "en" | "hi" = "en"): string {
  if (!code) return "—";
  const d = departments.find((x) => x.code === code);
  if (d) return (lang === "hi" && cleanHi(d.name_hi)) || d.name_en;
  return FALLBACK_DEPT[code] ? (lang === "hi" ? FALLBACK_DEPT[code][1] : FALLBACK_DEPT[code][0]) : code.replace(/_/g, " ");
}

const FALLBACK_DEPT: Record<string, [string, string]> = {
  municipal: ["Municipal", "नगर निगम"],
  electricity: ["Electricity", "बिजली"],
  water: ["Water", "पानी"],
  cyber_fraud: ["Cyber fraud", "साइबर धोखाधड़ी"],
  banking: ["Banking", "बैंकिंग"],
  consumer: ["Consumer", "उपभोक्ता"],
  general: ["General", "सामान्य"],
};

export const DEFAULT_DEPT_ORDER = Object.keys(FALLBACK_DEPT);
