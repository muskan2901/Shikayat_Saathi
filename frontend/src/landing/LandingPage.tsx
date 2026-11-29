// Public landing page at "/": what Shikayat Saathi is, plus the front door for citizens (call or file online)
// and staff (console login at /admin). Static content only; no API calls, so it renders instantly.
import {
  ArrowRight,
  AudioLines,
  BellRing,
  Building2,
  ChevronsUp,
  Construction,
  CircleHelp,
  Clock,
  Droplets,
  ExternalLink,
  EyeOff,
  FileAudio,
  Hourglass,
  Landmark,
  Languages,
  Lock,
  LogIn,
  MessageSquareText,
  PackageX,
  Phone,
  PhoneCall,
  PhoneIncoming,
  Repeat,
  Route,
  SearchX,
  ShieldAlert,
  SlidersHorizontal,
  Smartphone,
  Ticket,
  Zap,
  type LucideIcon,
} from "lucide-react";
import { useEffect } from "react";
import { BrandMark, Tricolour, button, cx } from "../ui/kit";

export const HELPLINE_DISPLAY = "+91 22 6809 2953";
export const HELPLINE_TEL = "tel:+912268092953";
export const COMPLAINT_PATH = "/complaint";
export const STAFF_PATH = "/admin";

const wrap = "mx-auto w-full max-w-6xl px-4 sm:px-6";
const eyebrow = "text-sm font-semibold uppercase tracking-wider text-accent-700";
const h2 = "mt-2 text-3xl font-bold tracking-tight text-ink text-balance sm:text-4xl lg:text-5xl";

export default function LandingPage() {
  useEffect(() => {
    document.documentElement.lang = "en";
    document.title = "Shikayat Saathi · One number for every complaint";
  }, []);

  return (
    <div className="min-h-dvh bg-canvas text-ink">
      <a href="#main" className="sr-only z-50 rounded-control bg-white px-4 py-2 font-semibold text-brand-800 shadow-pop focus:not-sr-only focus:fixed focus:left-4 focus:top-4">
        Skip to content
      </a>
      <Tricolour />
      <Header />
      <main id="main">
        <Hero />
        <Problem />
        <Everyday />
        <HowItWorks />
        <Citizens />
        <Departments />
        <FinalCall />
      </main>
      <Footer />
    </div>
  );
}

// ---------------------------------------------------------------- Header

function Header() {
  return (
    <header className="sticky top-0 z-40 border-b border-line/80 bg-white/85 backdrop-blur supports-[backdrop-filter]:bg-white/70">
      <div className={cx(wrap, "flex h-16 items-center justify-between gap-3")}>
        <a href="/" className="flex items-center gap-2.5 rounded-control" aria-label="Shikayat Saathi home">
          <BrandMark className="size-9 shrink-0" />
          <span className="leading-tight">
            <span className="block whitespace-nowrap text-base font-bold tracking-tight">Shikayat Saathi</span>
            <span lang="hi" className="block text-xs text-ink-soft">
              शिकायत साथी
            </span>
          </span>
        </a>
        <nav aria-label="Primary" className="flex items-center gap-1 sm:gap-2">
          <a href="#how" className="hidden rounded-control px-3 py-2 text-sm font-medium text-ink-soft hover:text-ink md:inline-block">
            How it works
          </a>
          <a href="#departments" className="hidden rounded-control px-3 py-2 text-sm font-medium text-ink-soft hover:text-ink md:inline-block">
            For departments
          </a>
          <a href={STAFF_PATH} className={button({ variant: "ghost", size: "sm", className: "max-sm:!hidden" })}>
            <LogIn aria-hidden="true" className="size-4" />
            Staff login
          </a>
          <a href={HELPLINE_TEL} className={button({ variant: "primary", size: "sm" })}>
            <Phone aria-hidden="true" className="size-4" />
            <span className="max-[359px]:sr-only">Call now</span>
          </a>
        </nav>
      </div>
    </header>
  );
}

// ---------------------------------------------------------------- 1. Hero

