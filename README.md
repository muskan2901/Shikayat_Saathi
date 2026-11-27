# Shikayat Saathi

A voice-first assistant that helps Indian citizens describe a public grievance in English, Hindi or Hinglish.

> **Prototype.** Every ticket this app creates is **simulated**. Nothing is submitted to any real
> government department, and the app never claims otherwise. Every ticket in every API response
> carries `"simulated": true` and the label
> **SIMULATED – NOT SUBMITTED TO ANY GOVERNMENT DEPARTMENT**.

## Status

| Milestone | Scope | State |
|---|---|---|
| 0 | Scaffold, `/api/health`, Vite proxy, Docker Compose | ✅ Done |
| 1 | Data model, complaints API, status history, priority rules, seed data | ✅ Done |
| 2 | Stateful conversation engine: mock AI, corrections, safety advice, simulated tickets | ✅ Done |
| 3 | Voice-first citizen app: speech in/out, text fallback, reload recovery, demo starters | ✅ Done |
| 4 | Admin console: PIN sign-in, dashboard, complaint management, priority override, escalation drafts | ✅ Done |
| 5 | Demo mode: streetlight, electricity bill, UPI fraud | Planned |
| 6 | Accessibility and polish | Planned |

## Stack

- **Frontend:** React 19, Vite, TypeScript, Tailwind CSS v4
- **Backend:** Python 3.12+, FastAPI, SQLModel, SQLite
- **Voice:** browser Web Speech API (best in Chrome desktop and Android Chrome; text input is the fallback)
- **AI:** rule-based mock provider. **No API keys needed.**

## Run locally

