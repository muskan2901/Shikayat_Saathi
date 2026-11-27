/**
 * Admin session kept in sessionStorage: it is tab-scoped and cleared when the tab closes.
 * The backend's only mechanism is the X-Admin-Pin header, so the PIN itself must be held
 * client-side for the session. It expires after IDLE_MS without activity.
 */
export const SESSION_KEY = "shikayat-saathi.admin";
export const IDLE_MS = 30 * 60 * 1000;

type Stored = { pin: string; expiresAt: number };

export function loadSession(now = Date.now()): { pin: string } | { expired: true } | null {
  try {
    const raw = sessionStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    const s = JSON.parse(raw) as Stored;
    if (typeof s.pin !== "string" || typeof s.expiresAt !== "number") {
      clearSession();
      return null;
    }
    if (s.expiresAt <= now) {
      clearSession();
      return { expired: true };
    }
    return { pin: s.pin };
  } catch {
    return null;
  }
}

export function saveSession(pin: string, now = Date.now()) {
  try {
    sessionStorage.setItem(SESSION_KEY, JSON.stringify({ pin, expiresAt: now + IDLE_MS } satisfies Stored));
  } catch {
    /* storage unavailable: the session lives in memory only */
  }
}

/** Extend the idle timeout after successful activity. */
export function touchSession(pin: string) {
  saveSession(pin);
}

export function clearSession() {
  try {
    sessionStorage.removeItem(SESSION_KEY);
  } catch {
    /* ignore */
  }
}