function Hero() {
  return (
    <section aria-labelledby="hero-title" className="relative overflow-hidden bg-brand-950 text-white">
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_70%_60%_at_15%_0%,rgb(74_102_187/0.55),transparent),radial-gradient(ellipse_50%_50%_at_95%_100%,rgb(245_138_31/0.28),transparent)]" />
      <div className={cx(wrap, "relative grid items-center gap-12 py-14 sm:py-20 lg:grid-cols-[1.15fr_0.85fr] lg:py-24")}>
        <div>
          <p className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-sm font-medium text-brand-100 ring-1 ring-inset ring-white/15">
            <AudioLines aria-hidden="true" className="size-4 text-accent-400" />
            Saathi voice line · Hindi, Hinglish, English and more
          </p>
          <h1 id="hero-title" className="mt-5 text-4xl font-bold leading-[1.08] tracking-tight text-balance sm:text-5xl lg:text-6xl">
            One number for every complaint. <span className="text-accent-400">In your language.</span>
          </h1>
          <p lang="hi" className="mt-4 text-xl text-brand-100 sm:text-2xl">
            हर शिकायत के लिए एक नंबर। आपकी भाषा में।
          </p>
          <p className="mt-5 max-w-xl text-lg text-brand-100">
            A broken road, no water, a power cut, a UPI scam, a refund that never came: call one number, say it your way, and it reaches the office that can fix it.
          </p>

          <a
            href={HELPLINE_TEL}
            className="group mt-8 flex w-full max-w-md items-center gap-4 rounded-sheet bg-white p-4 text-ink shadow-pop ring-1 ring-white/20 transition-transform duration-150 hover:-translate-y-0.5 focus-visible:outline-accent-400 sm:p-5"
          >
            <span className="grid size-14 shrink-0 place-items-center rounded-2xl bg-accent-500 text-brand-950 sm:size-16">
              <PhoneCall aria-hidden="true" className="size-7 sm:size-8" />
            </span>
            <span className="min-w-0">
              <span className="block text-sm font-semibold uppercase tracking-wider text-accent-700">Call now</span>
              <span className="block whitespace-nowrap font-ticket text-2xl font-semibold tracking-tight text-brand-900 sm:text-3xl">{HELPLINE_DISPLAY}</span>
            </span>
            <ArrowRight aria-hidden="true" className="ml-auto size-6 shrink-0 text-brand-700 transition-transform group-hover:translate-x-0.5 max-sm:hidden" />
          </a>

          <div className="mt-5 flex flex-col gap-3 sm:flex-row">
            <a href={COMPLAINT_PATH} className={button({ variant: "secondary", size: "lg", className: "!bg-white/10 !text-white !ring-white/30 !shadow-none hover:!bg-white/20 focus-visible:outline-accent-400" })}>
              <MessageSquareText aria-hidden="true" className="size-5" />
              File a complaint online
            </a>
            <a href={STAFF_PATH} className={button({ variant: "ghost", size: "lg", className: "!text-brand-100 hover:!bg-white/10 hover:!text-white focus-visible:outline-accent-400" })}>
              <LogIn aria-hidden="true" className="size-5" />
              Staff login
            </a>
          </div>
          <p className="mt-6 flex items-center gap-2 text-sm text-brand-200">
            <ShieldAlert aria-hidden="true" className="size-4 shrink-0 text-accent-400" />
            Lost money to a scam? Call <a href="tel:1930" className="font-semibold text-white underline decoration-accent-400 underline-offset-4">1930</a> right away.
          </p>
        </div>

        <div className="relative mx-auto hidden w-full max-w-[300px] lg:block">
          <div aria-hidden="true" className="absolute -inset-6 rounded-[3rem] bg-accent-500/20 blur-2xl" />
          <div className="relative rounded-[2.5rem] bg-slate-900 p-2.5 shadow-pop ring-1 ring-white/10">
            <img
              src="/landing/citizen-phone.png"
              width={390}
              height={844}
              alt="The citizen app on a phone: choose Hindi, Hinglish or English, then tap the mic and describe the problem."
              className="block h-auto w-full rounded-[2rem]"
              fetchPriority="high"
            />
          </div>
        </div>
      </div>
    </section>
  );
}

