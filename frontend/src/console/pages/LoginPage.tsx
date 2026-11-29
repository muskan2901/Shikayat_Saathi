import { useEffect, useState } from "react";
import { ApiError, loginMe, type authApi as AuthApi, type AuthMode } from "../api/client";
import type { AuthConfig, Me } from "../api/types";
import { useI18n } from "../lib/i18n";
import { btn, errorText } from "../ui/primitives";
import { BrandMark, button, field, Segmented, Tricolour } from "../../ui/kit";
import { CircleAlert, FlaskConical, Info, KeyRound, LifeBuoy, LoaderCircle, LogIn, Mic, ShieldCheck, Timer } from "lucide-react";

export type SignedOutReason = "manual" | "expired";

const REASON_TEXT: Record<SignedOutReason, string> = {
  manual: "You have signed out.",
  expired: "Your session ended. Sign in again to continue.",
};

const ROLE_LABEL: Record<string, string> = { super_admin: "Super admin", dept_admin: "Department admin", officer: "Officer" };

type Props = { authApi: typeof AuthApi; reason: SignedOutReason | null; onSignedIn: (me: Me, auth: AuthMode) => void };


export function LoginPage({ authApi, reason, onSignedIn }: Props) {
  const { lang, setLang } = useI18n();
  const [config, setConfig] = useState<AuthConfig | null>(null);
  const [configError, setConfigError] = useState<unknown>(null);
  const [mode, setMode] = useState<"password" | "otp" | "pin">("password");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [challenge, setChallenge] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [pin, setPin] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    authApi
      .config()
      .then(setConfig)
      .catch((e: unknown) => {
        // Without the config we still offer password sign-in; the PIN option stays hidden.
        console.warn("Couldn't read the sign-in options; offering password sign-in only.", e);
        setConfigError(e);
      });
  }, [authApi]);

  const fail = (e: unknown) => {
    if (e instanceof ApiError && e.status === 401) {
      setError(e.detail ? `${e.detail.replace(/\.?$/, ".")}` : "That username and password don't match. Check them and try again.");
    } else if (e instanceof ApiError && e.status === 429) {
      setError(e.detail ?? "Too many attempts. The account is locked for a few minutes; try again later.");
    } else setError(errorText(e));
  };

  const submitPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !password) {
      setError("Enter your username and password.");
      return;
    }
    await signIn(username.trim(), password);
  };

  const signIn = async (user: string, pass: string) => {
    setBusy(true);
    setError(null);
    try {
      const r = await authApi.login(user, pass);
      const me = loginMe(r);
      if (me) onSignedIn(me, { kind: "session" });
      else if ("otp_challenge_id" in r) {
        setChallenge(r.otp_challenge_id);
        setMode("otp");
      }
    } catch (err) {
      setPassword("");
      fail(err);
    } finally {
      setBusy(false);
    }
  };

  const submitOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!challenge || !/^\d{6}$/.test(code)) {
      setError("Enter the 6-digit code from the SMS.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const me = loginMe(await authApi.otp(challenge, code));
      if (me) onSignedIn(me, { kind: "session" });
      else setError("The server asked for another code. Request a new one by signing in again.");
    } catch (err) {
      setCode("");
      fail(err);
    } finally {
      setBusy(false);
    }
  };

  const submitPin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pin) return;
    setBusy(true);
    setError(null);
    try {
      const me = await authApi.pinMe(pin);
      onSignedIn(me, { kind: "pin", pin });
    } catch (err) {
      setPin("");
      if (err instanceof ApiError && err.status === 401) setError("Incorrect PIN. Please try again.");
      else fail(err);
    } finally {
      setBusy(false);
    }
  };

  const errBox = (id?: string) =>
    error && (
      <p id={id} role="alert" className="flex items-start gap-2 rounded-xl bg-danger-bg p-3 text-sm font-medium text-red-950 ring-1 ring-inset ring-red-200">
        <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-vermilion" />
        {error}
      </p>
    );

  return (
    <div className="flex min-h-dvh flex-col bg-white lg:flex-row">
      <Tricolour className="fixed inset-x-0 top-0 z-10 h-[3px]" />
      {/* Brand panel */}
      <aside className="relative overflow-hidden bg-brand-950 px-6 pt-8 pb-7 text-white lg:flex lg:w-[46%] lg:max-w-[720px] lg:flex-col lg:p-12">
        <div aria-hidden="true" className="pointer-events-none absolute inset-0 opacity-[0.5] [background-image:radial-gradient(circle_at_20%_10%,rgb(74_102_187/0.55),transparent_45%),radial-gradient(circle_at_85%_90%,rgb(245_138_31/0.28),transparent_40%)]" />
        <div aria-hidden="true" className="pointer-events-none absolute inset-0 opacity-[0.07] [background-image:linear-gradient(rgb(255_255_255)_1px,transparent_1px),linear-gradient(90deg,rgb(255_255_255)_1px,transparent_1px)] [background-size:32px_32px]" />
        <div className="relative flex items-center gap-3">
          <BrandMark className="size-10 ring-1 ring-white/20 rounded-[11px]" />
          <div>
            <p className="text-lg font-bold leading-tight">Shikayat Saathi</p>
            <p lang="hi" className="text-sm text-white/75">शिकायत साथी · Officer console</p>
          </div>
        </div>
        <div className="relative mt-8 hidden lg:mt-auto lg:block">
          <h2 className="max-w-md text-[34px] font-bold leading-[1.15] tracking-tight">Every citizen complaint, tracked to resolution.</h2>
          <p className="mt-4 max-w-md text-base text-white/75">Voice complaints in Hindi, English and Hinglish, routed to the right office, with SLAs and automatic follow-ups.</p>
          <ul className="mt-8 grid max-w-md gap-3">
            {[
              [Mic, "Voice-first filing", "Citizens speak; Saathi files the ticket."],
              [Timer, "SLA tracking", "Breaches surface before they become escalations."],
              [ShieldCheck, "Privacy by default", "Citizen numbers are always masked."],
            ].map(([Icon, title, body]) => {
              const I = Icon as typeof Mic;
              return (
                <li key={title as string} className="flex items-start gap-3 rounded-2xl bg-white/[0.06] p-3 ring-1 ring-inset ring-white/10">
                  <span aria-hidden="true" className="grid size-9 shrink-0 place-items-center rounded-xl bg-white/10"><I className="size-[18px]" /></span>
                  <span>
                    <span className="block text-sm font-semibold">{title as string}</span>
                    <span className="block text-sm text-white/70">{body as string}</span>
                  </span>
                </li>
              );
            })}
          </ul>
        </div>
        <p className="relative mt-auto hidden pt-10 text-xs text-white/55 lg:block">Prototype build · not an official government service</p>
      </aside>

      {/* Form */}
      <div className="flex flex-1 flex-col">
        <div className="flex justify-end px-5 pt-5 lg:px-10 lg:pt-8">
          <Segmented label="Interface language" value={lang} onChange={setLang} options={[{ value: "hi", label: "हिंदी", lang: "hi" }, { value: "en", label: "English", lang: "en" }]} />
        </div>
        <div className="flex flex-1 items-start justify-center px-5 py-8 lg:items-center lg:px-10">
          <main className="w-full max-w-[400px] space-y-6">
            <div>
              <h1 className="text-[28px] font-bold tracking-tight text-ink">{mode === "otp" ? "Check your phone" : "Welcome back"}</h1>
              <p className="mt-1 text-[15px] text-ink-soft">Sign in to the Shikayat Saathi officer console.</p>
            </div>
            {reason && (
              <p role="status" className="flex items-center gap-2 rounded-xl bg-canvas p-3 text-sm text-ink ring-1 ring-inset ring-line">
                <Info aria-hidden="true" className="size-4 shrink-0 text-brand-600" />
                {REASON_TEXT[reason]}
              </p>
            )}
            {mode === "password" && (
              <form onSubmit={submitPassword} className="space-y-4" noValidate>
                <h2 className="sr-only">Sign in</h2>
                <div className="space-y-1.5">
                  <label htmlFor="username" className={field.label}>Username</label>
                  <input id="username" autoComplete="username" autoFocus value={username} onChange={(e) => setUsername(e.target.value)} placeholder="Email or username" className={`${field.input} min-h-12`} />
                </div>
                <div className="space-y-1.5">
                  <label htmlFor="password" className={field.label}>Password</label>
                  <input id="password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)}
                    aria-invalid={error ? true : undefined} aria-describedby={error ? "login-error" : undefined} className={`${field.input} min-h-12`} />
                </div>
                {errBox("login-error")}
                <button type="submit" disabled={busy} className={button({ size: "lg", block: true })}>
                  {busy ? <LoaderCircle aria-hidden="true" className="size-5 animate-spin" /> : <LogIn aria-hidden="true" className="size-5" />}
                  {busy ? "Signing in…" : "Sign in"}
                </button>
              </form>
            )}
            {mode === "otp" && (
              <form onSubmit={submitOtp} className="space-y-4" noValidate>
                <h2 className="text-lg font-bold">Enter the code</h2>
                <p className="text-sm text-ink-soft">We sent a 6-digit code by SMS to the phone on your account. It is valid for 5 minutes.</p>
                <div className="space-y-1.5">
                  <label htmlFor="otp" className={field.label}>6-digit code</label>
                  <input id="otp" inputMode="numeric" autoComplete="one-time-code" autoFocus maxLength={6} value={code}
                    onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} className={`${field.input} min-h-14 text-center font-ticket text-2xl tracking-[0.5em]`} />
                </div>
                {errBox()}
                <button type="submit" disabled={busy} className={button({ size: "lg", block: true })}>{busy ? "Checking…" : "Verify and sign in"}</button>
                <button type="button" className={btn.link} onClick={() => { setMode("password"); setError(null); }}>Back</button>
              </form>
            )}
            {mode === "pin" && (
              <form onSubmit={submitPin} className="space-y-4" noValidate>
                <h2 className="text-lg font-bold">Sign in with admin PIN</h2>
                <p className="text-sm text-ink-soft">Legacy demo access. A shared PIN is not real authentication; it signs you in as the built-in super admin.</p>
                <div className="space-y-1.5">
                  <label htmlFor="pin" className={field.label}>Admin PIN</label>
                  <input id="pin" type="password" inputMode="numeric" autoComplete="off" autoFocus value={pin} onChange={(e) => setPin(e.target.value)}
                    aria-invalid={error ? true : undefined} className={`${field.input} min-h-12 tracking-widest`} />
                </div>
                {errBox()}
                <button type="submit" disabled={busy || !pin} className={button({ size: "lg", block: true })}>{busy ? "Checking…" : "Sign in"}</button>
                <button type="button" className={btn.link} onClick={() => { setMode("password"); setError(null); }}>Use username and password</button>
              </form>
            )}
            {mode === "password" && config?.pin_login_enabled && (
              <div className="space-y-4">
                <div className="flex items-center gap-3 text-xs font-medium uppercase tracking-wide text-ink-faint"><span className="h-px flex-1 bg-line" />or<span className="h-px flex-1 bg-line" /></div>
                <button type="button" className={button({ variant: "secondary", size: "lg", block: true })} onClick={() => { setMode("pin"); setError(null); }}>
                  <KeyRound aria-hidden="true" className="size-5" />
                  Sign in with the legacy admin PIN
                </button>
              </div>
            )}
            {mode === "password" && !!config?.demo_logins?.length && (
              <section aria-labelledby="demo-logins" className="space-y-2 rounded-xl bg-canvas p-3 ring-1 ring-inset ring-line">
                <h2 id="demo-logins" className="text-sm font-bold">Try a demo account</h2>
                <p className="text-[13px] text-ink-soft">One click signs you in. Each role sees only its own jurisdiction.</p>
                <ul className="grid gap-1.5">
                  {config.demo_logins.slice(0, 5).map((d) => (
                    <li key={d.username}>
                      <button type="button" disabled={busy} onClick={() => { setUsername(d.username); void signIn(d.username, d.password); }}
                        className="flex w-full items-center justify-between gap-3 rounded-lg bg-surface px-3 py-2 text-left text-sm ring-1 ring-inset ring-line hover:ring-brand-400 focus-visible:outline-2 focus-visible:outline-brand-600 disabled:opacity-60">
                        <span className="min-w-0">
                          <span className="block truncate font-semibold">{d.name}</span>
                          <span className="block truncate text-xs text-ink-soft">{d.designation}</span>
                        </span>
                        <span className="shrink-0 rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-medium text-brand-800">{ROLE_LABEL[d.role] ?? d.role}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            )}
            {configError != null && mode === "password" && (
              <p className="text-sm text-ink-soft">Couldn't check the other sign-in options ({errorText(configError)}). Username and password still work.</p>
            )}
            <p className="flex items-center gap-2 text-sm text-ink-soft"><LifeBuoy aria-hidden="true" className="size-4" />Trouble signing in? Call your nodal officer.</p>
            <p role="note" className="flex items-start gap-2 rounded-xl bg-accent-50 p-3 text-[13px] text-accent-800 ring-1 ring-inset ring-accent-200">
              <FlaskConical aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
              <span><strong>SIMULATED DATA.</strong> This is a demo build; complaints are not submitted to any government department.</span>
            </p>
          </main>
        </div>
      </div>
    </div>
  );
}
