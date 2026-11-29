# Shikayat Saathi · शिकायत साथी

A voice-first assistant that helps Indian citizens put a public grievance into words, in Hindi, Hinglish or
English, plus an admin console for reviewing those complaints.

> **This is a prototype. Every complaint, ticket and escalation letter is simulated.**
> Nothing is submitted, emailed or sent to any government department, and the app never says otherwise.
> Tickets carry `"simulated": true` and say so on screen and aloud:
> *"This is a simulated ticket created for the Shikayat Saathi demo. Your complaint has NOT been submitted
> to any government department."* Escalation letters start and end with
> **DRAFT — NOT SENT TO ANY GOVERNMENT DEPARTMENT**.

## Try it in one command

```bash
docker compose up --build
```

Then open **http://localhost:5173**. No `.env` and no API keys are needed.

| Page | URL | What you see |
|---|---|---|
| Landing page | http://localhost:5173/ | What Shikayat Saathi is, the helpline **+91 22 6809 2953**, and the way in for citizens and staff |
| Citizen app | http://localhost:5173/complaint | File a complaint by voice or text, in Hindi, Hinglish or English |
| National console | http://localhost:5173/admin | Click **Try a demo account** on the sign-in page: super admin, department admin or officer |
| API docs | http://localhost:8000/docs | Every endpoint, including the voice-agent tools |

- **First start takes about a minute:** it loads ~3,000 simulated complaints across 12 states, plus offices and demo officers.
- **Demo passwords:** generated on first start and printed in `docker compose logs backend`. The sign-in page lists them because `SHOW_DEMO_LOGINS` is `"true"` in `docker-compose.yml`. Set it to `"false"` before exposing the app publicly.
- **Voice calls:** need a voice platform API key in `.env` (see `.env.example`). Without one, every screen still works, and calls show as "not sent" with the reason.

Built by **Team Prompt Pirates**: Abhishek Chauhan & Muskan.