// ---------------------------------------------------------------- 2. Problem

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
    <section aria-labelledby="problem-title" className="py-16 sm:py-24">
      <div className={wrap}>
        <p className={eyebrow}>The problem</p>
        <h2 id="problem-title" className={h2}>
          Problems go silent. <span className="text-ink-faint">So nothing gets fixed.</span>
        </h2>
        <ol aria-label="Why everyday problems never get fixed" className="mt-10 grid gap-2 sm:grid-cols-5 sm:gap-3">
          {LOOP.map((l, i) => (
            <li key={l.text} className="relative flex items-center gap-3 rounded-card bg-surface px-4 py-3 shadow-card ring-1 ring-line sm:flex-col sm:gap-2 sm:px-3 sm:py-5 sm:text-center">
              <span className={cx("grid size-10 shrink-0 place-items-center rounded-xl", i === LOOP.length - 1 ? "bg-danger-bg text-vermilion" : "bg-brand-50 text-brand-700")}>
                <l.icon aria-hidden="true" className="size-5" />
              </span>
              <span className={cx("font-semibold leading-snug", i === LOOP.length - 1 && "text-vermilion-dark")}>{l.text}</span>
              {i < LOOP.length - 1 && (
                <ArrowRight aria-hidden="true" className="absolute -right-3 top-1/2 z-10 hidden size-4 -translate-y-1/2 rounded-full bg-canvas text-ink-faint sm:block" />
              )}
            </li>
          ))}
        </ol>
        <p className="mt-3 text-sm text-ink-soft">…and the next person faces the same problem.</p>
        <p className="mt-12 text-xl font-semibold text-ink sm:text-2xl">Too many helplines, too many portals, and a phone in almost every home.</p>
        <ul className="mt-6 grid gap-4 md:grid-cols-3">
          {STATS.map((s) => (
            <li key={s.value} className="flex flex-col rounded-card bg-surface p-6 shadow-card ring-1 ring-line">
              <p className="text-5xl font-bold tracking-tight text-brand-800 sm:text-6xl">
                {s.value}
                {s.unit && <span className="ml-1.5 text-2xl font-semibold text-accent-700 sm:text-3xl">{s.unit}</span>}
              </p>
              <p className="mt-3 text-lg leading-snug text-ink">{s.text}</p>
              <p className="mt-auto pt-4 text-xs text-ink-faint">
                Source:{" "}
                {s.href ? (
                  <a href={s.href} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 underline underline-offset-2 hover:text-brand-700">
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
      </div>
    </section>
  );
}

// ---------------------------------------------------------------- 3. How it works

const STEPS: { icon: LucideIcon; title: string; text: string }[] = [
  { icon: PhoneIncoming, title: "Call", text: "Speak the problem in your own words." },
  { icon: AudioLines, title: "AI files it", text: "The voice line understands, asks only what's missing, and files the complaint." },
  { icon: Route, title: "Routed", text: "It lands with the right office for your area and department." },
  { icon: BellRing, title: "Reminders", text: "Miss a deadline and the officer gets a reminder." },
  { icon: ChevronsUp, title: "Escalated", text: "Still nothing? It climbs to the office head, then state and national level." },
];

function HowItWorks() {
  return (
    <section id="how" aria-labelledby="how-title" className="scroll-mt-16 py-16 sm:py-24">
      <div className={wrap}>
        <p className={eyebrow}>How it works</p>
        <h2 id="how-title" className={h2}>
          One call. Then it keeps moving.
        </h2>
        <ol className="mt-12 grid gap-6 sm:grid-cols-2 lg:grid-cols-5 lg:gap-4">
          {STEPS.map((s, i) => (
            <li key={s.title} className="relative flex gap-4 lg:flex-col lg:gap-0">
              {i < STEPS.length - 1 && <span aria-hidden="true" className="absolute left-7 top-14 h-[calc(100%-1rem)] w-px bg-brand-200 sm:hidden lg:left-14 lg:top-7 lg:block lg:h-px lg:w-[calc(100%-3rem)]" />}
              <span className="relative grid size-14 shrink-0 place-items-center rounded-2xl bg-brand-700 text-white shadow-raised">
                <s.icon aria-hidden="true" className="size-7" />
                <span className="absolute -right-1.5 -top-1.5 grid size-6 place-items-center rounded-full bg-accent-500 text-xs font-bold text-brand-950 ring-2 ring-canvas">{i + 1}</span>
              </span>
              <div className="lg:mt-5">
                <h3 className="text-xl font-bold">{s.title}</h3>
                <p className="mt-1 text-ink-soft">{s.text}</p>
              </div>
            </li>
          ))}
        </ol>
        <div className="mt-12 flex items-start gap-4 rounded-card bg-danger-bg p-5 ring-1 ring-red-200 sm:items-center">
          <ShieldAlert aria-hidden="true" className="size-8 shrink-0 text-vermilion" />
          <p className="text-lg text-vermilion-dark">
            <strong>Fraud first.</strong> Scam callers are sent to the cyber-crime helpline{" "}
            <a href="tel:1930" className="font-bold underline underline-offset-4">
              1930
            </a>{" "}
            straight away, before any questions.
          </p>
        </div>
      </div>
    </section>
  );
}

// ---------------------------------------------------------------- 4. Citizens

const CITIZEN: { icon: LucideIcon; title: string; text: string }[] = [
  { icon: Languages, title: "Any language", text: "Hindi, Hinglish, English: talk the way you talk." },
  { icon: Ticket, title: "SMS ticket", text: "A ticket reference by SMS, the moment it's filed." },
  { icon: PhoneCall, title: "Callbacks", text: "We call you back with updates. No chasing." },
  { icon: EyeOff, title: "Number stays private", text: "Officers never see your phone number. Calls are masked." },
];

function Citizens() {
  return (
    <section aria-labelledby="citizens-title" className="bg-surface py-16 ring-1 ring-line sm:py-24">
      <div className={wrap}>
        <p className={eyebrow}>For citizens</p>
        <h2 id="citizens-title" className={h2}>
          Just talk. We do the paperwork.
        </h2>
        <ul className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {CITIZEN.map((c) => (
            <li key={c.title} className="rounded-card bg-canvas p-6 shadow-card ring-1 ring-line">
              <span className="grid size-12 place-items-center rounded-xl bg-accent-50 text-accent-700 ring-1 ring-accent-200">
                <c.icon aria-hidden="true" className="size-6" />
              </span>
              <h3 className="mt-4 text-xl font-bold">{c.title}</h3>
              <p className="mt-1 text-ink-soft">{c.text}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

// ---------------------------------------------------------------- 5. Departments

const DEPT: { icon: LucideIcon; text: string }[] = [
  { icon: SlidersHorizontal, text: "A national console, filtered by state, department and area" },
  { icon: Lock, text: "Logins scoped to each officer's jurisdiction" },
  { icon: Clock, text: "Deadlines and an escalation ladder on every complaint" },
  { icon: FileAudio, text: "Call transcript and recording on every ticket" },
];

function Departments() {
  return (
    <section id="departments" aria-labelledby="dept-title" className="scroll-mt-16 overflow-hidden bg-brand-950 py-16 text-white sm:py-24">
      <div className={wrap}>
        <div className="grid gap-10 lg:grid-cols-[0.8fr_1.2fr] lg:items-center">
          <div>
            <p className="text-sm font-semibold uppercase tracking-wider text-accent-400">For departments</p>
            <h2 id="dept-title" className="mt-2 text-3xl font-bold tracking-tight text-balance sm:text-4xl lg:text-5xl">
              Every complaint, one console.
            </h2>
            <ul className="mt-8 space-y-4">
              {DEPT.map((d) => (
                <li key={d.text} className="flex items-start gap-3 text-lg text-brand-100">
                  <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-white/10 text-accent-400 ring-1 ring-inset ring-white/15">
                    <d.icon aria-hidden="true" className="size-5" />
                  </span>
                  <span className="pt-1">{d.text}</span>
                </li>
              ))}
            </ul>
            <a href={STAFF_PATH} className={button({ variant: "secondary", size: "lg", className: "mt-8 focus-visible:outline-accent-400" })}>
              <LogIn aria-hidden="true" className="size-5" />
              Staff login
            </a>
          </div>
          <div className="relative">
            <figure className="overflow-hidden rounded-sheet bg-white shadow-pop ring-1 ring-white/10">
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
            <figure className="relative -mt-16 ml-auto hidden w-[55%] overflow-hidden rounded-card bg-white shadow-pop ring-4 ring-brand-950 sm:block lg:-mr-6">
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
          </div>
        </div>
      </div>
    </section>
  );
}

// ---------------------------------------------------------------- 6. Covered

// Everyday problems, each mapped to one of the 7 departments in backend/app/national/departments.py.
const EVERYDAY: { icon: LucideIcon; problem: string; dept: string; hi: string; note?: string }[] = [
  { icon: Building2, problem: "Pothole, garbage, open drain", dept: "Municipal", hi: "नगर निगम" },
  { icon: Droplets, problem: "No water, or dirty water", dept: "Water supply", hi: "पानी" },
  { icon: Zap, problem: "Power cut or a wrong bill", dept: "Electricity", hi: "बिजली" },
  { icon: Smartphone, problem: "UPI or phone scam", dept: "Cyber fraud", hi: "साइबर ठगी", note: "1930 first" },
  { icon: Landmark, problem: "Bank charges or a failed refund", dept: "Banking", hi: "बैंक" },
  { icon: PackageX, problem: "Faulty product, no refund", dept: "Consumer", hi: "उपभोक्ता" },
  { icon: CircleHelp, problem: "Anything else", dept: "General", hi: "अन्य विभाग" },
];

function Everyday() {
  return (
    <section aria-labelledby="everyday-title" className="bg-surface py-16 ring-1 ring-line sm:py-24">
      <div className={wrap}>
        <p className={eyebrow}>7 departments covered</p>
        <h2 id="everyday-title" className={h2}>
          Not just street lights.
        </h2>
        <ul className="mt-10 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {EVERYDAY.map((d) => (
            <li key={d.dept} className="flex items-center gap-4 rounded-card bg-canvas p-4 shadow-card ring-1 ring-line sm:flex-col sm:items-start sm:gap-3 sm:p-5">
              <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-brand-50 text-brand-700">
                <d.icon aria-hidden="true" className="size-6" />
              </span>
              <div className="min-w-0">
                <p className="text-lg font-semibold leading-snug">{d.problem}</p>
                <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-ink-soft">
                  <span>
                    {d.dept} · <span lang="hi">{d.hi}</span>
                  </span>
                  {d.note && (
                    <a href="tel:1930" className="rounded-full bg-danger-bg px-2 py-px text-xs font-semibold text-vermilion-dark ring-1 ring-inset ring-red-200 hover:underline">
                      {d.note}
                    </a>
                  )}
                </p>
              </div>
            </li>
          ))}
          <li className="flex items-center rounded-card bg-brand-800 p-5 text-white shadow-raised">
            <p className="text-lg font-semibold leading-snug">
              One number turns silent problems into <span className="text-accent-400">data the government can act on.</span>
            </p>
          </li>
        </ul>
      </div>
    </section>
  );
}

// ---------------------------------------------------------------- Closing call to action

function FinalCall() {
  return (
    <section aria-labelledby="cta-title" className="pb-16 sm:pb-24">
      <div className={wrap}>
        <div className="flex flex-col items-start gap-6 rounded-sheet bg-gradient-to-br from-brand-700 to-brand-900 p-8 text-white shadow-raised sm:p-12 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <h2 id="cta-title" className="text-3xl font-bold tracking-tight sm:text-4xl">
              Have a complaint? Call us.
            </h2>
            <p lang="hi" className="mt-2 text-lg text-brand-100">
              शिकायत है? बस फ़ोन कीजिए।
            </p>
          </div>
          <div className="flex w-full flex-col gap-3 sm:w-auto sm:flex-row">
            <a href={HELPLINE_TEL} className={button({ variant: "secondary", size: "xl", className: "font-ticket focus-visible:outline-accent-400" })}>
              <Phone aria-hidden="true" className="size-6 text-accent-700" />
              {HELPLINE_DISPLAY}
            </a>
            <a href={COMPLAINT_PATH} className={button({ variant: "ghost", size: "xl", className: "!text-white ring-1 ring-inset ring-white/30 hover:!bg-white/10 focus-visible:outline-accent-400" })}>
              File online
              <ArrowRight aria-hidden="true" className="size-5" />
            </a>
          </div>
        </div>
      </div>
    </section>
  );
}

// ---------------------------------------------------------------- 7. Footer

function Footer() {
  return (
    <footer className="border-t border-line bg-surface">
      <div className={cx(wrap, "flex flex-col gap-6 py-10 md:flex-row md:items-center md:justify-between")}>
        <div className="flex items-center gap-3">
          <BrandMark className="size-10 shrink-0" />
          <div>
            <p className="font-bold">Shikayat Saathi</p>
            <p className="text-sm text-ink-soft">Built by Team Prompt Pirates · Abhishek Chauhan &amp; Muskan</p>
          </div>
        </div>
        <nav aria-label="Footer" className="flex flex-wrap items-center gap-x-6 gap-y-3 text-sm font-medium">
          <a href={HELPLINE_TEL} className="inline-flex items-center gap-1.5 font-ticket text-brand-800 hover:underline">
            <Phone aria-hidden="true" className="size-4" />
            {HELPLINE_DISPLAY}
          </a>
          <a href={COMPLAINT_PATH} className="text-ink-soft hover:text-ink hover:underline">
            File online
          </a>
          <a href={STAFF_PATH} className="inline-flex items-center gap-1.5 text-ink-soft hover:text-ink hover:underline">
            <LogIn aria-hidden="true" className="size-4" />
            Staff login
          </a>
        </nav>
      </div>
      <p className={cx(wrap, "pb-8 text-xs text-ink-faint")}>
        Prototype: complaints filed here are simulated and are not sent to any government department.
      </p>
    </footer>
  );
}
