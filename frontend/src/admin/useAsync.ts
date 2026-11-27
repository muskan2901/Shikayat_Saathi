import { useCallback, useEffect, useRef, useState } from "react";

export type AsyncState<T> = { data: T | null; loading: boolean; error: Error | null; reload: () => void };

/** Run `load` whenever `deps` change; ignore results from superseded calls. */
export function useAsync<T>(load: () => Promise<T>, deps: unknown[]): AsyncState<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);
  const [tick, setTick] = useState(0);
  const callId = useRef(0);
  const loadRef = useRef(load);
  loadRef.current = load;

  useEffect(() => {
    const id = ++callId.current;
    setLoading(true);
    setError(null);
    loadRef.current()
      .then((d) => id === callId.current && setData(d))
      .catch((e: unknown) => id === callId.current && setError(e instanceof Error ? e : new Error(String(e))))
      .finally(() => id === callId.current && setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { data, loading, error, reload };
}