**Contents:** [Try it](#try-it-in-one-command) · [Problem](#problem-and-users) · [Architecture](#architecture) · [Quick start](#quick-start) ·
[Configuration](#configuration) · [Demo data](#demo-data) · [Containers](#running-in-containers) ·
[Demo script](#three-minute-demo-script) · [Citizen app](#citizen-app) · [Admin console](#admin-console) ·
[API](#api-reference) · [Conversation engine](#conversation-engine) · [Tests](#testing) ·
[Privacy and safety](#privacy-and-safety) · [Limitations](#known-limitations) · [Layout](#project-layout)

## Status

| # | Milestone | State |
|---|---|---|
| 0 | Scaffold, health check, Vite proxy, Docker Compose | ✅ Done |
| 1 | Data model, complaints API, status history, priority rules, sample data | ✅ Done |
| 2 | Conversation engine: one question at a time, corrections, safety advice, simulated tickets | ✅ Done |
| 3 | Voice-first citizen app: speech in and out, text fallback, reload recovery, demo starters | ✅ Done |
| 4 | Admin console: PIN sign-in, dashboard, complaint management, priority override, escalation drafts | ✅ Done |
| 5 | Demo mode, end-to-end tests, container verification, release readiness | ✅ Done, awaiting review |
| 6 | Accessibility audit and polish | Planned |
| 7 | National console: states/districts/areas, departments + offices, per-user logins with jurisdiction scope, masked phones, dashboards | ✅ Done (`feat/national-console`) |
| 8 | Saathi voice line: 4 multi-node agents (Citizen Line, Officer Connect, Officer Follow-up, Citizen Update), voice-tool API, webhook + pull sync | ✅ Agents created; tools wait for a public backend URL |
| 9 | Follow-up engine, auto-assignment, masked "call citizen" via the voice platform | ✅ Done (outbound off until a from-number is set) |
| 10 | UI revamp (design system, app shell, ⌘K, officer mobile, citizen app, conversation view, timeline) + UX review fixes | ✅ Done |

## National console and Saathi voice line

Shikayat Saathi grows from a web chat into **one phone number citizens call**. A multi-node voice agent
hears the problem in Hindi, Hinglish or English, routes it to the right department, asks only for what is
missing, files the complaint, and later calls back with updates. Officers work the complaints in a national
console. Everything is still **simulated**: nothing reaches a real department.

```
Citizen ──call──▶ Voice agent "Citizen Line" (router node → 7 department nodes)
                     │  API tools (X-Shikayat-Key)            ▲ outbound calls (voice platform API)
                     ▼                                        │
              /api/v2/voice/*  ── Shikayat backend ── follow-up engine, masked calls, citizen updates
                     ▲                                        │
     post-call webhook / pull sync (transcript, recording)   ▼
                                         National console /admin (super admin · state · district · officer)
```

**Departments:** municipal, electricity, water, cyber_fraud (says "call 1930" first), banking, consumer, general.
**Geography:** state → district → area (LGD-style codes); sample data covers 11 states and ~3,000 complaints.

### Run it

```bash
make install && make dev          # or: docker compose up --build
make demo-logins                  # print the logins again (Docker: docker compose exec backend python -m app.demo_accounts)
```

**The first start fills an empty database by itself** (SQLite file locally, the `sqlite-data` volume in Docker),
so every new clone looks the same. It loads 11 states with their districts and areas, 7 departments, 141 offices,
107 officer accounts and about 3,000 simulated complaints from the last 60 days, with assignments, follow-ups and
deadline breaches. The data is generated with a fixed random seed and timestamps relative to today, so it always
looks recent. Seeding is idempotent and only ever adds missing rows. The first start takes about 40 s.

It then **prints the demo logins** (email, password, role) in the server console. The passwords are random per
machine and saved to `backend/data/.demo_accounts` (git-ignored).

Open http://localhost:5173/admin and sign in as `superadmin` (all India), `mp.electricity.admin` (state nodal) or
`indore.electricity.ravi` (officer: electricity in Vijay Nagar + Palasia only, Hindi mobile view).

### What the console does
- **Scope:** every list, detail, stat and export goes through one scope filter; out-of-scope complaints are 404.
- **Phones:** stored encrypted; no console user (super admin included) ever sees a citizen's number.
- **Overview:** KPIs, India tile map → state → district, department × state heat table, trend, top problems,
  offices needing attention (live), follow-up effectiveness, latest voice filings. Every number drills into a
  queue with the same count; filters live in the URL.
- **Complaint detail:** Hindi original + English summary, call transcript and recording, timeline, notes
  (internal / for citizen), status, assignment, escalation draft, and **Call citizen**: the voice platform rings the officer,
  then transfers to the citizen, both seeing only the Shikayat number.
- **Follow-ups:** acknowledge / first-action / resolve deadlines per department; reminders climb
  officer → office head → state nodal → super admin by SMS (logged only) and voice calls.

### Voice agents
Designs, prompts and the exact agent-builder MCP payloads are in `docs/plan/05-voice-agents.md` and `docs/plan/voice-agents/`
(`gen_flows.py` generates the `*.flow.json`; ids of the created agents are in `created-agents.json`).

| Script | What it does |
|---|---|
| `GET /api/v2/voice/routes` (header `X-Shikayat-Key`) | Every route the agents call, which node/tool uses it, param sources, full URLs for this host, webhook settings |
| `python3 -I docs/plan/voice-agents/repoint_tools.py https://<host>` | Point all 21 agent tools at the hosted backend, publish, verify |
| `python3 -I docs/plan/voice-agents/subscribe_events.py https://<host>` | Subscribe the agents to `all_processing_completed` → `/api/v2/webhooks/voice/call-events` |
| `POST /api/admin/calls/sync` (super admin) | Pull finished calls (transcript, recording, analysis) from the voice platform now; also runs every 5 min |
| `cd backend && uv run python -m app.voice_keys` | Print the voice-tool key and webhook secret to put in the hosted environment |

**Going live:** host the backend at a public https URL → set `PUBLIC_API_BASE`, `SHIKAYAT_VOICE_API_KEY`,
`VOICE_WEBHOOK_SECRET`, `VOICE_*` → run `repoint_tools.py` and `subscribe_events.py` → attach the inbound number
to the Citizen Line agent in the voice platform dashboard → place a test call.

### Design docs
`docs/plan/02-backend-data-and-access.md` (data model, scope, follow-ups, masked calls),
`03-dashboard-design.md`, `04-departments-and-routing.md` (authorities, SLAs, Hindi questions, scripts),
`05-voice-agents.md`, `06-api-as-built.md` (endpoints as implemented), `07-ux-review.md` (UX test matrix and spec).
Screenshots: `docs/screenshots/`.

## Problem and users

Filing a grievance in India often means finding the right department, portal and form, typing in English,
and knowing which details to include. Many people give up, or file incomplete complaints that get
bounced back.

- **Citizens** describe the problem by speaking naturally. Shikayat Saathi works out the category (municipal,
  electricity, cyber fraud or consumer), asks only for what's missing, one question at a time, reads the
  summary back, and creates a ticket after an explicit "yes". Urgent safety advice (call 112 or 1930, stay
  away from a live wire) comes first, before any questions.
- **Administrators** (in this demo, the people triaging grievances) see every complaint in one place, filter by
  category, status and priority, update status with a note, override priority with a reason, and generate a
  formal escalation letter draft.

## Architecture

```
 Phone / desktop browser
 ┌──────────────────────────────────────────────────────────────────────┐
 │  Landing /   Citizen app /complaint   Admin console /admin            │
 │  ├ Web Speech API: speech → text (hi-IN, en-IN), text → speech        │
 │  ├ useConversation: session id in localStorage, rebuilt via GET       │
 │  └ no business logic: renders what the API returns                    │
 └───────────────┬──────────────────────────────────────────────────────┘
                 │  /api/*  (Vite proxy in dev; X-Admin-Pin header for admin calls)
 ┌───────────────▼──────────────────────────────────────────────────────┐
 │  FastAPI                                                              │
 │  routers/conversations ─► services/conversations ─► engine/state_machine
 │                                     │                  ├ ai/MockProvider (language, category, intent, parsing)
 │                                     │                  ├ engine/safety (hazard, emergency, fraud, redaction)
 │                                     │                  └ engine/fields (what to ask, validation)
 │                                     └─► services/complaints (ticket once, priority rules)
 │  routers/complaints, routers/admin ─► services/complaints, services/escalation
 │  deps.require_admin: PIN check + lockout (failures stored in DB)       │
 └───────────────┬──────────────────────────────────────────────────────┘
                 │  SQLModel
 ┌───────────────▼──────────────────────────────────────────────────────┐
 │  SQLite: complaint, statusevent, priorityevent, conversation,         │
 │          conversationmessage, adminauthfailure                         │
 └──────────────────────────────────────────────────────────────────────┘
```

**How one complaint flows through the system**

1. The citizen speaks. The browser turns speech into text and puts it in an editable box. The citizen checks
   it and presses **Send**. Nothing is ever sent automatically.
2. `POST /api/conversations` (first message) or `POST /api/conversations/{id}/messages` (each later message).
3. The state machine redacts OTPs, PINs and card numbers, runs the safety checks, then handles the message:
   cancel, repeat, correction, or an answer to the current question.
4. The reply comes back with the one next question, any safety notices, suggested buttons, and the summary
   once everything is collected. The browser shows it and reads it aloud.
5. On an explicit "yes", the conversation is claimed atomically and `services/complaints` creates exactly one
   simulated ticket. The priority rules set its priority.
6. The admin console reads the same complaints table through PIN-protected endpoints.

## Technology stack

| Layer | Choice |
|---|---|
| Frontend | React 19, Vite, TypeScript, Tailwind CSS v4 (no UI or routing libraries) |
| Voice | Browser Web Speech API (`SpeechRecognition`, `speechSynthesis`) |
| Backend | Python 3.12+, FastAPI, SQLModel/SQLAlchemy, Pydantic |
| Database | SQLite (one file; created and migrated on startup) |
| Language understanding | Rule-based `MockProvider` for English, Hindi and Hinglish. **No API keys.** |
| Tests | pytest, Vitest + Testing Library, Node test runner + puppeteer-core (real Chrome) |
| Containers | Docker Compose file (verified with Finch; see [Containers](#running-in-containers)) |

## Quick start

**You need:** `git`, [uv](https://docs.astral.sh/uv/) (Python), Node.js 20+, and optionally Google Chrome
(for `make e2e`). No `.env` file and no API keys.

```bash
git clone https://github.com/muskan2901/Shikayat_Saathi.git
cd Shikayat_Saathi
make install    # backend/.venv (uv sync) + node_modules for frontend/ and e2e/
make dev        # API on http://localhost:8000, web app on http://localhost:5173. Ctrl+C stops both.
```

The repository holds source code and lock files only. `make install` downloads the exact versions pinned
in `backend/uv.lock` and the `package-lock.json` files.

| Open | For |
|---|---|
| http://localhost:5173 | Public landing page (helpline, file online, staff login) |
| http://localhost:5173/complaint | Citizen app (best on a phone-sized window) |
| http://localhost:5173/admin | Admin console |
| http://localhost:8000/docs | Interactive API docs |

On first start the backend:
- creates `backend/data/shikayat.db` and loads 14 sample complaints;
- generates a random 6-digit **admin PIN**, saves it to `backend/data/.admin_pin` (git-ignored, readable only by
  you) and prints it in the terminal:

```
  Admin console PIN: 758834
  (generated and saved in …/backend/data/.admin_pin; set ADMIN_PIN to choose your own)
```

Run `make admin-pin` any time to see it again.

### Make commands

| Command | What it does |
|---|---|
| `make install` | Install all dependencies |
| `make dev` | Run backend and frontend with live reload |
| `make test` | Backend tests, TypeScript check, frontend tests |
| `make e2e` | End-to-end tests in real Chrome against a real backend (separate ports and database) |
| `make verify` | `make test` + production build + `make e2e` |
| `make build` | Production frontend build into `frontend/dist` |
| `make admin-pin` | Print the admin PIN |
| `make seed` | Add any missing sample complaints. Never deletes anything |
| `make demo-reset` | **Delete** all complaints and conversations, then reload the samples (asks first, backs up first) |
| `make docker-up` / `make docker-down` | Start or stop the Compose stack with `docker compose` |
| `make clean` | Remove build output (not data) |

## Configuration

Everything is optional. Copy `.env.example` to `.env` (git-ignored) to override defaults.

| Variable | Default | Purpose |
|---|---|---|
| `ADMIN_PIN` | unset → generated | Admin console PIN. Set your own (6+ characters) for a shared demo. Never commit a real value |
| `ADMIN_PIN_FILE` | `backend/data/.admin_pin` | Where a generated PIN is stored |
| `DATABASE_URL` | `sqlite:///backend/data/shikayat.db` | SQLite file |
| `SEED_ON_STARTUP` | `true` | Load missing sample complaints on start (idempotent) |
| `TRUSTED_PROXIES` | empty (`make dev` sets `127.0.0.1,::1`) | Proxies allowed to set `X-Forwarded-For` for the PIN lockout |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Browser origins allowed to call the API |
| `AI_PROVIDER` | `mock` | Only `mock` exists |
| `VITE_API_PROXY_TARGET` | `http://127.0.0.1:8000` | Where the frontend forwards `/api` |
| `VITE_PORT` | `5173` | Frontend port |
| `LEGACY_PIN_ENABLED` | `true` | Keep the shared PIN working (acts as super admin) next to per-user logins |
| `PHONE_ENCRYPTION_KEY` | unset → generated in `backend/data/.phone_key` | AES-GCM key for citizen phone numbers. Losing it makes stored numbers unreadable |
| `SHIKAYAT_VOICE_API_KEY` | unset → generated | `X-Shikayat-Key` the voice-agent tools send |
| `VOICE_WEBHOOK_SECRET` | unset → generated | `X-Shikayat-Webhook-Secret` on the voice platform's post-call webhook |
| `VOICE_API_KEY`, `VOICE_FROM_NUMBER`, `VOICE_*_AGENT_ID` | unset | Outbound voice calls and call sync. Unset = attempts recorded as "not sent" with the reason |
| `CALL_SYNC_ENABLED`, `CALL_SYNC_INTERVAL_SECONDS` | `true`, `300` | Pull finished calls from the voice platform's API |
| `PUBLIC_API_BASE` | unset | Public https URL of the hosted backend |
| `FOLLOWUP_SCHEDULER_ENABLED` | `true` | Background follow-up engine |

See `.env.example`. Generated secrets and demo passwords live in `backend/data/` (git-ignored).

To choose the demo PIN yourself:

```bash
echo "ADMIN_PIN=482913" >> .env    # use your own value; restart make dev
```

## Demo data

- **Sample complaints:** 14 realistic complaints from 14 cities, covering all four categories, every priority
  and all seven statuses, in English, Hindi and Hinglish. Names and phone numbers are fictional. Each has a
  stable `seed_key`, so seeding never creates duplicates. Timestamps are relative to when they were seeded,
  so the demo always looks recent.
- **Demo starters:** the citizen app has four one-tap openers (broken streetlight, wrong electricity bill,
  UPI fraud, waterlogging) in all three languages. They send a real first message to the API; nothing is
  scripted on the frontend.

### Resetting demo data

```bash
make demo-reset          # shows what will be deleted, asks you to type RESET
make demo-reset YES=1    # same, no prompt (for scripts)
```

The reset:
1. refuses to run without confirmation (it also refuses if there is no terminal to ask in);
2. copies the database to `backend/data/backups/shikayat-<timestamp>.db`, safely even while the app runs;
3. deletes all complaints, conversations and lockout records, and reloads the 14 samples;
4. leaves the admin PIN unchanged.

It works while `make dev` is running. Open browser tabs notice that their conversation is gone and start fresh.
`make seed` and app startup only ever **add** missing samples.

## Running in containers

```bash
docker compose up --build          # or: finch compose up --build
```

- Backend: http://localhost:8000. Frontend (Vite dev server inside the container): http://localhost:5173.
- Data and the generated PIN live in the `sqlite-data` volume (`/data` in the backend container), so they
  survive restarts and `down`/`up`. `down -v` deletes them.
- Admin PIN: shown in `docker compose logs backend`, or run
  `docker compose exec backend python -m app.admin_pin`.
- Reset: `docker compose exec backend python -m app.seed --reset --yes`.
- The backend has a health check (`GET /api/health`). No API keys are needed.

**What has been verified**, with **Finch 1.15** (`finch compose`), which uses the same Compose file:
- both images build;
- both services start, and the health check passes inside the container;
- the frontend reaches the backend through its proxy;
- data and the PIN persist across `restart` and across `down` + `up`;
- sample data is not duplicated (14 rows, 14 distinct `seed_key`s);
- the reset command works in the container and refuses to run without `--yes`;
- the citizen, privacy and admin E2E suites pass against the containers;
- the PIN never appears in container logs except the startup notice.

**Not verified: Docker Desktop.** On the development machine, Docker Desktop refuses to build until you sign
in (an organisation policy). The Compose file is standard and passed `docker compose config`, but it has
not been run with Docker Desktop itself. Finch ignores `depends_on: condition: service_healthy`, so the
frontend may start a few seconds before the backend is ready. Reload the page if the first request fails.

## Three-minute demo script

**Before you start (5 minutes earlier)**
- [ ] Run `make demo-reset YES=1` for clean data, then `make dev`. Note the PIN, or run `make admin-pin`.
- [ ] Use Chrome. Open the citizen app on a phone (see [Android](#testing-on-an-android-phone)), or in a narrow
      desktop window, and the admin console in a second window.
- [ ] Allow the microphone once. Try one word in Hindi to check recognition works on this network.
- [ ] Check whether this device has a Hindi voice (tap 🔁 on any Hindi reply). If not, keep the 🔊 on anyway;
      replies show as text.
- [ ] Backup plan if voice fails: type, or tap a demo starter. Every step works without a microphone.

**0:00–0:25 · Problem and users**
> "Filing a civic complaint usually means knowing the right department, typing in English, and knowing what
> details to include. Shikayat Saathi lets anyone just *say* the problem, in Hindi, Hinglish or English, and it
> asks for the rest, one question at a time. Everything you'll see is a simulation: nothing goes to a real
> department."

**0:25–1:20 · Citizen: a Hindi complaint becomes a simulated ticket**
1. Choose **हिन्दी**. Point at the privacy note under the instructions.
2. Tap the mic and say: *"मेरी गली की स्ट्रीट लाइट एक महीने से खराब है।"* Show that the transcript is
   editable and nothing is sent until you press **भेजें**.
3. Saathi recognises a municipal complaint, doesn't ask for the duration it already heard, and asks where.
   Say *"विजय नगर, इंदौर"*.
4. The summary appears. Correct it out loud: *"जगह इंदौर नहीं, भोपाल है।"* It shows "बदल दिया: जगह अब विजय नगर,
   भोपाल है।" and an updated summary.
5. Tap **हाँ, पुष्टि करें**. Read out the ticket ID and point at the disclaimer: "NOT submitted to any
   government department."
6. Optional, 10 seconds: tap **नई शिकायत**, then the **UPI फ्रॉड** starter. The 1930 and cybercrime.gov.in
   advice appears *before* any question.

**1:20–2:20 · Admin: review, act, draft**
1. In the admin window, sign in with the PIN. The dashboard shows live counts. Point at
   **Critical (all statuses)** and "N still open".
2. Open **Complaints** and search `Bhopal`. The new ticket is at the top. Open it.
3. Show the description, the citizen's language and **Set by rules** priority, and the status history
   ("Created as New · by conversation").
4. **Update status** → *Acknowledged*, note *"Forwarded to ward office"*. The history gains an entry.
5. **Override priority** → *High*, reason *"Unlit lane near a school"*. The badge changes to **Admin override**,
   and the reason is logged.
6. **Generate escalation draft.** A formal letter appears, addressed to the Municipal Commissioner placeholder,
   with the ticket, location and requested action. Point at the red **DRAFT — NOT SENT TO ANY GOVERNMENT
   DEPARTMENT** banner. There is no send button.

**2:20–3:00 · Architecture, safety, honesty, impact**
> "The browser does the speech; a FastAPI backend runs a deterministic conversation engine. It needs no API
> keys, and an LLM provider can be swapped in behind the same interface later. Safety rules run on every
> message before anything else: 112 for danger, 1930 for fraud. OTPs and card numbers are redacted before
> anything is stored. Tickets are created exactly once, even with double taps or crashes. And it's honest:
> every ticket and letter says it's simulated. With a real department integration, the same flow could
> turn a phone call's worth of confusion into a complete, correctly routed complaint in under a minute."

## Citizen app

Open http://localhost:5173/complaint, ideally on a phone-sized screen.

- **Speak or type.** Tap the large microphone and speak. What was heard appears in the text box; check or edit
  it, then press **Send**. Nothing is sent automatically. Low-confidence results get an extra "please check"
  warning. Typing works everywhere, including browsers without speech recognition.
- **Language.** हिन्दी / Hinglish / English. Recognition uses `hi-IN` for Hindi and `en-IN` for Hinglish and
  English. The choice is sent when a conversation starts. Changing it mid-complaint changes the interface and
  microphone; replies stay in the complaint's language, and a note says so.
- **Spoken replies.** Each reply is read aloud in its language, with **Replay**, **Stop** and a mute toggle. If
  the device has no Hindi voice, Hindi replies are shown as text with a note, because an English voice reading
  Devanagari is unintelligible. Tapping the mic stops playback.
- **Safety first.** Urgent notices appear above the reply as alerts, with large one-tap buttons such as
  **Call 112**, **Call 1930** and **Open cybercrime.gov.in**.
- **Confirm, correct, cancel.** The summary card shows the collected details. After a correction, what changed
  is shown above it. The buttons come from the API and send plain phrases the engine already understands
  (`yes`, `change`, `skip`, …); Cancel uses the cancel endpoint.
- **Ticket.** The ticket card shows the ID, category, priority, next steps and the exact disclaimer, in English
  and in the conversation's language.
- **Reload.** The session id is kept in `localStorage` for 24 hours, and the conversation is rebuilt from
  `GET /api/conversations/{id}`. **New complaint** forgets it on this device.

### Browser support

| Browser | Voice input | Spoken replies |
|---|---|---|
| Chrome desktop, Chrome Android | ✅ Needs internet: Chrome sends audio to Google's speech service | ✅ |
| Edge desktop | ✅ | ✅ |
| Safari macOS / iOS | Partial: varies by version, needs Siri/dictation enabled | ✅ |
| Firefox | ❌ Text input only; the mic is disabled with an explanation | ✅ |

Hindi voices: Android and Chrome desktop usually have one; many Windows and macOS installs do not.

### Testing on an Android phone

**Not yet verified on a real device.** Speech recognition and synthesis are covered by automated tests that
fake the browser's speech APIs, and the layout is tested at 320 px and 390 px in real Chrome. Real microphone
input and Hindi recognition still need a manual check on a phone.

Browsers allow the microphone only on `https://` or `localhost`, so a phone opening your laptop's network
address can only type. To use the mic on a phone, forward the port over USB:

```bash
adb reverse tcp:5173 tcp:5173    # phone with USB debugging on, connected to the laptop running make dev
```

Then open `http://localhost:5173/complaint` in Chrome on the phone and check:

- [ ] The first mic tap asks for microphone permission; denying it shows a clear message and typing still works.
- [ ] With **हिन्दी** selected, speech is transcribed in Devanagari into the editable box, not sent until **भेजें**.
- [ ] Replies are spoken in Hindi (if the phone has a Hindi voice); 🔁 replays, ⏹ stops, 🔇 mutes.
- [ ] All buttons are easy to tap; the page scrolls and nothing is hidden behind the bottom bar.
- [ ] Pull-to-refresh mid-complaint restores the conversation.
- [ ] The final ticket card shows the ID and the disclaimer.

## Admin console

Open http://localhost:5173/admin and sign in with the admin PIN (see [Quick start](#quick-start)).

> **Prototype authentication.** One shared PIN, sent as the `X-Admin-Pin` header. There are no user accounts,
> so status changes and priority overrides are recorded as `admin`; the audit trail cannot say *which* person
> made a change. Fine for a hackathon demo; replace with real accounts (SSO/OIDC) before any real use.

1. **Sign in.** The PIN exists only on the server; the frontend never contains it. Wrong PINs show an error.
   After 10 wrong PINs from one client in 5 minutes, the server returns 429 until the window passes. During
   that time the correct PIN is refused too, so guessing can't continue.
2. **Dashboard.** Total, new, **Critical (all statuses)** with "N still open", in progress and resolved, plus
   counts by category and priority. All come from `GET /api/admin/stats`, and every number links to the
   filtered list.
3. **Complaints.** Search by ticket ID or location, filter by category, status and priority, 20 per page.
   Filters are kept in the URL.
4. **Complaint details.** Full description, citizen details, location, language, priority and its source,
   timestamps, status history and priority history.
5. **Update status.** Only the transitions the backend allows are offered (`allowed_transitions`). A note of at
   least 3 characters is required by the API (422 without one). The backend validates every transition
   (409 if not allowed).
6. **Override priority.** Choose a new priority and give a reason (required by the API). The badge shows
   **Set by rules** or **Admin override**, and each override is listed with its reason.
7. **Escalation draft.** A formal letter with placeholders for the recipient office, plus the ticket ID,
   details, location, requested action and date. Copy it or download it as text. Every draft starts and ends
   with **DRAFT — NOT SENT TO ANY GOVERNMENT DEPARTMENT**. Nothing is stored, emailed or submitted.
8. **Log out**, or the session locks itself after 30 minutes without activity. The session is kept in
   `sessionStorage`, so closing the tab also signs out. If the server rejects the PIN mid-session (for example,
   it was changed), you are returned to sign-in with an explanation.

### Before a public deployment

| Concern | What the prototype does | What to do when deploying |
|---|---|---|
| Admin identity | Shared PIN; every change recorded as `admin` | Real per-person accounts; keep the PIN only for local demos |
| Transport | HTTP in development | Serve only over **HTTPS**: the PIN travels in a header on every admin request |
| PIN exposure | Header only (never in URLs). Errors never echo it. API responses are `Cache-Control: no-store`. Kept in `sessionStorage` with a 30-minute idle timeout | Don't log request headers at the proxy; set a long, non-default `ADMIN_PIN` |
| Lockout store | Failed attempts are stored in the database, so all workers on the host share them and they survive restarts | Fine for this single-host SQLite app. For several hosts, use a shared store such as Redis |
| Client identity for the lockout | The TCP peer address. `X-Forwarded-For` is used **only** when the peer is listed in `TRUSTED_PROXIES`; the chain is read right to left, skipping trusted proxies | Set `TRUSTED_PROXIES` to your reverse proxy's address and make sure clients can't reach the API except through it. Leave it empty otherwise |

`make dev` sets `TRUSTED_PROXIES=127.0.0.1,::1`, because the API listens only on localhost and the Vite proxy
(which adds `X-Forwarded-For`) is the only local peer. Docker Compose leaves it empty, because the API port is
published and clients could reach it directly. Uvicorn runs with `--no-proxy-headers`, so `TRUSTED_PROXIES` is
the only place forwarding headers are trusted.

## API reference

Base path `/api`. Timestamps are UTC ISO 8601. Admin endpoints need the `X-Admin-Pin` header. In the examples,
set `PIN=$(make -s admin-pin)` first. All `/api` responses are `Cache-Control: no-store`.

### Endpoints

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/api/health` | – | Liveness and database check |
| POST | `/api/conversations` | – | Start a citizen conversation |
| POST | `/api/conversations/{session_id}/messages` | – | Send one citizen message |
| GET | `/api/conversations/{session_id}` | – | State, collected details, messages, ticket |
| POST | `/api/conversations/{session_id}/cancel` | – | Cancel (409 if a ticket already exists) |
| POST | `/api/complaints` | – | Create a simulated complaint directly |
| GET | `/api/admin/session` | PIN | Check a PIN (returns no citizen data) |
| GET | `/api/admin/stats` | PIN | Counts by status, category and priority; open critical |
| GET | `/api/complaints?q=&category=&status=&priority=&location=&limit=&offset=` | PIN | List and search, newest first |
| GET | `/api/complaints/{id}` | PIN | Details, including `allowed_transitions` |
| GET | `/api/complaints/{id}/history` | PIN | Status history, oldest first |
| PATCH | `/api/complaints/{id}/status` | PIN | `{"status", "note"}`; note required (3+ characters) |
| PATCH | `/api/complaints/{id}/priority` | PIN | `{"priority", "reason"}`; reason required |
| GET | `/api/complaints/{id}/priority-history` | PIN | Overrides with reasons |
| POST | `/api/complaints/{id}/escalation-draft` | PIN | Optional `{"recipient", "requested_action"}`; returns the letter, stores nothing |

### Errors

| Code | When |
|---|---|
| 401 | Missing or wrong `X-Admin-Pin` (the message never repeats the PIN) |
| 404 | Complaint or conversation not found |
| 409 | Status transition not allowed; cancelling a completed conversation; ticket still being created |
| 422 | Validation failed (body or query) |
| 429 | Too many wrong PINs from this client; see the `Retry-After` header |

### Conversation example

```bash
SID=$(curl -s -X POST localhost:8000/api/conversations -H 'Content-Type: application/json' \
  -d '{"message": "Meri gali ki light ek mahine se band hai."}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["session_id"])')

curl -s -X POST localhost:8000/api/conversations/$SID/messages -H 'Content-Type: application/json' \
  -d '{"text": "Vijay Nagar, Indore."}'

curl -s -X POST localhost:8000/api/conversations/$SID/messages -H 'Content-Type: application/json' \
  -d '{"text": "haan"}'
```

Every message response contains:

| Field | Meaning |
|---|---|
| `reply` | Full text to display and speak: safety notices first, then the reply, then the question |
| `question` | The one question in this reply (null when there is none, e.g. after the ticket) |
| `state`, `current_field` | Where the conversation is (see [state transitions](#state-transitions)) |
| `optional` | True when the current question can be skipped |
| `safety_notices` | `[{kind: hazard \| emergency \| cyber_fraud \| sensitive, text}]` |
| `actions` | Suggested buttons, e.g. `confirm`, `correct`, `cancel`, `skip`, `category:electricity`, `day_past` |
| `summary` | Label/value list while awaiting confirmation |
| `ticket` | After confirmation: `ticket_id`, `category`, `priority`, `summary`, `next_steps`, `simulated: true`, `disclaimer` |
| `error` | Why the last answer wasn't accepted (`invalid_amount`, `future_date`, `ambiguous_day`, …) |

### Admin examples

```bash
PIN=$(make -s admin-pin)

curl -s -H "X-Admin-Pin: $PIN" 'localhost:8000/api/complaints?q=indore&category=municipal&limit=20'

curl -s -X PATCH localhost:8000/api/complaints/15/status \
  -H "X-Admin-Pin: $PIN" -H 'Content-Type: application/json' \
  -d '{"status": "acknowledged", "note": "Forwarded to ward office"}'

curl -s -X PATCH localhost:8000/api/complaints/15/priority \
  -H "X-Admin-Pin: $PIN" -H 'Content-Type: application/json' \
  -d '{"priority": "high", "reason": "Unlit lane near a school"}'

curl -s -X POST localhost:8000/api/complaints/15/escalation-draft -H "X-Admin-Pin: $PIN"
```

An invalid transition returns 409:

```json
{"detail": "Cannot change status from 'acknowledged' to 'closed'",
 "current_status": "acknowledged", "requested_status": "closed"}
```

### Creating a complaint directly

```bash
curl -s -X POST localhost:8000/api/complaints -H 'Content-Type: application/json' -d '{
  "category": "municipal", "subcategory": "streetlight",
  "description": "Meri gali ki light ek mahine se band hai.",
  "citizen_name": "Sunita Verma", "location": "Vijay Nagar, Indore", "ward": "Ward 37", "language": "hinglish"
}'
```

| Field | Rules |
|---|---|
| `category` | `municipal`, `electricity`, `cyber_fraud`, `consumer` |
| `description` | 10–2000 characters |
| `citizen_name` | 1–100 characters |
| `location` | 2–200 characters; `ward` optional |
| `language` | `en`, `hi`, `hinglish` (default `en`) |
| `phone` | Optional Indian mobile, normalised to `+91XXXXXXXXXX` |
| `incident_at` | Optional ISO time of the incident; not in the future |

`priority`, `status` and `ticket_id` are set by the server; sending them returns 422. Every complaint response
includes `"simulated": true` and `"disclaimer": "SIMULATED – NOT SUBMITTED TO ANY GOVERNMENT DEPARTMENT"`.

## Conversation engine

The engine (`backend/app/engine/`) collects a complaint one question at a time. It never asks for something the
citizen already said, and it creates a ticket only after an explicit "yes". State is stored in SQLite, so a
conversation continues after a server restart.

### Demo conversation

```text
Citizen: Meri gali ki light ek mahine se band hai.
Saathi:  Samajh gaya, yeh municipal complaint hai.
         Yeh problem kis area ya ward mein hai? Shehar ka naam bhi bataiye.
Citizen: Vijay Nagar, Indore.
Saathi:  Main aapki complaint confirm karna chahta hoon:
         Category: Municipal · Problem: Street light kharab · Location: Vijay Nagar, Indore · Kab se: 1 mahina
         Kya yeh details sahi hain?
Citizen: Location Indore nahi, Bhopal hai
Saathi:  Update kar diya: Location ab Vijay Nagar, Bhopal hai.  … (updated summary) … Kya yeh details sahi hain?
Citizen: haan
Saathi:  Aapka simulated ticket ban gaya hai. Ticket ID: SIM-SS-20251127-0007 … Priority: Medium …
         Yeh Shikayat Saathi demo ke liye banaya gaya simulated ticket hai. Aapki complaint kisi bhi
         sarkari vibhag ko NAHI bheji gayi hai.
         This is a simulated ticket created for the Shikayat Saathi demo. Your complaint has NOT been
         submitted to any government department.
Citizen: haan
Saathi:  Aapka simulated ticket SIM-SS-20251127-0007 pehle hi ban chuka hai. …   (no second ticket)
```

### State transitions

| From | Message | To |
|---|---|---|
| `initial` | Problem description, category clear | `collecting`, or straight to `awaiting_confirmation` if nothing is missing |
| `initial` | Category unclear | `collecting`, asks which kind of problem (never guesses) |
| `collecting` | Valid answer | Next missing detail, or `awaiting_confirmation` |
| `collecting` | Invalid answer | Same question again, with `error` set |
| `collecting` | "Galat hai" | Re-asks the previous answer |
| `collecting` | "kal raat 9 baje" (no past or future words) | Asks "yesterday or tomorrow?", then stores the answer |
| `awaiting_confirmation` | "haan" / "yes" | `completed`; the ticket is created once |
| `awaiting_confirmation` | "nahi" / "galat hai" / "change" | `review`; asks which detail |
| `awaiting_confirmation` | "Location Indore nahi, Bhopal hai" | Updated summary; waits for a fresh "haan" |
| `review` | Detail chosen and corrected | `awaiting_confirmation` |
| Any state except `completed` | "cancel karo" | `cancelled` |
| Any state except `completed` | "start over" / "shuru se" | `initial`; details cleared, and the citizen is told |
| `completed` | Anything | Shows the same ticket again |

"Repeat karo" and "samajh nahi aaya" keep the state and re-ask; the second also adds an example.

### Details collected per category

| Category | Required | Optional |
|---|---|---|
| Municipal | Problem type, location, since when | – |
| Electricity | Problem type, location, bill month (billing) or since when (others) | Consumer number (billing and meter only) |
| Cyber fraud | Fraud type, amount lost (0 allowed), when it happened, city | Transaction / UPI reference |
| Consumer | Product, company/seller, problem, what the citizen wants, city | Purchase date, amount paid |

Name and phone are never asked for.

### Safety rules

These run on every message before anything else, so advice is never delayed by questions:

| Trigger | Advice |
|---|---|
| Live or exposed wire, open manhole, electrocution risk | Stay away, don't touch; call **112** if anyone is in danger; for live wires, the electricity provider's emergency number printed on the bill |
| Injury or immediate danger | Call **112** now, no need to finish the chat |
| Money lost to fraud | Call **1930** and report at **https://cybercrime.gov.in/**; call the bank to block the card or UPI |
| OTP, PIN or card number typed | Never share these; it has been removed from the conversation |

The assistant never claims to have frozen money, contacted authorities or filed an official report.
Electricity helplines differ by state and provider, so no single national number is presented.

### Priority rules

Set when the ticket is created. The first matching rule wins:

1. Safety hazard in any category (live or exposed wire, open manhole; English, Hinglish and Hindi phrases),
   including hazards mentioned later in the conversation → **critical**
2. Cyber fraud reported within 24 hours of the incident, or with no incident time → **high**
3. Cyber fraud reported later → **medium**
4. Municipal or electricity → **medium**
5. Consumer → **low**

An admin can override the priority with a reason; the complaint then shows `"priority_source": "admin"`.

### Ticket IDs and status transitions

Ticket IDs look like `SIM-SS-YYYYMMDD-XXXX`: the India (IST) calendar day, plus a per-day sequence. A unique
index prevents duplicates.

| From | Allowed to |
|---|---|
| `new` | `acknowledged`, `in_progress`, `rejected` |
| `acknowledged` | `in_progress`, `escalated`, `rejected` |
| `in_progress` | `escalated`, `resolved` |
| `escalated` | `in_progress`, `resolved` |
| `resolved` | `closed`, `in_progress` (reopen) |
| `rejected` | `closed` |
| `closed` | – (final) |

### Ticket creation and crash recovery

1. A conditional update moves the conversation from `awaiting_confirmation` to `completed` (the *claim*). Only
   one request can win it, so double taps and retries never create a second ticket.
2. The complaint is inserted with `conversation_id` set. A unique index on that column means a conversation can
   never have two complaints.
3. The conversation is linked to the complaint.

If the server dies between steps, the next request for that conversation repairs it:

| Interrupted after | Next request |
|---|---|
| Step 2 (complaint saved, link lost) | Finds the complaint by `conversation_id`, links it, shows the same ticket |
| Step 1 (claimed, no complaint), over 30 s ago | Releases the claim, says no ticket was created, asks to confirm again |
| Step 1, under 30 s ago | 409 "still being created" (another request is probably finishing it) |

### Language understanding

`app/ai/base.py` defines the provider interface: language, category, intent, correction parsing and field
extraction. `MockProvider` implements it with deterministic rules for English, Hindi and Hinglish. Validation
(`app/engine/fields.py`) and safety (`app/engine/safety.py`) do not depend on the provider, so an LLM provider
can be added later without changing the API or weakening the safety rules.

### Database changes

There is no migration framework. On startup, `init_db()` creates missing tables and adds columns introduced by
later milestones to existing SQLite files, so upgrading never requires deleting data.

## Testing

| Command | What runs | Count at time of writing |
|---|---|---|
| `make test-backend` | pytest: services, state machine, parsers, API, security, demo tools | 510 |
| `make typecheck` | TypeScript, including test files | – |
| `make test-frontend` | Vitest + Testing Library with fake speech APIs and a fake backend | 84 |
| `make e2e` | Real Chrome against a real backend and the production build | 22 |
| `make test` | The first three | 594 |
| `make verify` | `make test` + production build + `make e2e` | 616 |

`make e2e` builds the frontend, serves it with `vite preview` on port 5180, and starts a backend on port 8100
with a throwaway database and a random PIN. Your dev servers and data are untouched. It needs Google Chrome
(or `CHROME_PATH`). It covers:

- **Citizen journeys:** Hindi streetlight with a correction; electricity bill; UPI fraud (guidance before
  questions); live wire (112, no 1912); waterlogging; cancel; reload recovery; double and concurrent
  confirmation (one ticket); no ticket before "yes"; text-only mode; 320 px layout.
- **Admin journeys:** wrong and right PIN; dashboard numbers match the API; filter and search; status update with
  a required note; priority override with a reason; escalation draft not stored or sent; logout.
- **Security:** every protected endpoint rejects missing and wrong PINs; no PIN in URLs or errors; lockout
  after 10 failures; `X-Forwarded-For` trusted only from the proxy.
- **Privacy:** OTPs, PINs and card numbers never reach stored history; conversation endpoints expose no
  admin-only fields.

Set `E2E_KEEP=1` to keep the server logs after a run.

## Privacy and safety

- **Everything is simulated.** No complaint, ticket or letter is sent anywhere. The UI, the spoken replies, the
  API responses and the escalation drafts all say so.
- **Voice.** Speech recognition is done by the browser. **In Chrome, your audio is sent to Google's speech
  service** to be converted to text. The citizen app says this under the instructions; anyone can type instead.
  The app itself receives only the text you choose to send.
- **No secrets collected.** The assistant never asks for OTPs, PINs, passwords or card numbers, and tells
  citizens never to share them. If someone types one anyway, it is replaced with `[REDACTED]` before anything is
  stored, and they are warned.
- **Minimal personal data.** Name and phone are not asked for in the conversation. Escalation drafts never
  include the phone number.
- **Urgent help first.** 112 for immediate danger, 1930 and cybercrime.gov.in for financial fraud, and the
  electricity provider's own number for live wires, before any questions. No universal electricity number is
  presented, because helplines differ by state.
- **Storage.** Conversations and complaints are kept in a local SQLite file. Admin data requires the PIN, and API
  responses are never cached. A citizen's browser keeps only the conversation id, for 24 hours.
- **No secrets in the repository.** There is no default PIN in the code; a generated PIN is stored in a
  git-ignored file. `.env`, databases and the PIN file are all git-ignored. No API keys are used anywhere.

## Known limitations

- **Prototype authentication:** one shared admin PIN, no per-person accounts or audit identity.
- **Language understanding is rule-based:** it handles common phrasings in English, Hindi and Hinglish. Unusual
  wording falls back to asking again. Other Indian languages aren't understood yet.
- **Locations:** a location is picked up from a sentence only when a known city is named; otherwise it is
  asked. In Devanagari, only the city is extracted from a sentence.
- **Amounts:** need digits ("15 hazaar" works, "pandrah hazaar" doesn't). Number words work for durations.
- **Hinglish recognition** uses English (`en-IN`) recognition; strongly Hindi speech may transcribe better with
  हिन्दी selected.
- **Voice:** needs Chrome or Edge and an internet connection. Hindi speech output needs a Hindi voice on the
  device. **Not yet verified on a real Android phone** (see the checklist above).
- **Escalation drafts** are English only and not saved; recipient offices are placeholders.
- **Containers:** verified with Finch, not with Docker Desktop. The frontend container runs the Vite dev server,
  not a production web server.
- **Single host:** SQLite and the database-backed PIN lockout suit one machine. Several hosts would need a
  shared database and a shared rate-limit store such as Redis.
- **Shared phones:** an unfinished complaint stays visible on the device for up to 24 hours unless the citizen
  taps **New complaint**.

## Project layout

```
backend/
  app/
    main.py            app setup, startup (tables, PIN notice, seeding), no-store middleware
    config.py          settings from environment / .env
    admin_pin.py       ADMIN_PIN or a generated PIN file (python -m app.admin_pin)
    deps.py            admin PIN check, lockout, trusted-proxy client IP
    domain.py          enums, status transitions, disclaimer texts
    models.py          tables: complaint, statusevent, priorityevent, conversation, conversationmessage, adminauthfailure
    schemas.py         request and response bodies
    routers/           health, complaints, conversations, admin
    services/          complaints, tickets, priority rules, conversations, escalation letters
    ai/                provider interface, MockProvider, parsers (amounts, dates, places)
    engine/            state machine, fields and validation, safety, summaries, i18n strings
    seed/              sample complaints; python -m app.seed [--reset [--yes]]
                       national.py (geo, departments, offices), demo_complaints.py (~3,000), backfill.py
    auth.py, authz.py  per-user logins, sessions, lockout; the one scope filter
    phone.py           encrypted citizen phones (hash + last 4 for lookup/display)
    console_models.py  geo, departments, offices, users, assignments, follow-ups, calls, notifications
    national/          departments + SLAs, sample geography, spoken Hindi helpers, voice_tools.json
    routers/           + auth, console (/api/v2), voice (/api/v2/voice, voice platform webhook)
    services/          + console, stats_v2, routing (assignment), followups, notifier, voice_provider (outbound), call_sync, voice_routes,
                         call_sync (pull calls), voice_routes, masked_call, voice (agent tools), webhook, geo
  tests/               pytest
frontend/
  src/
    App.tsx            citizen app
    console/           national console at /admin (app shell, overview, queue, detail, officer home, settings)
    ui/                design system components (kit.tsx)
    admin/             previous PIN console (no longer routed)
    api/               typed citizen API client (mirrors backend schemas)
    components/        composer (mic + text), messages, safety notices, summary, ticket, starters
    hooks/             useSpeechRecognition, useSpeechSynthesis, useConversation
    demo/starters.ts   demo openers, sent to the real API
    i18n/ui.ts         interface labels (assistant text comes from the backend)
e2e/
  run.sh               starts throwaway servers and runs the suites
  lib.mjs              browser and API helpers
  tests/               citizen, admin, privacy
docs/plan/             design docs 02–07, voice agent designs + scripts (voice-agents/)
docs/screenshots/      console, officer mobile and citizen app
docker-compose.yml     backend + frontend, sqlite-data volume
Makefile               all commands above
```
