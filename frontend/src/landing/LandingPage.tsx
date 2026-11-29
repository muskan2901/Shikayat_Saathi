// Public landing page at "/": what Shikayat Saathi is, plus the front door for citizens (call or file online)
// and staff (console login at /admin). Static content only; no API calls, so it renders instantly.
// Look: light, monochrome, one saffron accent, a light-weight grotesk display face and lots of air.
import "@fontsource-variable/geist/wght.css";
import {
  ArrowRight,
  ArrowUpRight,
  BellRing,
  Building2,
  ChevronDown,
  ChevronsUp,
  CircleHelp,
  Construction,
  Droplets,
  ExternalLink,
  EyeOff,
  Headphones,
  Hourglass,
  Landmark,
  Languages,
  LogIn,
  MessageSquareText,
  Pause,
  Phone,
  PhoneCall,
  PhoneIncoming,
  Play,
  Repeat,
  Route,
  SearchX,
  Smartphone,
  Ticket,
  Zap,
  type LucideIcon,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { BrandMark, cx } from "../ui/kit";
import { SAMPLE_CALLS, type SampleCall } from "./sampleCalls";

export const HELPLINE_DISPLAY = "+91 22 6809 2953";
export const HELPLINE_TEL = "tel:+912268092953";
export const COMPLAINT_PATH = "/complaint";
export const STAFF_PATH = "/admin";

const wrap = "mx-auto w-full max-w-6xl px-5 sm:px-8";
const display = "font-display font-normal tracking-[-0.025em] text-[#101010] text-balance";
const h2 = cx(display, "text-4xl leading-[1.08] sm:text-5xl");
const lead = "text-lg leading-relaxed text-zinc-500 text-pretty";
const section = "py-16 sm:py-20";
const pillDark =
  "inline-flex items-center justify-center gap-2 rounded-full bg-[#101010] px-5 py-2.5 font-medium text-white transition duration-200 hover:bg-zinc-800 active:scale-[0.98] focus-visible:outline-accent-500";
const dots = "bg-[radial-gradient(#d4d4d8_1px,transparent_1px)] [background-size:14px_14px]";
const ease = "ease-[cubic-bezier(0.2,0.8,0.2,1)]";
const DEVANAGARI = /[ऀ-ॿ]/;

function usePrefersReducedMotion() {
  const [reduced, setReduced] = useState(() => window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const on = () => setReduced(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return reduced;
}

/** Fades and lifts its children in the first time they scroll into view. */
function Reveal({ children, delay = 0, className }: { children: ReactNode; delay?: number; className?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const reduced = usePrefersReducedMotion();
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || reduced || seen) return;
    const io = new IntersectionObserver(
      ([e]) => {
        if (e.isIntersecting) {
          setSeen(true);
          io.disconnect();
        }
      },
      { rootMargin: "0px 0px -10% 0px" },
    );
    io.observe(el);
    return () => io.disconnect();
  }, [reduced, seen]);
  const visible = reduced || seen;
  return (
    <div
      ref={ref}
      style={{ transitionDelay: visible ? `${delay}ms` : "0ms" }}
      className={cx("transition-[opacity,transform,filter] duration-700", ease, visible ? "translate-y-0 opacity-100 blur-0" : "translate-y-6 opacity-0 blur-[2px]", className)}
    >
      {children}
    </div>
  );
}

export default function LandingPage() {
  useEffect(() => {
    document.documentElement.lang = "en";
    document.title = "Shikayat Saathi · One number for every complaint";
  }, []);

  return (
    <div className="min-h-dvh overflow-x-clip bg-[#F9FAFB] font-display text-[#101010] antialiased">
      <a href="#main" className="sr-only z-[60] rounded-full bg-white px-4 py-2 font-medium shadow-pop focus:not-sr-only focus:fixed focus:left-4 focus:top-4">
        Skip to content
      </a>
      <Header />
      <main id="main">
        <Hero />
        <ProblemMarquee />
        <UseCases />
        <Problem />
        <HowItWorks />
        <Departments />
        <Citizens />
        <FinalCall />
      </main>
      <Footer />
      {/* Phones only: desktop has the number in the header. Sits under the menu overlay (z-30). */}
      <a
        href={HELPLINE_TEL}
        aria-label={`Call Shikayat Saathi on ${HELPLINE_DISPLAY}`}
        className="fixed bottom-5 right-5 z-20 grid size-14 place-items-center rounded-2xl bg-[#101010] text-white shadow-pop transition duration-300 hover:-translate-y-1 focus-visible:outline-accent-500 md:hidden"
      >
        <PhoneCall aria-hidden="true" className="size-6" />
      </a>
    </div>
  );
}

// ---------------------------------------------------------------- Use-case data (copy + recorded sample calls)

type UseCase = { id: string; title: string; dept: string; hi: string; text: string; icon: LucideIcon; call: SampleCall };

const USE_CASE_COPY: Omit<UseCase, "call">[] = [
  {
    id: "light",
    title: "Street light out, pothole, garbage",
    dept: "Municipal",
    hi: "नगर निगम",
    icon: Building2,
    text: "Saathi asks only for what's missing, where and since when, and files it with the ward officer for that area.",
  },
  {
    id: "water",
    title: "No water, or dirty water",
    dept: "Water supply",
    hi: "पानी",
    icon: Droplets,
    text: "Routed to the water office for the caller's area, with a deadline to acknowledge and act. Saathi copes with a noisy home.",
  },
  {
    id: "power",
    title: "Power cut or a wrong bill",
    dept: "Electricity",
    hi: "बिजली",
    icon: Zap,
    text: "An angry caller on a busy road: Saathi stays calm, takes the consumer number and sends it to the electricity office.",
  },
  {
    id: "fraud",
    title: "UPI or phone scam",
    dept: "Cyber fraud",
    hi: "साइबर ठगी",
    icon: Smartphone,
    text: "Saathi calms a panicked caller, warns them never to share an OTP or PIN, and files it straight to the cyber cell.",
  },
  {
    id: "bank",
    title: "Bank charges, failed refunds, faulty products",
    dept: "Banking · Consumer",
    hi: "बैंक · उपभोक्ता",
    icon: Landmark,
    text: "Refunds that never came and charges nobody explained, routed to the banking or consumer desk.",
  },
];

const USE_CASES: UseCase[] = USE_CASE_COPY.flatMap((u) => {
  const call = SAMPLE_CALLS.find((c) => c.id === u.id);
  return call ? [{ ...u, call }] : [];
});

const fmt = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

// ---------------------------------------------------------------- Header with mega-menus

type MenuLink = { label: string; href: string; note?: string };
type Menu = { id: string; label: string; columns: { heading: string; links: MenuLink[] }[] };

const MENUS: Menu[] = [
  {
    id: "use",
    label: "Use cases",
    columns: [
      {
        heading: "Civic",
        links: [
          { label: "Street lights, potholes, garbage", href: "#use-case-light" },
          { label: "No water, or dirty water", href: "#use-case-water" },
          { label: "Power cuts and wrong bills", href: "#use-case-power" },
        ],
      },
      {
        heading: "Money",
        links: [
          { label: "UPI and phone scams", href: "#use-case-fraud" },
          { label: "Bank charges, refunds, faulty products", href: "#use-case-bank" },
        ],
      },
    ],
  },
  {
    id: "citizens",
    label: "For citizens",
    columns: [
      {
        heading: "File a complaint",
        links: [
          { label: `Call ${HELPLINE_DISPLAY}`, href: HELPLINE_TEL },
          { label: "File online", href: COMPLAINT_PATH },
          { label: "Listen to sample calls", href: "#use-cases" },
        ],
      },
      {
        heading: "What you get",
        links: [
          { label: "Any language", href: "#citizens", note: "Hindi, Hinglish, English" },
          { label: "SMS ticket and callbacks", href: "#citizens" },
          { label: "How it works", href: "#how" },
        ],
      },
    ],
  },
  {
    id: "departments",
    label: "For departments",
    columns: [
      {
        heading: "Console",
        links: [
          { label: "Staff login", href: STAFF_PATH },
          { label: "Every complaint, one console", href: "#departments" },
          { label: "Deadlines and escalation", href: "#how" },
        ],
      },
      {
        heading: "Why it matters",
        links: [{ label: "Problems go silent", href: "#problem" }],
      },
    ],
  },
];

function Header() {
  const [open, setOpen] = useState<string | null>(null);
  const [scrolled, setScrolled] = useState(false);
  const [progress, setProgress] = useState(0);
  const closeTimer = useRef<number | undefined>(undefined);
  const openedBy = useRef<"hover" | "click">("click");
  const headerRef = useRef<HTMLElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const buttons = useRef<Record<string, HTMLButtonElement | null>>({});

  useEffect(() => {
    let frame = 0;
    const on = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const max = document.documentElement.scrollHeight - window.innerHeight;
        setScrolled(window.scrollY > 8);
        setProgress(max > 0 ? Math.min(1, window.scrollY / max) : 0);
      });
    };
    on();
    window.addEventListener("scroll", on, { passive: true });
    window.addEventListener("resize", on);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", on);
      window.removeEventListener("resize", on);
    };
  }, []);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      buttons.current[open]?.focus();
      setOpen(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  const showOnHover = (id: string) => {
    window.clearTimeout(closeTimer.current);
    openedBy.current = "hover";
    setOpen(id);
  };
  const hide = () => {
    window.clearTimeout(closeTimer.current);
    closeTimer.current = window.setTimeout(() => setOpen(null), 120);
  };
  const onButtonClick = (id: string, viaKeyboard: boolean) => {
    window.clearTimeout(closeTimer.current);
    // A click on a menu that hover just opened keeps it open (it would otherwise flash shut).
    if (open === id && openedBy.current === "hover" && !viaKeyboard) {
      openedBy.current = "click";
      return;
    }
    const next = open === id ? null : id;
    openedBy.current = "click";
    setOpen(next);
    // Keyboard users go straight into the panel; Tab then walks its links in order.
    if (next && viaKeyboard) requestAnimationFrame(() => panelRef.current?.querySelector<HTMLAnchorElement>("a")?.focus());
  };
  const menu = MENUS.find((m) => m.id === open);

  return (
    <>
      {/* Blur and dim the page while a menu is open, like a sheet sliding over it. */}
      <div
        aria-hidden="true"
        onClick={() => setOpen(null)}
        className={cx(
          "fixed inset-0 z-30 bg-zinc-900/10 backdrop-blur-[6px] transition-opacity duration-300",
          open ? "opacity-100" : "pointer-events-none opacity-0",
        )}
      />
      <header
        ref={headerRef}
        onMouseLeave={() => openedBy.current === "hover" && hide()}
        onBlur={(e) => {
          if (!headerRef.current?.contains(e.relatedTarget as Node | null)) setOpen(null);
        }}
        className={cx(
          "sticky top-0 z-40 transition-[background-color,box-shadow] duration-300",
          scrolled || open ? "bg-[#F9FAFB]/90 shadow-[0_1px_0_rgb(0_0_0/0.06)] backdrop-blur-md" : "bg-transparent",
        )}
      >
        <div className={cx(wrap, "flex h-16 items-center justify-between gap-3")}>
          <a href="/" className="group flex min-w-0 items-center gap-2 rounded-full sm:gap-2.5" aria-label="Shikayat Saathi home">
            <BrandMark className="size-8 shrink-0 transition-transform duration-500 group-hover:rotate-[-8deg] group-hover:scale-105" />
            <span className="whitespace-nowrap text-base font-medium tracking-tight sm:text-lg">Shikayat Saathi</span>
          </a>
          <nav aria-label="Primary" className="hidden items-center gap-1 text-[15px] md:flex">
            {MENUS.map((m) => {
              const on = open === m.id;
              return (
                <button
                  key={m.id}
                  ref={(el) => {
                    buttons.current[m.id] = el;
                  }}
                  type="button"
                  aria-expanded={on}
                  aria-controls="mega-menu"
                  onMouseEnter={() => showOnHover(m.id)}
                  onClick={(e) => onButtonClick(m.id, e.detail === 0)}
                  className={cx("inline-flex items-center gap-1 rounded-full px-3.5 py-2 transition-colors duration-200", on ? "text-[#101010]" : "text-zinc-600 hover:text-[#101010]")}
                >
                  {m.label}
                  <ChevronDown aria-hidden="true" className={cx("size-4 transition-transform duration-300", ease, on && "rotate-180")} />
                </button>
              );
            })}
            <a href={COMPLAINT_PATH} onMouseEnter={hide} className="rounded-full px-3.5 py-2 text-zinc-600 transition-colors duration-200 hover:text-[#101010]">
              File online
            </a>
          </nav>
          <div className="flex items-center gap-1 sm:gap-2" onMouseEnter={() => openedBy.current === "hover" && hide()}>
            <a href={STAFF_PATH} className="whitespace-nowrap rounded-full px-2 py-2 text-sm text-zinc-600 transition-colors hover:text-[#101010] sm:px-3 sm:text-[15px]">
              Staff login
            </a>
            <a href={HELPLINE_TEL} className={cx(pillDark, "whitespace-nowrap !px-3.5 !py-2 text-sm tabular-nums sm:!px-4 sm:text-[15px]")} aria-label={`Call ${HELPLINE_DISPLAY}`}>
              <Phone aria-hidden="true" className="size-4" />
              <span className="lg:hidden">Call now</span>
              <span className="hidden lg:inline">{HELPLINE_DISPLAY}</span>
            </a>
          </div>
        </div>

        {/* The panel animates its height (grid rows 0fr → 1fr), so it slides open without measuring. */}
        <div
          id="mega-menu"
          ref={panelRef}
          onMouseEnter={() => window.clearTimeout(closeTimer.current)}
          className={cx("grid transition-[grid-template-rows,opacity] duration-[450ms]", ease, open ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0")}
        >
          <div className="overflow-hidden">
            <div className={cx(wrap, "pb-10 pt-4")}>
              {menu && (
                <div key={menu.id} className="flex animate-rise-in flex-wrap gap-x-20 gap-y-8 md:pl-[11.5rem]">
                  {menu.columns.map((col) => (
                    <div key={col.heading}>
                      <p className="text-[13px] text-zinc-500">{col.heading}</p>
                      <ul className="mt-3 space-y-2.5">
                        {col.links.map((l) => (
                          <li key={l.label}>
                            <a href={l.href} onClick={() => setOpen(null)} className="group inline-flex items-center gap-2 rounded text-base text-[#101010]">
                              <span className="bg-[linear-gradient(currentColor,currentColor)] bg-[length:0%_1px] bg-left-bottom bg-no-repeat pb-0.5 transition-[background-size] duration-300 group-hover:bg-[length:100%_1px]">
                                {l.label}
                              </span>
                              {l.note && <span className="text-sm text-zinc-500">{l.note}</span>}
                            </a>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Reading progress: a rounded saffron line along the header's bottom edge, growing as you scroll. */}
        <div aria-hidden="true" className={cx("pointer-events-none absolute inset-x-0 bottom-0 h-[3px] transition-opacity duration-300", scrolled ? "opacity-100" : "opacity-0")}>
          <div
            className="h-full rounded-full bg-gradient-to-r from-accent-400 to-accent-500 shadow-[0_0_10px_rgb(245_138_31/0.55)] transition-[width] duration-150 ease-out"
            style={{ width: `${progress * 100}%` }}
          />
        </div>
      </header>
    </>
  );
}

// ---------------------------------------------------------------- 1. Hero

/** Staggered entrance for the hero, once on load. */
function Rise({ children, step, className }: { children: ReactNode; step: number; className?: string }) {
  return (
    <div className={cx("animate-[rise-in_700ms_cubic-bezier(0.2,0.8,0.2,1)_both]", className)} style={{ animationDelay: `${120 + step * 110}ms` }}>
      {children}
    </div>
  );
}

const ROTATING = ["pothole.", "water cut.", "wrong bill.", "UPI scam.", "complaint."];

/** "One number for every ___": cycles through everyday problems, ending on "complaint". */
function RotatingWord() {
  const reduced = usePrefersReducedMotion();
  const [i, setI] = useState(0);
  useEffect(() => {
    if (reduced) return;
    const tm = window.setTimeout(() => setI((n) => (n + 1) % ROTATING.length), i === ROTATING.length - 1 ? 3600 : 1700);
    return () => window.clearTimeout(tm);
  }, [i, reduced]);
  const word = reduced ? "complaint." : ROTATING[i];
  return (
    <span aria-hidden="true" className="relative block h-[1.08em] overflow-hidden">
      <span key={word} className="block animate-[word-in_520ms_cubic-bezier(0.2,0.8,0.2,1)_both] text-accent-500">
        {word}
      </span>
    </span>
  );
}

function Hero() {
  return (
    <section aria-labelledby="hero-title" className="relative pb-10 pt-10 sm:pt-14 lg:pb-16">
      <div aria-hidden="true" className={cx("pointer-events-none absolute inset-0 -z-10 [mask-image:radial-gradient(ellipse_70%_60%_at_70%_40%,black,transparent)]", dots)} />
      <div className={cx(wrap, "grid items-center gap-12 lg:min-h-[min(calc(100dvh-9rem),46rem)] lg:grid-cols-[1.1fr_0.9fr] lg:gap-10")}>
        <div className="text-center lg:text-left">
          <Rise step={0}>
            <p className="inline-flex items-center gap-2 rounded-full bg-white px-3 py-1 text-[13px] text-zinc-600 ring-1 ring-zinc-200">
              <span aria-hidden="true" className="size-1.5 rounded-full bg-accent-500" />
              Hackathon prototype · complaints are simulated
            </p>
          </Rise>
          <Rise step={1}>
            <h1 id="hero-title" className={cx(display, "mt-6 text-5xl leading-[1.04] sm:text-6xl lg:text-[4.6rem]")}>
              <span className="sr-only">One number for every complaint</span>
              <span aria-hidden="true" className="block">One number</span>
              <span aria-hidden="true" className="block">for every</span>
              <RotatingWord />
            </h1>
          </Rise>
          <Rise step={2}>
            <p className={cx(lead, "mx-auto mt-6 max-w-xl sm:text-xl lg:mx-0")}>
              Say it in Hindi, Hinglish or English. Saathi files it with the right officer, and keeps following up until it's fixed.
            </p>
            <p lang="hi" className="mt-2 text-base text-zinc-500">
              हर शिकायत के लिए एक नंबर। आपकी भाषा में।
            </p>
          </Rise>
          <Rise step={3}>
            <div className="mx-auto mt-8 flex w-full max-w-md flex-col items-stretch gap-2 rounded-[1.75rem] bg-white p-2 shadow-raised ring-1 ring-zinc-200 transition-shadow duration-300 hover:shadow-pop sm:flex-row sm:items-center sm:rounded-full sm:p-1.5 sm:pl-5 lg:mx-0">
              <span className="flex flex-1 items-center justify-center gap-2 py-1.5 sm:justify-start sm:py-0">
                <span aria-hidden="true" className="text-lg">🇮🇳</span>
                <span className="whitespace-nowrap text-lg tabular-nums tracking-tight">{HELPLINE_DISPLAY}</span>
              </span>
              <a href={HELPLINE_TEL} className={cx(pillDark, "shrink-0")}>
                <Phone aria-hidden="true" className="size-4" />
                Call Saathi
              </a>
            </div>
            <div className="mt-4 flex flex-wrap items-center justify-center gap-x-6 gap-y-2 text-[15px] text-zinc-500 lg:justify-start">
              <a href="#use-cases" className="inline-flex items-center gap-1.5 hover:text-[#101010]">
                <Headphones aria-hidden="true" className="size-4" />
                Listen to sample calls
              </a>
              <a href={COMPLAINT_PATH} className="group inline-flex items-center gap-1 hover:text-[#101010]">
                Or file online <ArrowRight aria-hidden="true" className="size-4 transition-transform duration-300 group-hover:translate-x-0.5" />
              </a>
            </div>
          </Rise>
        </div>

        <Rise step={4}>
          <HeroVisual />
        </Rise>
      </div>
    </section>
  );
}

/** What happens after the call, floating around the phone. */
const AFTER_CALL: { icon: LucideIcon; title: string; sub: string; pos: string; delay: number }[] = [
  { icon: Ticket, title: "Ticket filed", sub: "SMS sent to the caller", pos: "right-0 top-10 sm:-right-4 lg:-right-10", delay: 900 },
  { icon: Route, title: "Routed to the water office", sub: "Aliganj · reply due today", pos: "-left-2 top-[42%] sm:-left-8 lg:-left-16", delay: 1300 },
  { icon: BellRing, title: "Reminder set", sub: "Escalates if there's no action", pos: "bottom-16 right-0 sm:-right-6 lg:-right-12", delay: 1700 },
];

function HeroVisual() {
  const water = USE_CASES.find((u) => u.id === "water") ?? USE_CASES[0];
  if (!water) return null;
  return (
    <div className="relative mx-auto w-full max-w-[420px] py-4">
      <div aria-hidden="true" className="pointer-events-none absolute inset-6 rounded-full bg-[radial-gradient(circle,rgb(245_138_31/0.22),transparent_65%)] blur-2xl" />
      <div className="relative mx-auto w-[290px]">
        <CallPhone useCase={water} preview />
      </div>
      {AFTER_CALL.map((c) => (
        <div
          key={c.title}
          aria-hidden="true"
          className={cx("absolute z-10 hidden animate-[rise-in_700ms_cubic-bezier(0.2,0.8,0.2,1)_both] sm:block", c.pos)}
          style={{ animationDelay: `${c.delay}ms` }}
        >
          <div className="flex animate-[float_6s_ease-in-out_infinite] items-center gap-2.5 rounded-2xl bg-white/95 py-2.5 pl-2.5 pr-4 shadow-pop ring-1 ring-zinc-200 backdrop-blur" style={{ animationDelay: `${c.delay}ms` }}>
            <span className="grid size-8 place-items-center rounded-xl bg-[#101010] text-white">
              <c.icon className="size-4" />
            </span>
            <span className="leading-tight">
              <span className="block text-[13px] font-medium">{c.title}</span>
              <span className="block text-[11px] text-zinc-500">{c.sub}</span>
            </span>
          </div>
        </div>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------- Phone mock that plays a recorded call

/** Only one recording plays at a time across the page. */
const PLAY_EVENT = "saathi:play";

function CallPhone({ useCase, preview, autoStart, onPlayingChange }: { useCase: UseCase; preview?: boolean; autoStart?: boolean; onPlayingChange?: (playing: boolean) => void }) {
  const { call } = useCase;
  const reduced = usePrefersReducedMotion();
  const audioRef = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [started, setStarted] = useState(false);
  const [t, setT] = useState(0);
  const [loopShown, setLoopShown] = useState(reduced ? call.lines.length : 1);
  const [playError, setPlayError] = useState<string | null>(null);

  // Silent preview: bubbles arrive one by one on a loop until someone presses play.
  useEffect(() => {
    if (started || reduced) return;
    const tm = window.setTimeout(() => setLoopShown((n) => (n >= call.lines.length ? 1 : n + 1)), loopShown >= call.lines.length ? 4200 : 1700);
    return () => window.clearTimeout(tm);
  }, [loopShown, started, reduced, call.lines.length]);

  // While playing, follow the audio clock every frame so bubbles land exactly when each line starts.
  useEffect(() => {
    if (!playing) return;
    let frame = 0;
    const tick = () => {
      setT(audioRef.current?.currentTime ?? 0);
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing]);

  useEffect(() => onPlayingChange?.(playing), [playing, onPlayingChange]);

  // Another phone started playing: stop this one.
  useEffect(() => {
    const other = (e: Event) => {
      if ((e as CustomEvent<string>).detail !== `${call.id}-${preview ? "hero" : "list"}`) audioRef.current?.pause();
    };
    window.addEventListener(PLAY_EVENT, other);
    return () => window.removeEventListener(PLAY_EVENT, other);
  }, [call.id, preview]);

  const play = useCallback(async () => {
    const a = audioRef.current;
    if (!a) return;
    window.dispatchEvent(new CustomEvent(PLAY_EVENT, { detail: `${call.id}-${preview ? "hero" : "list"}` }));
    if (a.ended || a.currentTime >= call.duration - 0.2) a.currentTime = 0;
    try {
      await a.play();
      setStarted(true);
      setPlayError(null);
    } catch (err) {
      // NotAllowedError: the browser wants a user gesture first (autoStart); AbortError: a pause or remount
      // interrupted play(). Both just leave the Play button for the user. Anything else is a real load failure.
      const benign = err instanceof DOMException && (err.name === "NotAllowedError" || err.name === "AbortError");
      setPlayError(benign ? null : "Couldn't play this recording. Check your connection and try again.");
      if (!benign) console.error(`Sample call "${call.id}" failed to play from ${call.src}`, err);
    }
  }, [call.id, call.src, call.duration, preview]);

  useEffect(() => {
    if (autoStart) void play();
    // Leaving the page section (unmount): stop the audio.
    const a = audioRef.current;
    return () => a?.pause();
  }, [autoStart, play]);

  const shown = started ? Math.max(1, call.lines.filter((l) => l.at <= t + 0.05).length) : reduced ? call.lines.length : loopShown;
  const speaking = started && playing ? call.lines.findIndex((l) => t >= l.at && t <= l.at + l.dur) : -1;
  const pct = started ? Math.min(1, t / call.duration) : 0;
  const BARS = 34;

  return (
    <div className="rounded-[2.6rem] bg-white p-2 text-left shadow-pop ring-1 ring-zinc-200">
      <audio
        ref={audioRef}
        src={call.src}
        preload="none"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => {
          setPlaying(false);
          setT(call.duration);
        }}
        onError={() => setPlayError("Couldn't load this recording. Check your connection and try again.")}
      />
      <div className="flex h-[460px] flex-col overflow-hidden rounded-[2.1rem] bg-[#F9FAFB] ring-1 ring-zinc-100">
        <div aria-hidden="true" className="mx-auto mt-2.5 h-5 w-24 rounded-full bg-zinc-200/80" />
        <div className="flex items-center gap-2.5 px-4 pb-2.5 pt-3">
          <BrandMark className="size-8 shrink-0" />
          <div className="min-w-0 leading-tight">
            <p className="text-sm font-medium">Saathi voice line</p>
            <p className="flex items-center gap-1 truncate text-xs text-zinc-500">
              <span className={cx("size-1.5 shrink-0 rounded-full bg-indiagreen", playing && "animate-pulse")} />
              {playing ? `Live · ${fmt(t)}` : "Sample call"} · {useCase.dept}
            </p>
          </div>
        </div>
        <p className="mx-4 mb-2 truncate rounded-full bg-white px-3 py-1 text-[11px] text-zinc-500 ring-1 ring-zinc-200">Caller: {call.caller}</p>

        {/* Transcript of the recording: a real list for screen readers, bubbles for everyone else. */}
        <ol aria-label={`Transcript: ${useCase.title}`} className="flex flex-1 flex-col justify-end gap-2 overflow-hidden px-3">
          {call.lines.slice(0, shown).map((l, i) => (
            <li
              key={`${call.id}-${i}`}
              lang={DEVANAGARI.test(l.text) ? "hi" : undefined}
              className={cx(
                "max-w-[86%] animate-bubble-in rounded-2xl px-3 py-2 text-[13px] leading-snug transition-shadow",
                l.who === "saathi" ? "self-start rounded-bl-md bg-white text-[#101010] ring-1 ring-zinc-200" : "self-end rounded-br-md bg-[#101010] text-white",
                speaking === i && (l.who === "saathi" ? "ring-2 ring-accent-400" : "shadow-[0_0_0_2px_rgb(245_138_31)]"),
              )}
            >
              <span className="sr-only">{l.who === "saathi" ? "Saathi: " : "Caller: "}</span>
              {l.text}
            </li>
          ))}
        </ol>

        {/* Player: the waveform doubles as the progress bar. */}
        <div className="m-3 flex items-center gap-2.5 rounded-full bg-white p-1.5 pr-4 ring-1 ring-zinc-200">
          <button
            type="button"
            onClick={() => (playing ? audioRef.current?.pause() : void play())}
            aria-label={playing ? `Pause the sample call: ${useCase.title}` : `Play the sample call: ${useCase.title} (${fmt(call.duration)})`}
            className="grid size-9 shrink-0 place-items-center rounded-full bg-[#101010] text-white transition hover:bg-zinc-800 active:scale-95"
          >
            {playing ? <Pause aria-hidden="true" className="size-4" /> : <Play aria-hidden="true" className="ml-0.5 size-4" />}
          </button>
          <div aria-hidden="true" className="flex h-7 flex-1 items-center justify-between">
            {Array.from({ length: BARS }, (_, i) => (
              <span
                key={i}
                className={cx("w-[2px] rounded-full transition-colors", i / BARS < pct ? "bg-accent-500" : "bg-zinc-300", playing && !reduced && "animate-wave")}
                style={{ height: `${8 + ((i * 37) % 16)}px`, animationDelay: `${(i % 9) * 0.09}s` }}
              />
            ))}
          </div>
          <span className="shrink-0 text-[11px] tabular-nums text-zinc-500">{started ? fmt(Math.max(0, call.duration - t)) : fmt(call.duration)}</span>
        </div>
        {playError && (
          <p role="alert" className="-mt-1 mb-3 px-4 text-[11px] text-vermilion-dark">
            {playError}
          </p>
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- 2. Problem marquee

const MARQUEE = [
  "Street light out for weeks",
  "Pothole on the main road",
  "No water for three days",
  "Electricity bill 6× too high",
  "Garbage not collected",
  "UPI scam, ₹15,000 gone",
  "Refund never came",
  "Open drain near the school",
  "Power cut every evening",
  "Bank charges nobody explained",
];

function ProblemMarquee() {
  return (
    <section aria-label="Everyday problems people put up with" className="mt-16 overflow-hidden py-6">
      <p className="text-center text-sm text-zinc-500">Problems people live with every day, and never report</p>
      <div className="relative mt-6 [mask-image:linear-gradient(to_right,transparent,black_12%,black_88%,transparent)]">
        <ul className="flex w-max animate-marquee gap-3 hover:[animation-play-state:paused]">
          {[...MARQUEE, ...MARQUEE].map((m, i) => (
            <li
              key={i}
              aria-hidden={i >= MARQUEE.length || undefined}
              className="whitespace-nowrap rounded-full bg-white px-4 py-2 text-[15px] text-zinc-600 ring-1 ring-zinc-200"
            >
              {m}
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

// ---------------------------------------------------------------- 3. Use cases with recorded calls (signature section)

function UseCases() {
  const reduced = usePrefersReducedMotion();
  const [active, setActive] = useState(0);
  const [autoAdvance, setAutoAdvance] = useState(!reduced);
  const [audioPlaying, setAudioPlaying] = useState(false);
  const [startToken, setStartToken] = useState(0);
  const phoneRef = useRef<HTMLDivElement>(null);

  // Slideshow until someone interacts; never while a recording plays.
  useEffect(() => {
    if (!autoAdvance || reduced || audioPlaying) return;
    const tm = window.setTimeout(() => setActive((a) => (a + 1) % USE_CASES.length), 10000);
    return () => window.clearTimeout(tm);
  }, [active, autoAdvance, reduced, audioPlaying]);

  // Deep links from the header menu (#use-case-water etc.) select that case.
  useEffect(() => {
    const fromHash = () => {
      const id = window.location.hash.replace("#use-case-", "");
      const i = USE_CASES.findIndex((u) => u.id === id);
      if (i >= 0) {
        setActive(i);
        setAutoAdvance(false);
      }
    };
    fromHash();
    window.addEventListener("hashchange", fromHash);
    return () => window.removeEventListener("hashchange", fromHash);
  }, []);

  const choose = (i: number) => {
    setActive(i);
    setAutoAdvance(false);
    setStartToken((n) => n + 1); // a click is a user gesture: start that call's recording
    // Phones stack the player under the list: bring it into view so the click visibly does something.
    if (window.matchMedia("(max-width: 1023px)").matches) {
      requestAnimationFrame(() => phoneRef.current?.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "center" }));
    }
  };

  const onPlayingChange = useCallback((p: boolean) => {
    setAudioPlaying(p);
    if (p) setAutoAdvance(false);
  }, []);

  const u = USE_CASES[active];
  if (!u) return null;
  return (
    <section id="use-cases" aria-labelledby="use-title" className={cx("scroll-mt-20", section)}>
      <div className={cx(wrap, "grid gap-10 lg:grid-cols-[0.9fr_1.1fr] lg:gap-14")}>
        <Reveal>
          <p className="flex items-center gap-2.5 text-[15px] text-zinc-500">
            <span aria-hidden="true" className="size-2.5 rotate-45 bg-accent-500" />
            Not just street lights
          </p>
          <h2 id="use-title" className={cx(h2, "mt-3 max-w-lg")}>
            One call for every everyday problem
          </h2>
          <p className={cx(lead, "mt-4 max-w-md text-base")}>
            Tap a problem to hear how Saathi handles it: an angry caller on a noisy road, an aunty with the TV on, a panicked scam victim.
          </p>
          <ul className="mt-8 divide-y divide-zinc-200 border-y border-zinc-200">
            {USE_CASES.map((c, i) => {
              const on = i === active;
              return (
                <li key={c.id} id={`use-case-${c.id}`} className="scroll-mt-24">
                  <button type="button" aria-pressed={on} onClick={() => choose(i)} className="group flex w-full items-start gap-4 py-5 text-left">
                    <c.icon aria-hidden="true" className={cx("mt-1 size-5 shrink-0 transition-colors duration-300", on ? "text-[#101010]" : "text-zinc-400 group-hover:text-zinc-600")} />
                    <span className="min-w-0 flex-1">
                      <span className={cx("block text-xl leading-snug tracking-tight transition-colors duration-300", on ? "text-[#101010]" : "text-zinc-500 group-hover:text-zinc-700")}>{c.title}</span>
                      <span className={cx("grid transition-[grid-template-rows,opacity] duration-500", ease, on ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0")}>
                        <span className="overflow-hidden">
                          <span className="block pt-2 text-[15px] leading-relaxed text-zinc-500">{c.text}</span>
                          <span className="mt-2 inline-flex items-center gap-1.5 text-[13px] font-medium text-[#101010]">
                            <Headphones aria-hidden="true" className="size-3.5" />
                            {on && audioPlaying ? "Playing the call" : `Play the call · ${fmt(c.call.duration)}`}
                          </span>
                        </span>
                      </span>
                      {on && autoAdvance && !reduced && !audioPlaying && (
                        <span aria-hidden="true" className="mt-3 block h-px overflow-hidden bg-zinc-200">
                          <span key={active} className="block h-full origin-left animate-[progress_10s_linear_both] bg-[#101010]" />
                        </span>
                      )}
                    </span>
                    <span className="shrink-0 rounded-full bg-zinc-100 px-2.5 py-1 text-xs text-zinc-600 ring-1 ring-inset ring-zinc-200">{c.dept}</span>
                  </button>
                </li>
              );
            })}
            <li>
              <a href={COMPLAINT_PATH} className="group flex items-center gap-4 py-5 text-zinc-500 hover:text-[#101010]">
                <CircleHelp aria-hidden="true" className="size-5 shrink-0 text-zinc-400" />
                <span className="text-xl tracking-tight">Anything else? File it online</span>
                <ArrowUpRight aria-hidden="true" className="ml-auto size-5 transition-transform duration-300 group-hover:-translate-y-0.5 group-hover:translate-x-0.5" />
              </a>
            </li>
          </ul>
        </Reveal>

        <Reveal delay={120}>
          <div ref={phoneRef} className={cx("relative flex min-h-[580px] items-center justify-center rounded-3xl bg-white px-4 py-12 ring-1 ring-zinc-200", dots)}>
            <div key={`${u.id}-${startToken}`} className="w-[290px] animate-[rise-in_500ms_cubic-bezier(0.2,0.8,0.2,1)_both]">
              <CallPhone useCase={u} autoStart={startToken > 0} onPlayingChange={onPlayingChange} />
            </div>
            <p className="absolute left-5 top-5 text-xs text-zinc-500">
              <span lang="hi">{u.hi}</span> · {u.dept}
            </p>
            <p className="absolute inset-x-5 bottom-4 text-center text-[11px] text-zinc-500">Recreated sample calls with synthetic voices. Names and places are made up.</p>
          </div>
        </Reveal>
      </div>
    </section>
  );
}

// ---------------------------------------------------------------- 4. Problem

const STATS: { value: string; unit: string; text: string; source: string; href?: string }[] = [
  {
    value: "26.15",
    unit: "lakh",
    text: "new grievances on CPGRAMS in 2024 alone.",
    source: "PIB",
    href: "https://pib.gov.in/PressReleasePage.aspx?PRID=2117810",
  },
  {
    value: "95.1%",
    unit: "",
    text: "of households have a phone, but only 26.8% of 15–24-year-olds can do basic online tasks.",
    source: "MoSPI CAMS 2022–23",
    href: "https://pib.gov.in/PressReleasePage.aspx?PRID=2063571",
  },
  {
    value: "₹22,845",
    unit: "cr",
    text: "lost to cyber fraud in 2024, across 36.4 lakh reports.",
    source: "MHA reply to the Lok Sabha",
  },
];

const LOOP: { icon: LucideIcon; text: string }[] = [
  { icon: Construction, text: "Something breaks" },
  { icon: SearchX, text: "No idea where to complain" },
  { icon: Hourglass, text: "So people let it be" },
  { icon: EyeOff, text: "The government never knows" },
  { icon: Repeat, text: "Nothing gets fixed" },
];

function Problem() {
  return (
    <section id="problem" aria-labelledby="problem-title" className={cx("scroll-mt-20", section)}>
      <div className={wrap}>
        <Reveal>
          <h2 id="problem-title" className={cx(h2, "mx-auto max-w-3xl text-center")}>
            Problems go silent. <span className="text-zinc-400">So nothing gets fixed.</span>
          </h2>
        </Reveal>
        <ol aria-label="Why everyday problems never get fixed" className="mx-auto mt-12 grid max-w-5xl gap-3 sm:grid-cols-5">
          {LOOP.map((l, i) => {
            const last = i === LOOP.length - 1;
            return (
              <li key={l.text} className="relative">
                <Reveal delay={i * 90} className="h-full">
                  <div className="flex h-full items-center gap-3 rounded-2xl bg-white px-4 py-4 ring-1 ring-zinc-200 sm:flex-col sm:py-6 sm:text-center">
                    <span className="w-5 shrink-0 text-xs tabular-nums text-zinc-500 sm:w-auto">0{i + 1}</span>
                    <l.icon aria-hidden="true" className={cx("size-5 shrink-0", last ? "text-vermilion" : "text-zinc-400")} />
                    <span className={cx("text-[15px] leading-snug", last ? "text-vermilion-dark" : "text-[#101010]")}>{l.text}</span>
                  </div>
                </Reveal>
                {!last && (
                  <ArrowRight aria-hidden="true" className="absolute -right-3 top-1/2 z-10 hidden size-4 -translate-y-1/2 rounded-full bg-[#F9FAFB] text-zinc-400 sm:block" />
                )}
              </li>
            );
          })}
        </ol>
        <p className="mt-4 text-center text-sm text-zinc-500">…and the next person faces the same problem.</p>

        <Reveal>
          <ul className="mt-16 grid gap-px overflow-hidden rounded-3xl bg-zinc-200 ring-1 ring-zinc-200 md:grid-cols-3">
            {STATS.map((s) => (
              <li key={s.value} className="flex flex-col bg-white p-8">
                <p className={cx(display, "text-5xl sm:text-6xl")}>
                  {s.value}
                  {s.unit && <span className="ml-1.5 text-2xl text-accent-700 sm:text-3xl">{s.unit}</span>}
                </p>
                <p className="mt-4 text-lg leading-snug text-zinc-600">{s.text}</p>
                <p className="mt-auto pt-6 text-xs text-zinc-500">
                  Source:{" "}
                  {s.href ? (
                    <a href={s.href} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 underline underline-offset-2 hover:text-[#101010]">
                      {s.source}
                      <ExternalLink aria-hidden="true" className="size-3" />
                      <span className="sr-only">(opens in a new tab)</span>
                    </a>
                  ) : (
                    s.source
                  )}
                </p>
              </li>
            ))}
          </ul>
        </Reveal>
      </div>
    </section>
  );
}

// ---------------------------------------------------------------- 5. How it works

const STEPS: { icon: LucideIcon; title: string; text: string }[] = [
  { icon: PhoneIncoming, title: "Call", text: "Speak the problem in your own words." },
  { icon: MessageSquareText, title: "AI files it", text: "The voice line understands, asks only what's missing, and files the complaint." },
  { icon: Route, title: "Routed", text: "It lands with the right office for your area and department." },
  { icon: BellRing, title: "Reminders", text: "Miss a deadline and the officer gets a reminder." },
  { icon: ChevronsUp, title: "Escalated", text: "Still nothing? It climbs to the office head, then state and national level." },
];

function HowItWorks() {
  return (
    <section id="how" aria-labelledby="how-title" className={cx("scroll-mt-20", section)}>
      <div className={wrap}>
        <Reveal>
          <h2 id="how-title" className={cx(h2, "text-center")}>
            One call. Then it keeps moving.
          </h2>
          <p className={cx(lead, "mx-auto mt-4 max-w-xl text-center")}>No forms, no portals, no chasing. Every step after the call happens on its own.</p>
        </Reveal>
        <Reveal delay={100}>
          <ol className="mt-12 grid gap-px overflow-hidden rounded-3xl bg-zinc-200 ring-1 ring-zinc-200 sm:grid-cols-2 lg:grid-cols-5">
            {STEPS.map((s, i) => (
              <li key={s.title} className="group flex flex-col bg-white p-6 transition-colors duration-300 hover:bg-zinc-50">
                <div className="flex items-center justify-between">
                  <s.icon aria-hidden="true" className="size-5 text-[#101010] transition-transform duration-500 group-hover:-translate-y-0.5 group-hover:text-accent-500" />
                  <span className="text-sm tabular-nums text-zinc-500">0{i + 1}</span>
                </div>
                <h3 className="mt-10 text-xl tracking-tight">{s.title}</h3>
                <p className="mt-1.5 text-[15px] leading-relaxed text-zinc-500">{s.text}</p>
              </li>
            ))}
          </ol>
        </Reveal>
      </div>
    </section>
  );
}

// ---------------------------------------------------------------- 6. Departments

const DEPT_METRICS: { value: string; label: string }[] = [
  { value: "7", label: "Departments" },
  { value: "11", label: "States" },
  { value: "141", label: "Offices" },
  { value: "4", label: "Escalation levels" },
];

const DEPT_POINTS = [
  "A national console, filtered by state, department and area",
  "Logins scoped to each officer's jurisdiction",
  "Deadlines and an escalation ladder on every complaint",
  "Call transcript and recording on every ticket",
];

function Departments() {
  return (
    <section id="departments" aria-labelledby="dept-title" className={cx("scroll-mt-20", section)}>
      <div className={wrap}>
        <Reveal className="text-center">
          <h2 id="dept-title" className={h2}>
            Every complaint, one console
          </h2>
          <p className={cx(lead, "mx-auto mt-4 max-w-xl")}>For departments: the citizen's own words, the call recording, and a deadline on every ticket.</p>
        </Reveal>

        <div className="mt-12 grid gap-4 lg:grid-cols-[1.35fr_0.65fr]">
          <Reveal>
            <figure className="overflow-hidden rounded-3xl bg-white ring-1 ring-zinc-200">
              <img
                src="/landing/console-overview.png"
                width={1440}
                height={1240}
                loading="lazy"
                decoding="async"
                alt="National overview in the console: open, breached and resolved counts, an India map by state, and a department-by-state breach table."
                className="block h-auto w-full"
              />
            </figure>
          </Reveal>
          <Reveal delay={140} className="flex flex-col gap-4">
            <div className="overflow-hidden rounded-3xl bg-zinc-200 ring-1 ring-zinc-200">
              <ul className="grid grid-cols-2 gap-px">
                {DEPT_METRICS.map((m) => (
                  <li key={m.label} className="bg-white p-5">
                    <p className={cx(display, "text-4xl text-indiagreen")}>{m.value}</p>
                    <p className="mt-1 text-sm text-zinc-500">{m.label}</p>
                  </li>
                ))}
              </ul>
              <p className="bg-white px-5 pb-4 pt-px text-xs text-zinc-500">In the demo dataset</p>
            </div>
            <figure className="overflow-hidden rounded-3xl bg-white ring-1 ring-zinc-200">
              <img
                src="/landing/ticket-timeline.png"
                width={740}
                height={798}
                loading="lazy"
                decoding="async"
                alt="A complaint's timeline: filed from an inbound voice call, auto-assigned, reminders, deadline breach and escalation."
                className="block h-auto w-full"
              />
            </figure>
          </Reveal>
        </div>

        <div className="mt-10 flex flex-col gap-8 lg:flex-row lg:items-end lg:justify-between">
          <ul className="grid gap-x-10 gap-y-3 sm:grid-cols-2">
            {DEPT_POINTS.map((t) => (
              <li key={t} className="flex items-start gap-2.5 text-[15px] text-zinc-600">
                <span aria-hidden="true" className="mt-2 size-1.5 shrink-0 rotate-45 bg-accent-500" />
                {t}
              </li>
            ))}
          </ul>
          <a href={STAFF_PATH} className={cx(pillDark, "shrink-0 self-start lg:self-auto")}>
            <LogIn aria-hidden="true" className="size-4" />
            Staff login
          </a>
        </div>
      </div>
    </section>
  );
}

// ---------------------------------------------------------------- 7. Citizens

const CITIZEN: { icon: LucideIcon; title: string; text: string }[] = [
  { icon: Languages, title: "Any language", text: "Hindi, Hinglish, English: talk the way you talk." },
  { icon: Ticket, title: "SMS ticket", text: "A ticket reference by SMS, the moment it's filed." },
  { icon: PhoneCall, title: "Callbacks", text: "We call you back with updates. No chasing." },
  { icon: EyeOff, title: "Number stays private", text: "Officers never see your phone number. Calls are masked." },
];

function Citizens() {
  return (
    <section id="citizens" aria-labelledby="citizens-title" className={cx("scroll-mt-20", section)}>
      <div className={cx(wrap, "grid gap-10 lg:grid-cols-[0.8fr_1.2fr] lg:items-start")}>
        <Reveal>
          <h2 id="citizens-title" className={h2}>
            Just talk. <br className="max-sm:hidden" />
            We do the paperwork.
          </h2>
          <p className={cx(lead, "mt-4")}>For citizens. No app to install, no form to fill.</p>
        </Reveal>
        <Reveal delay={120}>
          <ul className="grid gap-px overflow-hidden rounded-3xl bg-zinc-200 ring-1 ring-zinc-200 sm:grid-cols-2">
            {CITIZEN.map((c) => (
              <li key={c.title} className="group bg-white p-6 transition-colors duration-300 hover:bg-zinc-50">
                <c.icon aria-hidden="true" className="size-5 text-accent-500 transition-transform duration-500 group-hover:-translate-y-0.5" />
                <h3 className="mt-6 text-xl tracking-tight">{c.title}</h3>
                <p className="mt-1.5 text-[15px] leading-relaxed text-zinc-500">{c.text}</p>
              </li>
            ))}
          </ul>
        </Reveal>
      </div>
    </section>
  );
}

// ---------------------------------------------------------------- 8. Closing call to action

function FinalCall() {
  return (
    <section aria-labelledby="cta-title" className="pb-16 pt-4 sm:pb-20">
      <div className={wrap}>
        <Reveal>
          <div className="relative overflow-hidden rounded-[2rem] bg-[#101010] px-8 py-14 text-center text-white sm:px-12 sm:py-20">
            <div aria-hidden="true" className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_60%_80%_at_50%_120%,rgb(245_138_31/0.35),transparent)]" />
            <h2 id="cta-title" className="relative font-display text-4xl font-normal tracking-[-0.025em] text-balance sm:text-6xl">
              Have a complaint? Call us.
            </h2>
            <p lang="hi" className="relative mt-3 text-lg text-zinc-400">
              शिकायत है? बस फ़ोन कीजिए।
            </p>
            <div className="relative mt-10 flex flex-col items-center justify-center gap-3 sm:flex-row">
              <a
                href={HELPLINE_TEL}
                className="inline-flex items-center gap-2.5 rounded-full bg-white px-7 py-3.5 text-xl tabular-nums tracking-tight text-[#101010] transition duration-300 hover:-translate-y-0.5 hover:bg-zinc-100 focus-visible:outline-accent-500"
              >
                <Phone aria-hidden="true" className="size-5 text-accent-500" />
                {HELPLINE_DISPLAY}
              </a>
              <a
                href={COMPLAINT_PATH}
                className="group inline-flex items-center gap-2 rounded-full px-6 py-3.5 text-lg text-white ring-1 ring-inset ring-white/25 transition duration-300 hover:bg-white/10 focus-visible:outline-accent-500"
              >
                File online
                <ArrowUpRight aria-hidden="true" className="size-5 transition-transform duration-300 group-hover:-translate-y-0.5 group-hover:translate-x-0.5" />
              </a>
            </div>
          </div>
        </Reveal>
      </div>
    </section>
  );
}

// ---------------------------------------------------------------- Footer

function Footer() {
  return (
    <footer className="border-t border-zinc-200">
      <div className={cx(wrap, "flex flex-col gap-6 py-10 md:flex-row md:items-center md:justify-between")}>
        <div className="flex items-center gap-3">
          <BrandMark className="size-9 shrink-0" />
          <div>
            <p className="font-medium">
              Shikayat Saathi <span lang="hi" className="text-zinc-500">· शिकायत साथी</span>
            </p>
            <p className="text-sm text-zinc-500">Built by Team Prompt Pirates · Abhishek Chauhan &amp; Muskan</p>
          </div>
        </div>
        <nav aria-label="Footer" className="flex flex-wrap items-center gap-x-6 gap-y-3 text-[15px]">
          <a href={HELPLINE_TEL} className="inline-flex items-center gap-1.5 tabular-nums text-[#101010] hover:underline">
            <Phone aria-hidden="true" className="size-4" />
            {HELPLINE_DISPLAY}
          </a>
          <a href={COMPLAINT_PATH} className="text-zinc-600 hover:text-[#101010]">File online</a>
          <a href={STAFF_PATH} className="text-zinc-600 hover:text-[#101010]">Staff login</a>
        </nav>
      </div>
      <p className={cx(wrap, "pb-24 text-xs text-zinc-500 md:pb-10")}>
        Prototype: complaints filed here are simulated and are not sent to any government department. Sample calls use synthetic voices.
      </p>
    </footer>
  );
}
