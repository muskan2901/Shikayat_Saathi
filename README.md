# Shikayat Saathi · शिकायत साथी

**One phone number for every everyday public problem.** Call **+91 22 6809 2953**, say the problem in Hindi,
Hinglish or English, and an AI voice agent files it with the right department and officer, then follows up
until it is resolved.

**Live demo:** https://shikayat-saathi-seven.vercel.app (console: `/admin`, click **Try a demo account**)

Potholes, no water, uncollected garbage, a wrong electricity bill, a UPI scam, a refund that never came:
most people don't know where to complain, so they let it be, and the government never finds out.
Shikayat Saathi turns those silent problems into tracked tickets.

> **Prototype.** Every complaint shown is simulated. Nothing is sent to a real government department.

Built by **Team Prompt Pirates**: Abhishek Chauhan & Muskan.

## Run it (one command)

```bash
git clone https://github.com/muskan2901/Shikayat_Saathi.git
cd Shikayat_Saathi
docker compose up --build
```

Open **http://localhost:5173**. You need no `.env` file and no API keys.

| Page | URL | What you see |
|---|---|---|
| Landing page | http://localhost:5173/ | Start here: what it is, the helpline number, and the way in for citizens and staff |
| Citizen app | http://localhost:5173/complaint | File a complaint by voice or text |
| National console | http://localhost:5173/admin | Click **Try a demo account** to sign in with one click |

- **First start takes about a minute.** It fills an empty database with 11 states, 7 departments, 141 offices,
  107 staff accounts and about 3,000 simulated complaints from the last 60 days.
- **Demo sign-in.** Passwords are generated on first start and printed in `docker compose logs backend`.
  The sign-in page lists them because `SHOW_DEMO_LOGINS` is `"true"` in `docker-compose.yml`. Set it to
  `"false"` before putting the app on a public URL.
- **Stop:** `docker compose down`. Data survives restarts; `docker compose down -v` deletes it.

## The landing page

The landing page at **http://localhost:5173/** is the public front door, the page you share with people:

- **Hero:** "One number for every complaint. In your language." with a **Call now** button for
  **+91 22 6809 2953** (on a phone, tapping it dials the number), plus **File a complaint online** (opens
  `/complaint`) and **Staff login** (opens `/admin`).
- **The silent-problems loop:** a problem happens, nobody knows where to complain, it is left alone, the
  government never hears of it, and nothing gets fixed.
- **Not just street lights:** everyday problems mapped to the 7 departments: potholes and garbage
  (municipal), no water, power cuts and wrong bills, UPI scams (call 1930 first), bank charges, faulty
  products, and anything else.
- **How it works:** Call → AI files it → Routed → Reminders → Escalated.
- **For citizens:** any language, an SMS ticket reference, callbacks with updates, and a phone number that
  stays private.
- **For departments:** "Every complaint, one console." It shows filters by state, department and area,
  jurisdiction-scoped logins, deadlines with an escalation ladder, and the call transcript and recording
  on every ticket.

## How it works

1. **The citizen calls** the Saathi voice line, or uses the web app at `/complaint`.
2. **The voice agent listens**, works out the department (municipal, electricity, water, cyber fraud,
   banking, consumer or general), asks only for the details that are missing, and reads the summary back.
   Urgent advice comes first: for example, "call 1930" for a fraud.
3. **A ticket is created** and routed to the officer who covers that area and department. The citizen gets
   a reference number.
4. **Follow-ups run on their own.** If the officer misses the acknowledge or resolve deadline, the system
   reminds them by voice call, then escalates to the office head, the state nodal officer and the super admin.
5. **The console shows everything.** Officers see their queue. Admins see an India map, state and district
   drill-downs, department heat tables and offices that need attention. Each person sees only their own
   jurisdiction.

## Features

- **Voice first, in Indian languages:** Hindi, Hinglish and English, by phone or in the browser.
- **Automatic routing:** department plus geography (state → district → area) selects the officer.
- **Jurisdiction-scoped logins:** super admin (all of India), department admin (one department in one state) and
  officer (their own areas). Out-of-scope complaints are hidden.
- **Privacy:** citizen phone numbers are stored encrypted, and no console user ever sees them. "Call
  citizen" rings the officer first, then connects the citizen, and both see only the Shikayat number.
- **Full record per complaint:** the original Hindi text, an English summary, the call transcript and
  recording, the timeline, notes, and an escalation letter draft.
- **Safety:** OTPs, PINs and card numbers are redacted before anything is stored.

## Tech stack

| Layer | Choice |
|---|---|
| Frontend | React 19, Vite, TypeScript, Tailwind CSS v4 |
| Backend | Python 3.12, FastAPI, SQLModel |
| Database | SQLite (created and seeded on first start) |
| Voice | A hosted voice-AI agent platform: 4 multi-node agents (Citizen Line, Officer Connect, Officer Follow-up, Citizen Update) |
| In-browser voice | Web Speech API (speech to text and text to speech) |
| Packaging | Docker Compose: one backend service and one frontend service |

## Configuration (optional)

The app runs with no configuration. To turn on real phone calls, copy `.env.example` to `.env` and fill in
the voice platform values:

| Variable | What it does |
|---|---|
| `VOICE_API_BASE`, `VOICE_API_KEY` | Voice platform API, used for outbound calls and syncing finished calls |
| `VOICE_FROM_NUMBER` | The number outbound calls come from |
| `VOICE_*_AGENT_ID` | The ids of the 4 voice agents |
| `PUBLIC_API_BASE` | Public https URL of the backend, once it is hosted |

Without these, every screen still works. Outbound calls appear on the timeline as "not sent", with the
reason. Secrets the app needs (the phone encryption key, the voice-tool key, the webhook secret, demo
passwords) are generated into `backend/data/` on first start. That folder is git-ignored.

## Run without Docker

You need [uv](https://docs.astral.sh/uv/) and Node.js 20+.

```bash
make install   # Python and Node dependencies
make dev       # API on :8000, web app on :5173 (Ctrl+C stops both)
make demo-logins
```

## Project layout

```
backend/app/     FastAPI app: routers, services (routing, follow-ups, calls), seed data
frontend/src/    landing/ (landing page), App.tsx (citizen app), console/ (national console)
docs/plan/       design docs and the voice-agent designs
docker-compose.yml
```