Requirements: [uv](https://docs.astral.sh/uv/) and Node 20+.

```bash
make install   # backend venv + frontend node_modules
make dev       # API on :8000, web app on :5173 (Ctrl+C stops both)
```

Open http://localhost:5173. Interactive API docs: http://localhost:8000/docs

On startup the API creates `backend/data/shikayat.db` and inserts 14 sample complaints.

| Command | Effect |
|---|---|
| `make seed` | Insert sample complaints that are missing. Safe to repeat. |
| `make reset-db` | Delete the local database. It is recreated and re-seeded on next start. |
| `make test` | pytest, TypeScript type-check and Vitest |

Configuration is optional. Copy `.env.example` to `.env` to override defaults.

## Citizen app (frontend)

Open http://localhost:5173 on a phone-sized screen.

- **Speak or type.** Tap the large microphone and speak. What was heard appears in the text box; the
  citizen checks or edits it and presses **Send**. Nothing is sent automatically. Low-confidence results
  get an extra "please check" warning. Typing works everywhere.
- **Language.** हिन्दी / Hinglish / English. Recognition uses `hi-IN` for Hindi and `en-IN` for Hinglish
  and English. The choice is sent when a conversation starts. Changing it mid-complaint changes the
  interface and microphone; replies stay in the complaint's language (a note says so).
- **Spoken replies.** Each reply is read aloud in its language, with **Replay**, **Stop** and a mute
  toggle. If the device has no Hindi voice, Hindi replies are shown as text with a note (an English voice
  reading Devanagari is unintelligible). Tapping the mic stops playback.
- **Safety first.** Urgent notices appear above the reply as alerts, with large **Call 112 / 1930** and
  website buttons.
- **Confirm, correct, cancel.** The summary card shows the collected details; buttons come from the API.
  Each button sends a plain phrase the engine already understands (`yes`, `change`, `skip`, …); Cancel
  uses the cancel endpoint.
- **Ticket.** The ticket card shows the ID, category, priority, next steps and the exact disclaimer.
- **Reload.** The session id is kept in `localStorage` for 24 hours and the conversation is rebuilt from
  `GET /api/conversations/{id}`. **New complaint** forgets it on this device.
- **Demo starters.** Streetlight, electricity bill, UPI fraud and waterlogging. Each sends a real first
  message to the API in the selected language. `backend/tests/test_demo_starters.py` checks the engine
  understands all twelve.

### Browser support

| Browser | Voice input | Spoken replies |
|---|---|---|
| Chrome desktop, Chrome Android | ✅ (needs internet; Chrome sends audio to Google's speech service) | ✅ |
| Edge desktop | ✅ | ✅ |
| Safari macOS / iOS | Partial; varies by version, needs Siri/dictation enabled | ✅ |
| Firefox | ❌ text input only (the mic is disabled with an explanation) | ✅ |

Hindi voices: Android and Chrome desktop usually have one; many Windows and macOS installs do not.

### Frontend layout

```
frontend/src/
  App.tsx                  page: header, language, messages, composer
  api/                     typed client and schema types (mirrors backend/app/schemas.py)
  hooks/                   useSpeechRecognition, useSpeechSynthesis, useConversation
  components/              Composer (mic + text), MessageList, SafetyNotices, SummaryCard,
                           TicketCard, ActionBar, DemoStarters, LanguagePicker, Linkified
  demo/starters.ts         demo openers (sent to the real API)
  i18n/ui.ts               interface labels only; all assistant text comes from the backend
  test/                    fakes for speech APIs and the backend
```

## Admin console

Open http://localhost:5173/admin and sign in with the admin PIN.

**PIN configuration.** The PIN lives only on the server: `ADMIN_PIN` in `.env` (default `1234` for the
demo). The frontend never contains it; the login screen checks what you type against
`GET /api/admin/session`. Change it for any shared demo:

```bash
echo "ADMIN_PIN=482913" >> .env   # then restart make dev
```

> **Prototype authentication.** One shared PIN, sent as the `X-Admin-Pin` header. There are no user
> accounts, so status changes and priority overrides are recorded as `admin`; the audit trail cannot say
> *which* person made a change. Fine for a hackathon demo; replace with real accounts (SSO/OIDC) before
> any real use.

**Workflow**

1. **Sign in.** Wrong PINs show an error. After 10 wrong PINs from one client in 5 minutes the server
   returns 429 until the window passes (the correct PIN is refused too, so guessing can't continue).
2. **Dashboard.** Totals, new, critical, in progress, resolved, plus counts by category and priority, all
   from `GET /api/admin/stats`. **Critical (all statuses)** counts every critical complaint; the line under it
   and the red banner show **open** critical ones (not resolved, rejected or closed). Every number links to
   the filtered list.
3. **Complaints.** Search by ticket ID or location, filter by category, status and priority, 20 per page.
   Filters are kept in the URL.
4. **Complaint details.** Full description, citizen details, location, language, priority and its source,
   timestamps, status history and priority history.
5. **Update status.** Only the transitions the backend allows are offered (`allowed_transitions`). A note
   of at least 3 characters is required by the API (422 without one), not just the UI. The backend validates
   every transition (409 if not allowed).
6. **Override priority.** Choose a new priority and give a reason (required by the API). The badge shows
   "Set by rules" or "Admin override", and each override is listed with its reason.
7. **Escalation draft.** Generates a formal letter with placeholders for the recipient office, the ticket ID,
   details, location, requested action and date. It can be copied or downloaded as text. Every draft starts
   and ends with **DRAFT — NOT SENT TO ANY GOVERNMENT DEPARTMENT**. Nothing is stored, emailed or submitted.
8. **Log out**, or the session locks itself after 30 minutes without activity. The session is kept in
   `sessionStorage`, so closing the tab also signs out. If the server rejects the PIN mid-session (e.g. it was
   changed), you are returned to sign-in with an explanation.

### Before a public deployment

| Concern | What the prototype does | What to do when deploying |
|---|---|---|
| Admin identity | Shared PIN; every change recorded as `admin` | Real per-person accounts; keep the PIN only for local demos |
| Transport | HTTP in development | Serve only over **HTTPS**: the PIN travels in a header on every admin request |
| PIN exposure | Header only (never in URLs); error messages never echo it; admin responses are `Cache-Control: no-store`; stored in `sessionStorage` with a 30-minute idle timeout | Don't log request headers at the proxy; set a long, non-default `ADMIN_PIN` |
| Lockout store | Failed attempts are stored in the database, so all workers on the host share them and they survive restarts | Fine for this single-host SQLite app. For several hosts, move it to a shared store such as Redis |
| Client identity for the lockout | The TCP peer address. `X-Forwarded-For` is used **only** when the peer is listed in `TRUSTED_PROXIES`; the chain is read right to left, skipping trusted proxies | Set `TRUSTED_PROXIES` to your reverse proxy's address, and make sure clients can't reach the API except through it. Leave it empty otherwise |

`make dev` sets `TRUSTED_PROXIES=127.0.0.1,::1`, because the API listens only on localhost and the Vite
proxy (which adds `X-Forwarded-For`) is the only local peer. Docker Compose leaves it empty, because the API
port is published and clients could reach it directly. Uvicorn runs with `--no-proxy-headers`, so
`TRUSTED_PROXIES` is the only place forwarding headers are trusted.

### Admin API

All require `X-Admin-Pin`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/admin/session` | Check a PIN (returns no citizen data) |
| GET | `/api/admin/stats` | Counts by status, category, priority; open critical |
| GET | `/api/complaints?q=&category=&status=&priority=&limit=&offset=` | List and search (`q` = ticket ID, location or ward) |
| GET | `/api/complaints/{id}` | Details, including `allowed_transitions` |
| GET | `/api/complaints/{id}/history` | Status history |
| PATCH | `/api/complaints/{id}/status` | `{"status", "note"}` (note required) |
| PATCH | `/api/complaints/{id}/priority` | `{"priority", "reason"}` (reason required) |
| GET | `/api/complaints/{id}/priority-history` | Overrides with reasons |
| POST | `/api/complaints/{id}/escalation-draft` | Optional `{"recipient", "requested_action"}`; returns the letter |

## Run with Docker

```bash
make docker-up   # or: docker compose up --build
```

SQLite data lives in the `sqlite-data` volume.

## API

Base path `/api`. All timestamps are UTC ISO 8601 (`...Z`).

Admin endpoints need the header `X-Admin-Pin: 1234`. This is a **demo gate, not real authentication**.

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/api/health` | – | Liveness and DB check |
| POST | `/api/complaints` | – | Create a simulated complaint |
| GET | `/api/complaints` | PIN | List with filters and pagination |
| GET | `/api/complaints/{id}` | PIN | Complaint details |
| PATCH | `/api/complaints/{id}/status` | PIN | Change status (records history) |
| PATCH | `/api/complaints/{id}/priority` | PIN | Admin priority override (`reason` required) |
| GET | `/api/complaints/{id}/history` | PIN | Status history, oldest first |

### Create

```bash
curl -s -X POST localhost:8000/api/complaints -H 'Content-Type: application/json' -d '{
  "category": "municipal",
  "subcategory": "streetlight",
  "description": "Meri gali ki light ek mahine se band hai.",
  "citizen_name": "Sunita Verma",
  "phone": "9000000001",
  "location": "Vijay Nagar, Indore",
  "ward": "Ward 37",
  "language": "hinglish"
}'
```

```json
{
  "id": 15,
  "ticket_id": "SIM-SS-20251127-0007",
  "category": "municipal",
  "priority": "medium",
  "priority_source": "rules",
  "status": "new",
  "phone": "+919000000001",
  "created_at": "2025-11-27T17:42:35.557289Z",
  "simulated": true,
  "disclaimer": "SIMULATED – NOT SUBMITTED TO ANY GOVERNMENT DEPARTMENT",
  "...": "other fields echoed back"
}
```

| Field | Rules |
|---|---|
| `category` | `municipal`, `electricity`, `cyber_fraud`, `consumer` |
| `description` | 10–2000 characters |
| `citizen_name` | 1–100 characters |
| `location` | 2–200 characters; `ward` optional |
| `language` | `en`, `hi`, `hinglish` (default `en`) |
| `phone` | Optional Indian mobile; normalised to `+91XXXXXXXXXX` |
| `incident_at` | Optional ISO time of the incident; not in the future |

`priority`, `status` and `ticket_id` are set by the server. Sending them returns 422.

### List and filter

```bash
curl -s -H 'X-Admin-Pin: 1234' \
  'localhost:8000/api/complaints?category=cyber_fraud&priority=high&location=pune&limit=20&offset=0'
```

Returns `{"items": [...], "total": N, "limit": 20, "offset": 0}`, newest first.
`location` is a case-insensitive substring match on location or ward. `limit` is 1–100.

### Update status

```bash
curl -s -X PATCH localhost:8000/api/complaints/15/status \
  -H 'X-Admin-Pin: 1234' -H 'Content-Type: application/json' \
  -d '{"status": "acknowledged", "note": "Forwarded to ward office", "changed_by": "admin"}'
```

An invalid transition returns **409**:

```json
{"detail": "Cannot change status from 'acknowledged' to 'closed'",
 "current_status": "acknowledged", "requested_status": "closed"}
```

### History

```bash
curl -s -H 'X-Admin-Pin: 1234' localhost:8000/api/complaints/15/history
```

```json
[
  {"old_status": null, "new_status": "new", "note": "Simulated complaint created", "changed_by": "citizen", "...": "..."},
  {"old_status": "new", "new_status": "acknowledged", "note": "Forwarded to ward office", "changed_by": "admin", "...": "..."}
]
```

### Errors

| Code | When |
|---|---|
| 401 | Missing or wrong `X-Admin-Pin` |
| 404 | Complaint does not exist |
| 409 | Status transition not allowed |
| 422 | Validation failed (body or query) |

## Conversation API (citizen chat)

The conversation engine collects a complaint one question at a time, then creates a **simulated**
ticket through the same complaints service the admin API uses. No PIN is needed; each conversation is
identified by an unguessable 32-character session id. State is stored in SQLite, so a conversation
continues after a server restart.

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/conversations` | Start. Body: `{"message"?, "language"?: "en"\|"hi"\|"hinglish", "citizen_name"?}` |
| POST | `/api/conversations/{session_id}/messages` | Send one citizen message. Body: `{"text": "..."}` |
| GET | `/api/conversations/{session_id}` | State, collected details, message history, ticket |
| POST | `/api/conversations/{session_id}/cancel` | Cancel (409 if a ticket already exists) |

Every message response (`ConversationTurnOut`) contains:

| Field | Meaning |
|---|---|
| `reply` | Full text to display and speak: safety notices first, then the reply, then the question |
| `question` | The one question in this reply (null when none, e.g. after the ticket is created) |
| `state`, `current_field` | Where the conversation is (see transitions below) |
| `optional` | True when the current question can be skipped |
| `safety_notices` | `[{kind: hazard\|emergency\|cyber_fraud\|sensitive, text}]` |
| `actions` | Suggested buttons, e.g. `confirm`, `correct`, `cancel`, `skip`, `category:electricity` |
| `summary` | Label/value list while awaiting confirmation |
| `ticket` | After confirmation: `ticket_id`, `category`, `priority`, `summary`, `next_steps`, `simulated: true`, `disclaimer` |
| `error` | Why the last answer was not accepted (`invalid_amount`, `future_date`, …) |

The ticket's `disclaimer` is always exactly:

> This is a simulated ticket created for the Shikayat Saathi demo. Your complaint has NOT been submitted to any government department.

### Example

```bash
SID=$(curl -s -X POST localhost:8000/api/conversations -H 'Content-Type: application/json' \
  -d '{"message": "Meri gali ki light ek mahine se band hai."}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["session_id"])')

curl -s -X POST localhost:8000/api/conversations/$SID/messages -H 'Content-Type: application/json' \
  -d '{"text": "Vijay Nagar, Indore."}'

curl -s localhost:8000/api/conversations/$SID
```

### Demo conversation

Real output from `make dev`. The duration was in the first message ("ek mahine se"), so it is not asked again.

```text
Citizen: Meri gali ki light ek mahine se band hai.
Saathi:  Samajh gaya, yeh municipal complaint hai.
         Yeh problem kis area ya ward mein hai? Shehar ka naam bhi bataiye.

Citizen: Vijay Nagar, Indore.
Saathi:  Dhanyavaad.
         Main aapki complaint confirm karna chahta hoon:
         Category: Municipal
         Problem: Street light kharab
         Location: Vijay Nagar, Indore
         Kab se: 1 mahina
         Simulated ticket banane ke liye 'haan', kuch badalne ke liye 'badalna hai', ya 'cancel' bolein.
         Kya yeh details sahi hain?

Citizen: Galat hai
Saathi:  Aap kaunsi detail badalna chahte hain: Problem, Location, Kab se ya Category?

Citizen: Location Indore nahi, Bhopal hai
Saathi:  Update kar diya: Location ab Vijay Nagar, Bhopal hai.
         Main aapki complaint confirm karna chahta hoon:
         ... (updated summary) ...
         Kya yeh details sahi hain?

Citizen: haan
Saathi:  Aapka simulated ticket ban gaya hai.
         Ticket ID: SIM-SS-20251127-0007
         Category: Municipal
         Priority: Medium
         Summary: Street light kharab, Vijay Nagar, Bhopal, 1 mahina
         Aage aap kya kar sakte hain: Official complaint ke liye apne nagar nigam ki helpline, app ya
         website, ya national grievance portal https://pgportal.gov.in/ use kijiye. ...
         Yeh Shikayat Saathi demo ke liye banaya gaya simulated ticket hai. Aapki complaint kisi bhi
         sarkari vibhag ko NAHI bheji gayi hai.
         This is a simulated ticket created for the Shikayat Saathi demo. Your complaint has NOT been
         submitted to any government department.

Citizen: haan
Saathi:  Aapka simulated ticket SIM-SS-20251127-0007 pehle hi ban chuka hai. ...   (no second ticket)
```

Other flows covered by tests:

- **UPI fraud:** "UPI se paise kat gaye, fraud hua hai" → 1930 / cybercrime.gov.in advice immediately →
  amount → when → reference (optional) → city → summary. Reported within 24 h → **high** priority.
- **Electricity bill:** "Bijli ka bill galat aaya hai" → consumer number (optional) → location → bill month.
- **Live wire (Hindi):** "हमारी गली में बिजली का नंगा तार लटक रहा है" → stay-away advice, 112 and the electricity provider's emergency number first →
  **critical** priority.
- **Unclear:** "I have a problem" → asks which category instead of guessing.

### State transitions

| From | Message | To |
|---|---|---|
| `initial` | problem description, category clear | `collecting` (or straight to `awaiting_confirmation` if nothing is missing) |
| `initial` | category unclear | `collecting` with `current_field = "category"` |
| `collecting` | valid answer | `collecting` (next missing field) or `awaiting_confirmation` |
| `collecting` | invalid answer | `collecting`, same question, `error` set |
| `collecting` | "Galat hai" | `collecting`, re-asks the previous answer |
| `collecting` | "kal raat 9 baje" (no tense) | `collecting`, asks "yesterday or tomorrow?", then stores the answer |
| `awaiting_confirmation` | "haan" / "yes" | `completed` (ticket created once) |
| `awaiting_confirmation` | "nahi" / "galat hai" / "change" | `review`, asks which detail |
| `awaiting_confirmation` | "Location Indore nahi, Bhopal hai" | `awaiting_confirmation` with the updated summary |
| `review` | detail chosen and corrected | `awaiting_confirmation` |
| any except `completed` | "cancel karo" | `cancelled` |
| any except `completed` | "start over" / "shuru se" | `initial` (details cleared, citizen told) |
| `completed` | anything | `completed`, replays the same ticket |

"Repeat karo" and "samajh nahi aaya" keep the state and re-ask (the second adds an example).

### Details collected per category

| Category | Required | Optional |
|---|---|---|
| Municipal | problem type, location, since when | – |
| Electricity | problem type, location, bill month (billing) or since when (others) | consumer number (billing/meter only) |
| Cyber fraud | fraud type, amount lost (0 allowed), when it happened, city | transaction / UPI reference |
| Consumer | product, company/seller, problem, what you want, city | purchase date, amount paid |

Name and phone are never asked for. OTPs, PINs, passwords, CVVs and card numbers are never asked for;
if a citizen types one, it is replaced with `[REDACTED]` before storage and they are warned.

### Safety rules

Checked on every message before anything else, so advice is never delayed by questions:

| Trigger | Advice |
|---|---|
| Live/exposed wire, open manhole, electrocution risk | Stay away, don't touch, call **112** if anyone is in danger, and the electricity provider's emergency number printed on the bill for live wires |
| Injury or immediate danger | Call **112** now, no need to finish the chat |
| Money lost to fraud | Call **1930** and report at **https://cybercrime.gov.in/**, call the bank |
| OTP / PIN / card number typed | Never share these; removed from the conversation |

The assistant never claims to have frozen money, contacted authorities or filed an official report.
Priority is set by the existing priority service (`app/services/priority.py`), which sees the citizen's
words including hazards mentioned mid-conversation.

### Ticket creation and crash recovery

1. A conditional update moves the conversation from `awaiting_confirmation` to `completed` (the *claim*).
   Only one request can win it.
2. The complaint is inserted with `conversation_id` set. A unique index on that column means a
   conversation can never have two complaints.
3. The conversation is linked to the complaint (`complaint_id`).

If the server dies between steps, the next request for that conversation repairs it:

| Interrupted after | Next request |
|---|---|
| Step 2 (complaint saved, link lost) | Finds the complaint by `conversation_id`, links it, shows the same ticket |
| Step 1 (claimed, no complaint), over 30 s ago | Releases the claim, tells the citizen no ticket was created, asks to confirm again |
| Step 1, under 30 s ago | 409 "still being created" (another request is probably finishing it) |

### Database changes

There is no migration framework. `init_db()` creates missing tables and adds columns introduced later
(`complaint.conversation_id` with its unique index, `conversation.pending`) to existing SQLite files,
so `make reset-db` is not needed after upgrading.

### AI provider

`app/ai/base.py` defines the interface (language, category, intent, correction parsing, field extraction).
`MockProvider` implements it with deterministic rules for English, Hindi and Hinglish. The state machine,
validation (`app/engine/fields.py`) and safety rules (`app/engine/safety.py`) do not depend on the provider,
so an LLM provider can be added later without changing the API.

### Known limitations of the mock provider

- Understands common phrasings only. Unusual wording falls back to asking the question again.
- Location from free text is only picked up when a known city is named; otherwise it is asked.
  In Devanagari, only the city is extracted from a sentence (there are no capital letters to find the area).
- Number words are supported only for durations ("ek mahina"); amounts need digits ("15 hazaar" works,
  "pandrah hazaar" does not).
- "Kal" (and "parso") mean both yesterday and tomorrow. Past or future words in the same answer decide
  ("kal raat paise kat **gaye**" = yesterday); otherwise the assistant asks. "Kal se" (since kal) is read as
  the past. Free-text extraction never guesses.
- Electricity helplines differ by state and provider, so citizens are pointed to the number on their bill
  rather than a single national number.
- Other Indian languages are not understood yet. Replies are in English, Hindi or Hinglish.

## Domain rules

### Ticket IDs

`SIM-SS-YYYYMMDD-XXXX`. The date is the India (IST) calendar day; `XXXX` is a per-day sequence
starting at `0001`. A unique index guarantees no duplicates.

### Status transitions

| From | Allowed to |
|---|---|
| `new` | `acknowledged`, `in_progress`, `rejected` |
| `acknowledged` | `in_progress`, `escalated`, `rejected` |
| `in_progress` | `escalated`, `resolved` |
| `escalated` | `in_progress`, `resolved` |
| `resolved` | `closed`, `in_progress` (reopen) |
| `rejected` | `closed` |
| `closed` | – (final) |

Each change writes a `StatusEvent`. Creation writes the first event (`null → new`).
`created_at` never changes; `updated_at` changes on every update.

### Priority

Computed when the complaint is created. The first matching rule wins:

1. Safety hazard in any category (live or exposed wire, open manhole; English, Hinglish and Hindi phrases) → **critical**
2. Cyber fraud reported within 24 hours of `incident_at`, or with no `incident_at` → **high**
3. Cyber fraud reported later → **medium**
4. Municipal or electricity → **medium**
5. Consumer → **low**

An admin can override priority with `PATCH /priority`; the response then shows `"priority_source": "admin"`.

## Sample data

`backend/app/seed/sample_complaints.json` holds 14 complaints from 14 cities across all four categories,
every priority level, and all seven statuses, in English, Hindi and Hinglish. Names and phone numbers
are fictional. Each sample has a stable `seed_key`, so seeding never creates duplicates.
Timestamps are relative to seeding time so the demo always looks recent.

## Layout

```
backend/
  app/
    domain.py        enums, status transitions, disclaimer text
    models.py        SQLModel tables: Complaint, StatusEvent, Conversation, ConversationMessage
    schemas.py       request/response bodies and validation
    routers/         HTTP layer (health, complaints, conversations)
    services/        complaints, tickets, priority rules, conversations (persistence, idempotency)
    ai/              provider interface, MockProvider, deterministic parsers
    engine/          state machine, fields & validation, safety, summaries, i18n strings
    seed/            sample data + idempotent seeder (python -m app.seed)
    deps.py          admin PIN check
  tests/
frontend/            Vite + React + TypeScript + Tailwind
```
