# 03 — Web console design: national control room and officer workspace

Status: design draft, no code changed. Builds on the current admin console
(`frontend/src/admin`: PIN login, Dashboard with 5 count cards + category/priority bars + latest list,
Complaints list with URL filters, Complaint detail with status/priority change and escalation draft).
Screenshots of today's UI were taken from http://localhost:5173/admin (slate-900 sidebar, indigo-600
active state, white rounded cards, amber "SIMULATED DATA" banner, Noto Sans + Noto Sans Devanagari).
This doc keeps that skeleton and that type stack. It changes the accent from indigo to a government navy
and adds scope, geography, SLA and the voice channel.

---

## 1. Personas and top jobs

| Persona | Who / device | Scope | Top jobs |
|---|---|---|---|
| **Super admin** (national control room) | Analyst or ops lead, 24" monitor, all day | Everything | 1. See where the system is failing *right now* (SLA breaches, call failures). 2. Drill state → district → office to find who is slow. 3. Triage the `general` queue (complaints the agent couldn't route). 4. Manage departments, offices, officers, SLA policies, the phone number. 5. Pull a shareable view for a review meeting. |
| **State nodal officer** (e.g. MP Electricity nodal) | Laptop at the state office | One department × one state | 1. Which districts in my state are breaching? 2. Chase the district officers who are slow (escalations land here). 3. Reassign between districts. 4. Report weekly numbers upward. |
| **District officer** (e.g. Indore Municipal Corporation) | Office desktop *and* a mid-range Android phone | One department × one district | 1. What is due today or already late? 2. Acknowledge new complaints within the first SLA step. 3. Assign to field staff. 4. Close with a note the citizen will hear. |
| **Field officer** (ward engineer, lineman, cyber cell constable) | Budget Android (5–6", 2–3 GB RAM, patchy 4G), Hindi first, low digital literacy | Their assigned complaints, one area | 1. "Which complaints are mine, and where?" 2. Call/visit the citizen. 3. Mark done with a short spoken or typed note, maybe a photo. That is all. |

Design rule from the field: **every role sees the same complaint model; only scope and the number of controls change.**

---

## 2. Information architecture

| Page | Route | Super admin | State nodal | District | Field |
|---|---|---|---|---|---|
| Login | `/admin/login` | ✓ | ✓ | ✓ | ✓ |
| National overview | `/admin` | home | — | — | — |
| Region overview (state/district drill) | `/admin/overview?state=…&district=…` | ✓ | home (pinned to own state) | ✓ (own district) | — |
| Officer home ("My work") | `/admin/home` | — | ✓ | home | home |
| Complaint queue | `/admin/complaints?…` | ✓ all | ✓ scoped | ✓ scoped | ✓ assigned-to-me |
| Complaint detail | `/admin/complaints/:ticket` | ✓ | ✓ | ✓ | ✓ (fewer actions) |
| General triage queue | `/admin/triage` | ✓ | — | — | — |
| Live calls | `/admin/live` | ✓ | ✓ (own scope) | — | — |
| Follow-ups & escalations | `/admin/followups` | ✓ | ✓ scoped | ✓ (office heads) | — |
| Reports / exports | `/admin/reports` | ✓ | ✓ | ✓ | — |
| Settings: departments, offices & jurisdictions, officers & roles, SLA policies, follow-up rules, calling, voice agent | `/admin/settings/*` | ✓ | officers in own scope only | — | — |
| Profile (language, password, phone) | `/admin/me` | ✓ | ✓ | ✓ | ✓ |

Navigation:
- **Desktop**: the current left sidebar stays (Overview · Complaints · Triage · Live calls · Reports · Settings), with a **scope pill** at the top showing who you are and where you sit: `Electricity · Madhya Pradesh · Indore`.
- **Phone (district/field)**: no sidebar. A bottom tab bar with 3 items: **My work · Complaints · Profile**, labels always visible, 56 px tall.
- The server enforces scope. The UI never shows a control that the API would reject. A district officer's filter bar has no State control, and the District control is locked to their own district with a 🔒 icon and the tooltip "Your jurisdiction".

---

## 3. National overview (super admin home)

Layout from top to bottom: global filter bar (sticky) → KPI strip → map + department×state heat table → trend + top categories → SLA leaderboard + live feed. Every number is a link that opens the queue with those filters applied.

### 3.1 KPI strip, with exact definitions

All metrics respect the active filters. "Period" = the date range in the filter bar (default: last 30 days). Times are IST. "Open" statuses = `{new, acknowledged, in_progress, escalated}`. "Terminal" = `{resolved, rejected, closed}`.

| KPI | Formula | Delta shown |
|---|---|---|
| **Open** | `count(status ∈ open)` at this moment (a snapshot, not limited to the period) | vs. same moment 7 days ago |
| **New today** | `count(created_at ≥ today 00:00 IST)` | vs. the same weekday last week, up to the same hour |
| **SLA breached** | `count(status ∈ open AND now > sla_due_at)`. Secondary line: *breach rate in period* = `count(resolved_at > sla_due_at OR (open AND now > sla_due_at)) / count(created in period)` | percentage points vs. previous period |
| **Avg resolution time** | **median** of `resolved_at − created_at` over complaints resolved in the period (only status `resolved`; `rejected` is excluded). Label it "Median time to resolve". Show P90 in the tooltip. A mean is skewed by a few cases that stay open for months | vs. previous period |
| **Callback success** | `callbacks where outcome = connected_and_delivered / callback attempts that were due` in the period. A "connected" attempt where the citizen hung up before the update was read counts as failed. Secondary: `% complaints with ≥1 successful update call` | pp vs. previous |
| **Resolution rate** | `count(status ∈ {resolved, closed} among created in period) / count(created in period)`. This is a cohort rate, which shows whether a period's complaints got solved. `rejected` is shown separately as the "Rejection rate" in the tooltip | pp vs. previous |

Each tile has a label, a big number, a delta with an arrow *and* the words "better/worse", and a 30-day sparkline. Colour never carries the direction alone.

### 3.2 India choropleth (left, 7/12 width)
- Colour by the **selected metric** (dropdown: SLA breached per 1 lakh population, Open, Breach rate, Median resolution time). The default is **breach rate**, because raw counts mostly show which states have the most people.
- Sequential single-hue scale (navy, 5 steps). States with fewer than 30 complaints in the period are hatched grey with the label "too few to rate".
- Hover shows a tooltip with the state, the metric, open count and the worst department. **Click** sets `state=<LGD code>`, and the map re-renders as that state's districts (the drill-down). A breadcrumb `India › Madhya Pradesh › Indore` sits above the map, and each crumb clears the levels below it.
- Every map has a table alternative: a "Show as table" toggle. This is also the screen-reader view.
- Boundaries: LGD-coded GeoJSON simplified to <300 KB for India, loaded per state for districts.

### 3.3 Department × state heat table (right, 5/12)
Rows are states (top 10 by the metric, then "Show all 36"). Columns are the 7 departments plus a Total. Each cell shows the breach rate % as text over a tinted background (same scale as the map). Clicking a cell sets `state` and `department` and opens the queue. Clicking a row header drills down like the map. Clicking a column header filters by department and stays on the overview.

### 3.4 Trend chart
Daily line chart over the period with three series: complaints **created**, **resolved**, and **open SLA-breached** (end-of-day snapshot). The breached series is dashed. Labels sit directly on the lines, not in a legend. A 7-day moving average is on by default and can be turned off. Brushing a range on the x-axis sets the date filter.

### 3.5 Top problem categories
A horizontal bar list of the top 10 `department › subcategory` pairs (e.g. *Electricity › Frequent power cuts*). Each bar shows the count and a ▲/▼ versus the previous period. Clicking a bar filters the queue. A small "rising" badge appears when a pair is up more than 50 % week over week with at least 20 complaints. This is how an outbreak (water contamination, a fraud wave) gets noticed early.

### 3.6 SLA-breach leaderboard ("Offices needing attention")
A table ranked by **open breached count**, with ties broken by median overdue time. Columns: office, department, district, open breached, oldest overdue (e.g. "19 d"), breach rate, trend. The control room needs absolute load here, so this table uses counts, not rates. A "Rate" toggle re-ranks by breach rate, limited to offices with at least 20 complaints. Each row links to the queue filtered to that office with `sla=breached`, and has a "Message nodal officer" action.

### 3.7 Live feed of incoming calls
A right-hand column that updates live (SSE). Each item: time · language chip · state/district · status of the call (`On call · 01:12` with a pulsing dot, `Filed SIM-SS-… → Electricity`, `Dropped before filing`, `Routed to General`). Clicking a filed item opens the complaint. A pause button freezes the feed. Above it is a header showing the voice number's health: `1800-XXX-XXXX · 23 active calls · 99.2 % answered today`. The feed stops animating under `prefers-reduced-motion`.

### 3.8 Follow-up effectiveness (tab on the overview + `/admin/followups`)
This view checks whether the automated chasing actually gets officers to act. All metrics respect the filters and are computed per office, district and state:

| Metric | Formula |
|---|---|
| Reminders sent | `count(followups)` in period, split by channel (SMS, WhatsApp, voice call) |
| Delivery / answer rate | SMS/WA `delivered / sent`; voice `answered / placed` |
| Response rate | `followups followed by a qualifying officer action (§5.5) within the rule's wait window / followups sent` |
| Median time to respond | median of `first qualifying action − first reminder` |
| Escalations per 100 complaints | `count(escalation steps) / complaints assigned × 100`, with a breakdown by rung reached |
| Reached super admin | `count(complaints whose ladder reached the top rung)`. This is the "nobody acted" number |

It is laid out as a funnel (Reminded → Responded at L1 → escalated L2 → … → super admin), with an office leaderboard underneath (worst response rate first, minimum 20 follow-ups). A per-officer view is available to supervisors only, because the numbers are used for performance follow-up.

---

## 4. Global filter bar

The bar is sticky on Overview, Region and Queue. Order: **Geography · Department · Status · Priority · SLA · Date · More (Language, Source, Assigned to, Office)**.

- **Cascading geography**: State (searchable, 36 entries) → District (enabled only once a state is chosen, showing that state's districts only) → Area (ward/ULB or block/GP, searchable) → optional pincode field. Changing the state clears district and area, and a toast offers Undo. A locked level shows 🔒 for scoped officers.
- **Department**: multi-select checkboxes with a count beside each option, e.g. `Electricity (1,204)`. Counts are calculated with all *other* filters applied, so a user can see what each option will give before picking it.
- **Status, Priority**: multi-select, with counts on each option.
- **SLA state**: single-select from `On track` (more than 25 % of the SLA left) · `Due soon` (25 % or less left, or under 24 h) · `Due today` · `Breached` · `Any`.
- **Date**: presets (Today, 7 d, 30 d, This month, FY to date) or a custom range. A second toggle chooses whether the range applies to *created* or *resolved*.
- **Language** (hi, en, hinglish, mr, ta, …) and **Source** (voice, web) sit under "More".
- **Chips**: every active filter shows as a removable chip under the bar, e.g. `Electricity ×`, `Breached ×`. A **Clear all** link and the result count `4,212 complaints` sit on the right.
- **URL is the state**: `/admin/complaints?state=23&district=437&dept=electricity,water&sla=breached&from=2026-11-01&to=2026-11-28`. Copy and reload reproduce the exact view. Codes are LGD numbers, so the URL works in any UI language.
- **Saved views**: a "Save view" button stores a name and the query string per user, with an optional "share with my office". These appear as quick tabs above the queue, e.g. `My breached`, `MP power cuts`. The super admin can publish views to everyone in a scope.
- **Drill-down rules**: map or heat-table clicks *add* to the filters and never replace other active ones. The breadcrumb and the chips both show the result. Browser Back undoes one drill. Moving from the overview to the queue carries every filter across.

---

## 5. Complaint queue and detail

### 5.1 Queue table
Columns (desktop): ☐ · **SLA chip** · Ticket ID (mono) · Citizen issue (one-line English summary + department/subcategory) · Location (area, district) · Priority · Status · Assigned to · Age · Last callback (✓/✗ icon + time). On a phone each row becomes a card: SLA chip and priority on the first line, the summary on the second, area and age on the third.

**SLA countdown chip**: `⏱ 2 d 4 h left` (on track, neutral), `⏱ 5 h left` (due soon, amber outline + clock icon), `⚠ Overdue 3 d` (breached, solid vermilion + warning icon), `✓ Met` / `✗ Missed` on terminal rows. The text always carries the meaning; colour only reinforces it.

**Default sort**: breached first (most overdue on top), then due soon by `sla_due_at` ascending, then critical/high priority, then oldest. Any column header can be sorted, and the sort is stored in the URL (`sort=-sla`).

**Bulk actions** (appear when rows are selected): Acknowledge · Assign to… · Change priority (reason required) · Move to department (only from the triage queue) · Export CSV. Resolve and Reject are left out of bulk on purpose, because each needs a citizen-facing note. After a bulk action a summary appears, e.g. "12 acknowledged, 1 failed: SIM-SS-…-0042 was already resolved by R. Verma".

**Empty and error states**: "No complaints match these filters. Clear the SLA filter?" offers a fix in one click. A failed load shows "Couldn't load complaints for Indore Electricity: the server didn't respond. Retry." with a Retry button.

### 5.2 Complaint detail
Two columns on desktop (8/4). On a phone they stack, and the action bar sticks to the bottom.

Left column:
1. **Header**: ticket ID, status badge, priority, SLA chip, department › subcategory, office, assigned officer.
2. **Citizen summary card**: the assigned officer sees the citizen's full name, exact location (house/lane, area, **landmark**, pincode, plus a map pin when one was captured), the problem, language and source (📞 Voice call, 28 Nov 10:42 IST, 3 min 12 s). **The phone number is never shown to any officer role**: it always appears as `+91 ••••• ••210`, and it is left out of API responses, CSV exports and print views, not just hidden in the UI. Only the super admin can reveal it, with a typed reason, and each reveal is written to the audit log. The card also shows "1 earlier complaint from this caller". That count is matched on the server without exposing the number.
3. **What the citizen said**: the original in the citizen's language (Devanagari, e.g. *"हमारे मोहल्ले में तीन दिन से बिजली नहीं है…"*) side by side with the **English summary** the agent produced, plus extracted fields (location, since when, meter no.). A "Machine summary, check the transcript" label sits on the summary.
4. **Call recording + transcript**: an audio player (play, ±10 s, 1×/1.5×/2× speed, a waveform with turn markers). Below it the transcript, alternating *Citizen* and *Saathi* turns. Clicking a line seeks the audio, and the current line is highlighted during playback. Each line has an "English" toggle. Download is limited by role.
5. **Timeline**: one chronological stream of status changes (old → new + reason + who), notes, assignment, priority overrides, callbacks (`📞 Update call · connected · citizen heard the note` / `✗ no answer, retry 18:00 IST`), SMS sent, escalations, **officer calls** (`📞 R. Verma called citizen · 4 m 05 s · ▶ recording`, or `✗ citizen didn't answer · retry scheduled 16:30 IST`), and **follow-ups** (§5.5). Filter chips: All · Status · Notes · Calls · Follow-ups.

Right column, the action panel:
- **📞 Call citizen**: the first and largest button in the panel (navy, full width). §5.4 covers how it works.
- **Assigned to**: shows the named officer and the reason they were picked ("Auto-assigned: Vijay Nagar ward, lowest open load"). Supervisors (office head and above) get **Reassign**: an officer picker scoped to the office, with each officer's open and late load beside the name, and a reason is required. Field officers have no reassign control. They get "This isn't mine", which sends the complaint back to the office head with a reason.
- **Change status**: only valid transitions appear (e.g. `new → acknowledged | rejected`). A reason is required for reject/escalate/resolve. Resolve and Reject *require* a citizen-visible note.
- **Add note** has two tabs, styled differently so they can't be confused:
  - *Internal* (grey, 🔒 "Only officers see this")
  - *For citizen* (blue, 📞 "Saathi will call Sunita and read this in Hindi"). Before sending, a preview shows the Hindi text the agent will speak. The officer can type in English; the system translates and shows the result.
- **Escalation draft**: the existing red-bordered draft (recipient, requested action), filled in with the SLA facts ("Filed 12 Nov, due 19 Nov, 9 days overdue, 2 callbacks"). It can be copied or sent to the next level in the SLA policy.
- **Ask Saathi to call**: a secondary link under the note box. The voice agent places an automated update call that reads the latest citizen note.

### 5.3 Auto-assignment
Every complaint filed is assigned straight away to a **named officer** of the responsible department, never to just an office:
1. Find the office whose jurisdiction (LGD area, falling back to district) covers the complaint for that department.
2. Inside the office, pick the officer mapped to that area (ward or feeder), breaking ties by the lowest open load. Officers on leave are skipped (the profile has an "On leave until" date).
3. If no officer matches, assign to the office head and show the badge "Assigned to head: no area officer".
4. Complaints in `general` or with low classifier confidence go to the super-admin triage queue instead.

The queue gets an **Assigned to** column and an "Unassigned / sent back" saved view for heads. Every reassignment adds a timeline entry (`Reassigned R. Verma → S. Khan by A. Jain: "Verma on field duty"`), and the new assignee receives an SMS/WhatsApp.

### 5.4 Masked calling ("Call citizen")
The officer presses the button. **Their own phone rings, from the Shikayat number.** When they pick up, they hear "Connecting you to the citizen for complaint ending 0001", and then the citizen is dialled and the two calls are bridged. The citizen sees the same Shikayat number, so neither side ever sees the other's real number. The officer's number comes from their profile, and they can change it per call to an office landline they have registered.

Call states, shown in a panel that stays open over the detail page (a bottom sheet on phones):

| State | What the officer sees | Next |
|---|---|---|
| Ringing you | "📲 Ringing your phone +91 ••••• ••457… pick up to continue" + Cancel | 30 s timeout → "You didn't pick up. [Try again]" |
| Connecting citizen | "📞 Calling Sunita Bai…" with an animated dots row | 40 s no answer → *Didn't answer* |
| In call | "● In call · 02:14" + case facts card (problem, landmark, last note) + quick "Add note after call" | citizen or officer hangs up → *Ended* |
| Ended | "Call ended · 4 m 05 s. Recorded." + [Add note] [Mark resolved] | entry on timeline with ▶ recording |
| Citizen didn't answer / busy | "Sunita didn't answer." + **Schedule retry** [In 1 h] [This evening 18:00] [Tomorrow 10:00] or "Ask Saathi to try and connect you" | the retry is logged on the timeline; after 3 failures the complaint shows "Citizen unreachable" |
| Failed | "Couldn't place the call: the calling service didn't respond. Try again in a minute; if it keeps failing, tell your nodal officer." | — |

**Disabled states**: the button stays visible, greyed out with the reason written under it:
- Outside allowed hours: "Calls to citizens are allowed 09:00–20:00 IST. Next window opens 9:00 tomorrow. [Schedule for 9:00]". The window is set per state in Settings.
- Citizen asked not to be called ("Citizen opted out of calls, SMS only").
- Limit reached: "3 calls today already; next allowed tomorrow" (anti-harassment cap).
- No phone on your profile: "Add your mobile number in Profile to use calling."
- Complaint closed for more than 7 days.

Every call, connected or not, becomes a timeline entry with who called, the duration, the outcome, and the recording. Officers can play recordings of their own complaints; supervisors can play recordings in their scope.

### 5.5 Officer follow-ups and escalation ladder
The system chases the assigned officer itself, so nobody has to remember to.

- **Triggers** (configurable, §7): not acknowledged within *X* h; no update for *Y* days ("stale"); SLA due in 24 h; SLA breached; a citizen calls again about the same complaint.
- **Sequence per trigger**: SMS/WhatsApp to the officer (with ticket, problem, and a link to the complaint) → after *N* hours with no action, an **automated voice call to the officer** ("Complaint 0001, power cut in Vijay Nagar, is 1 day overdue. Press 1 to acknowledge, 2 to request more time.") → if there is still no action, **escalate one rung**: assigned officer → office head → district nodal → state nodal → super admin. Each rung receives the complaint in their "Escalated to you" list and gets its own reminders.
- **What counts as a response**: any status change, citizen note, call to the citizen, or a "need more time" request (with a new date, which the supervisor approves). Opening the complaint does not count.
- **In complaint detail**, a "Follow-ups" card above the timeline shows the ladder as a horizontal stepper: `Officer ✓ SMS 09:00 · ✓ call 13:00 (no answer) → Office head ● SMS 17:00 → District nodal ○ due 29 Nov 09:00`. Each step shows the channel, the time, delivered/answered/acted, and who is responsible *now*.

---

## 6. Officer dashboard ("My work")

The goal is that someone who has never used a dashboard knows what to do within 5 seconds.

- Pinned **above** everything, only when non-empty: a vermilion banner **"↑ Escalated to you (2)"** with the complaints that reached this officer from the rung below, or that they are being chased about. Each item shows how many reminders were sent ("3 reminders · last: voice call 13:00"). Officers can't dismiss the banner; it clears only when they act.
- Next comes the **three big buttons**, each with a count, an icon and a word: `⚠ देरी / Late 4` (overdue) · `⏱ आज / Due today 7` · `● नए / New 3`. Tapping one opens the list with that filter. Nothing else sits above the fold.
- Every card also carries a large **📞 Call citizen** button (§5.4), because calling is the most common field action. Reminder SMS and voice calls deep-link straight to the complaint.
- Below them is a single list sorted by urgency, using the queue card from §5.1. Each card has **one primary button** that matches the next step: `Acknowledge` → `Start work` → `Mark resolved`. Other actions sit behind "More".
- Resolving opens a short sheet: "What did you do?" with a 🎤 voice-note button (speech-to-text, in Hindi), 3 quick-pick phrases ("Repaired", "Visited, not found", "Sent to other department"), and an optional photo. A preview reads "Saathi will tell the citizen: …" before the officer confirms.
- **हिंदी / English** toggle in the header, remembered per user and defaulting from the officer's profile. Every string, status and department name is translated. Ticket IDs and numbers stay in Latin digits.
- Office heads and district officers also get a strip of their staff with each person's open, late and "not responding to reminders" counts, plus the Reassign button.
- Plain language throughout: the UI says "Late" instead of "SLA breached" and "Seen" instead of "Acknowledged". The shared codes stay underneath.
- Works offline-tolerant: the last loaded list stays readable without a network, actions queue with a "Will send when online" chip, and a failure says what failed and offers Retry.

---

## 7. Admin settings

| Section | Contents |
|---|---|
| **Departments** | 7 v1 departments: name in Hindi and English, icon, code, active toggle, subcategories (the agent uses these for classification), default priority per subcategory, the routing keywords and examples the agent uses. `general` cannot be deleted. |
| **Offices & jurisdictions** | Tree view State → District → Area. Each office = department + jurisdiction (one or more LGD units) + parent office (escalation target) + working hours/holidays. A validation warning appears when an area×department pair has no office, e.g. "12 wards in Indore have no Water office: complaints will fall to General." |
| **Officers & roles** | Name, phone (OTP login), email, role (`super_admin`, `state_nodal`, `district_nodal`, `office_head`, `field_officer`, `viewer`), mapped areas (wards/feeders) for auto-assignment, on-leave dates, phone used for masked calls and reminder calls, office, UI language, active. Invite by SMS. Bulk CSV import. Deactivating an officer requires reassigning their open complaints first. Audit log of every role change. |
| **SLA policies** | Per department × priority (optionally overridden per state): acknowledge-within, resolve-within, business vs calendar hours, escalation ladder (assigned officer → office head → district nodal → state nodal → super admin), and the callback cadence (update call on status change; reminder call when due). A preview line: "A high-priority Electricity complaint filed Fri 17:00 IST is due Mon 17:00 IST." |
| **Follow-up rules** | Per department (optionally per state). One row per trigger (not acknowledged in X h · stale Y days · due in 24 h · breached · citizen called again), each with a channel sequence (e.g. `WhatsApp → wait 4 h → voice call → wait 4 h → escalate one rung`), quiet hours for officers (no reminder calls 21:00–08:00 IST), a per-day reminder cap per officer, and whether "need more time" requests need approval. A dry-run preview: "With these rules, complaint 0001 would have been reminded 3 times and reached the office head at 17:00." A "Test on me" button sends the reminder to the admin's own phone. |
| **Calling** | Allowed citizen-call hours per state (default 09:00–20:00 IST), max officer calls per complaint per day (default 3), ring timeouts, recording on/off + retention, caller ID shown (the Shikayat number), and a kill switch with a reason that officers see. |
| **Voice agent number** | Number(s), live/degraded/down status, concurrent calls vs capacity, answer rate, average call length, languages enabled, greeting text, after-hours message, and the last 10 failed calls with reasons. Read-only for everyone except the super admin. |

---

## 8. Visual system

**Tone**: calm, official, legible. Think DigiLocker or the GOV.UK design system, not a startup dashboard. Use white surfaces, one navy accent, generous labels, and no gradients, glassmorphism or decorative illustration. A tricolour hairline (saffron/white/green, 3 px) at the top of the header is the only national motif.

**Colour tokens** (all text/background pairs ≥ 4.5:1; status is never shown by colour alone, always with text + icon):

| Token | Hex | Use |
|---|---|---|
| `--ink` | `#0B1F33` | text |
| `--brand` | `#1F3A93` (navy) | primary buttons, active nav, map scale top |
| `--surface` / `--canvas` | `#FFFFFF` / `#F3F5F9` | cards / page |
| Map sequential scale | `#E8EDF7 → #A9BBE3 → #5F7FC9 → #2E4FA3 → #14296B` | choropleth, heat table |
| SLA on track | `#3B4A5C` text on `#EEF1F5`, icon ⏱ | neutral on purpose: on-track is not news |
| SLA due soon | `#7A4A00` on `#FFF3D6`, amber border, icon ⏱ | |
| SLA breached | `#FFFFFF` on `#B3261E` (vermilion), icon ⚠ | |
| Met / resolved | `#0B5C4A` on `#DDF3EC`, icon ✓ | teal-green (works for deuteranopes against vermilion via lightness + icon) |
| Priority | critical `▲▲` solid `#7A1E14`; high `▲` outline `#B3261E`; medium `■` `#1F3A93` outline; low `▼` grey | shape + text carry the level |
| Status | new = blue outline; acknowledged = navy tint; in_progress = amber tint; escalated = vermilion outline + ↑; resolved = green ✓; rejected = grey ⊘; closed = grey solid | |

Simulate the palette under protanopia, deuteranopia and tritanopia before shipping. The pair that must stay distinct is breached against met.

**Typography**: keep `Noto Sans` + `Noto Sans Devanagari` (already in `index.css`). Add `Noto Sans Mono` for ticket IDs. Body 16 px (17 px on the officer home); Devanagari gets line-height 1.6 because matras clip at 1.4. Sizes: 14 / 16 / 20 / 24 / 32 (KPI numbers), using tabular figures for numbers. Use the Indian numbering system (`1,23,456`) and show dates as `28 Nov 2026, 10:42 IST`.

**Density**: the control room uses a *comfortable/compact* toggle (rows 44/36 px). Officer screens are always comfortable, with 48 px minimum touch targets.

**Accessibility (WCAG 2.2 AA)**: keyboard path through filters → table → detail, visible 3 px focus ring (already present), skip link (present), `aria-live="polite"` on the live feed and counts (rate-limited), a table alternative for every chart, captions plus transcript for the audio, no information carried by hover alone, and text that still works at 200 % zoom.

**Responsive / low-end Android**: officer routes ship <150 KB JS gzipped, with the map and charts code-split onto the overview only. Lists use server pagination (20 per page) with no infinite scroll on 2 GB RAM phones. System fonts serve as a fallback while Noto loads. Breakpoints: <640 phone (bottom tabs, cards), 640–1024 tablet (collapsible sidebar), >1024 desktop (sidebar + 12-column grid).

---

## 9. Wireframes

### 9.1 Login
```
┌──────────────────────────────────────────────┐
│ ▬▬▬ saffron/white/green hairline ▬▬▬          │
│        [emblem]  Shikayat Saathi              │
│        शिकायत साथी · Officer console            │
│                               [हिंदी | English]│
│  ┌────────────────────────────────────────┐  │
│  │ Mobile number                          │  │
│  │ [ +91  98XXX XXXXX               ]     │  │
│  │ [        Send OTP  (navy)        ]     │  │
│  │ ── or ──                               │  │
│  │ Sign in with Parichay / SSO            │  │
│  └────────────────────────────────────────┘  │
│  Trouble signing in? Call your nodal officer │
│  SIMULATED DATA banner (demo builds only)    │
└──────────────────────────────────────────────┘
```

### 9.2 National overview (super admin, desktop)
```
┌────────┬─────────────────────────────────────────────────────────────────────────────┐
│Shikayat│ Super admin · All India                       [हिं|EN]  R. Iyer ▾            │
│ Saathi ├─────────────────────────────────────────────────────────────────────────────┤
│        │[State ▾][District ▾🔒][Area ▾] [Dept ▾ 2] [Status ▾] [Priority ▾] [SLA ▾]   │
│▣ Overvw│[Last 30 days ▾] [More ▾]          Saved: [My breached][MP power] [Save view]│
│☰ Compl.│ Chips: Electricity ×  Water ×                       48,212 complaints · Clear│
│⇄ Triage├────────────┬───────────┬────────────┬────────────┬────────────┬────────────┤
│◉ Live  │ OPEN       │ NEW TODAY │SLA BREACHED│MEDIAN TO   │ CALLBACK   │ RESOLUTION │
│▤ Report│ 12,480     │ 1,932     │ ⚠ 2,114    │ RESOLVE    │ SUCCESS    │ RATE       │
│⚙ Settgs│ ▲4% worse  │ ▲8% vs Fri│ 17.0% rate │ 3.4 days   │ 81%        │ 68%        │
│        │ ~~~~~      │ ~~~~~     │ ▲1.2pp wrse│ ▼0.3d bettr│ ▼2pp worse │ ▲3pp bettr │
│        ├────────────┴───────────┴──┬─────────┴────────────┴────────────┴────────────┤
│        │ India › (click a state)   │ Dept × State — breach rate %                   │
│        │ Colour: [Breach rate ▾]   │        Mun  Elec Watr Cybr Bank Cons Gen  Tot  │
│        │      ▓▓                   │ UP    ▓22  ▓31  ▒18  ░9   ░7   ▒14  ▒12  21   │
│        │    ▓▓▓▓▒▒                 │ BR    ▓25  ▓▓38 ▒19  ░8   ░6   ▒11  ▒15  24   │
│        │   ▒▒▓▓▓▒░░                │ MP    ▒17  ▓29  ▒16  ░7   ░5   ░9   ▒10  17   │
│        │    ░▒▒▒░░  ▒              │ MH    ░9   ▒15  ▒13  ░6   ░4   ░8   ░7   11   │
│        │     ░░▒░                  │ …  [Show all 36]                               │
│        │ ░low ▒ ▓ ▓▓high ▨too few  │ [Show map as table]                            │
│        ├───────────────────────────┴──┬─────────────────────────────────────────────┤
│        │ Trend (daily, 7-day avg)     │ Top problems              vs prev 30 d      │
│        │  created ───╮  ╭──           │ Elec › Power cuts   ████████ 6,210 ▲12% RISING│
│        │  resolved ──╰──╯             │ Mun  › Garbage      ██████   4,880 ▼3%      │
│        │  breached - - - - -          │ Watr › No supply    █████    4,102 ▲6%      │
│        │  1 Nov ............ 28 Nov   │ Cybr › UPI fraud    ████     3,317 ▲51% RISING│
│        ├──────────────────────────────┴────────────────────┬────────────────────────┤
│        │ Offices needing attention   [Count | Rate]        │ LIVE CALLS  1800-XXX ●  │
│        │ Office            Dept  Dist     Brch Oldest Rate │ 23 active · 99.2% ans.  │
│        │ Patna DISCOM-E    Elec  Patna    212  19 d   41%  │ 10:42 HI Indore ●01:12 │
│        │ Lucknow Nagar Ni. Mun   Lucknow  188  27 d   33%  │ 10:41 HI Patna  Filed →│
│        │ Indore MPWZ       Elec  Indore   141  11 d   29%  │   SIM-SS-…-0003 Elec   │
│        │ [Message nodal]  … view all                       │ 10:40 TA Chennai Gen ⇄ │
│        └───────────────────────────────────────────────────┴────────[⏸ Pause]──────┘
```

### 9.3 State drill-down (after clicking Madhya Pradesh)
```
┌─────────────────────────────────────────────────────────────────────────────┐
│ India › Madhya Pradesh                         Chips: State: MP ×  Clear all │
├─────────────┬─────────────┬─────────────┬──────────────┬─────────┬──────────┤
│ OPEN  1,104 │ NEW TODAY 162│ ⚠ BREACHED 188│ MEDIAN 3.1 d │ CB 84%  │ RES 71%  │
├─────────────┴─────────────┴─────────────┴──────┬───────┴─────────┴──────────┤
│ MP districts (55)   Colour: [Breach rate ▾]    │ District × Dept (breach %)  │
│     ┌─┐┌──┐                                    │         Mun Elec Watr Tot   │
│   ┌─┘▒└┘▓▓└┐   hover: Indore                   │ Indore  ▒14 ▓29  ▒15  19    │
│   │░ ▒ ▓ ▒ │   Breach 19% · Open 241           │ Bhopal  ░8  ▒18  ▒12  12    │
│   └┐░ ▒▒ ░┌┘   Worst: Electricity              │ Gwalior ▒16 ▓33  ▓24  23    │
│    └──────┘    [click → district]              │ …                           │
├────────────────────────────────────────────────┴─────────────────────────────┤
│ Offices in MP needing attention     │ Top problems in MP                     │
│ Indore MPWZ Elec   141  11 d  29%   │ Elec › Power cuts      ███████ 512     │
│ Gwalior Nagar Ni.  77   8 d   22%   │ Watr › Dirty water     ████    233     │
│ [Open MP queue: 188 breached →]     │                                        │
└─────────────────────────────────────┴────────────────────────────────────────┘
```

### 9.4 Complaint queue
```
┌──────────────────────────────────────────────────────────────────────────────┐
│ Complaints        Saved: [All][My breached][Due today][Unassigned] [Save view]│
│ [Filter bar as 9.2]  Chips: MP × Indore × Electricity × Breached ×  141 · Clear│
├──────────────────────────────────────────────────────────────────────────────┤
│ 3 selected: [Acknowledge] [Assign to ▾] [Priority ▾] [Export]       [✕]     │
├──┬──────────────┬────────────────┬──────────────────────┬─────────┬────┬─────┤
│☐ │ SLA ↓        │ Ticket         │ Issue                │ Area    │Pri │Stat │…Assignee  Age  Last call
├──┼──────────────┼────────────────┼──────────────────────┼─────────┼────┼─────┤
│☑ │⚠ Overdue 3 d │SIM-SS-…-0001   │No power 3 days, whole│Vijay Ngr│▲ Hi│Ackd │ R.Verma  6 d  ✗ 09:10
│  │              │                │lane · Elec›Power cut │Indore   │    │     │
│☑ │⚠ Overdue 1 d │SIM-SS-…-0014   │Transformer sparking  │Palasia  │▲▲Cr│New  │ —        2 d  ✓ Tue
│☐ │⏱ 5 h left    │SIM-SS-…-0020   │Wrong bill amount     │Rajwada  │■ Md│InPr │ S.Khan   4 d  ✓ 10:02
│☐ │⏱ 2 d 4 h left│SIM-SS-…-0031   │Meter not working     │Bhawarkua│▼ Lo│New  │ —        1 d  —
├──┴──────────────┴────────────────┴──────────────────────┴─────────┴────┴─────┤
│ Showing 1–20 of 141            [‹ Prev]  Page 1 of 8  [Next ›]               │
└──────────────────────────────────────────────────────────────────────────────┘
```

### 9.5 Complaint detail
```
┌────────────────────────────────────────────────────────────────────────────────┐
│ ‹ Back to queue (filters kept)                                                 │
│ SIM-SS-20261128-0001   [Acknowledged] [▲ High] [⚠ Overdue 3 d]                  │
│ Electricity › Power cuts · Indore MPWZ Zone 3                                  │
├───────────────────────────────────────────────────┬────────────────────────────┤
│ CITIZEN                                           │ ┏━━━━━━━━━━━━━━━━━━━━━━━━┓ │
│ Sunita Bai · +91 ••••• ••210 🔒 · Hindi           │ ┃  📞  CALL CITIZEN      ┃ │
│ Lane 4, Vijay Nagar · Landmark: near Shiv Mandir  │ ┃  Your phone will ring  ┃ │
│ Indore 452010 · [📍 map] · 1 earlier complaint    │ ┗━━━━━━━━━━━━━━━━━━━━━━━━┛ │
├───────────────────────────────────────────────────┤ Last: ✗ no answer 11:02    │
│ WHAT SHE SAID              │ ENGLISH SUMMARY      │────────────────────────────│
│ "हमारे मोहल्ले में तीन दिन से   │ No electricity in the │ Assigned  R. Verma (auto:  │
│ बिजली नहीं है, सब्ज़ी ख़राब हो │ lane for 3 days; her │  Vijay Nagar ward)         │
│ रही है…"                     │ stock is spoiling.   │ [Reassign ▾] (heads only)  │
│                            │ ⓘ Machine summary    │ Status [In progress ▾]     │
├───────────────────────────────────────────────────┤ Reason [__________][Save]  │
│ RECORDING ▶ ‖ ⟲10 ⟳10 1×▾  ▁▃▅▂▇▃▁▅▂   01:12/03:12 │────────────────────────────│
│ Saathi : नमस्ते, शिकायत साथी… [EN]                   │ NOTE [🔒 Internal|📞 Citizen]│
│▶Citizen: हमारे मोहल्ले में तीन दिन से… (highlighted) │ ┌────────────────────────┐ │
├───────────────────────────────────────────────────┤ │Lineman visiting today  │ │
│ FOLLOW-UPS (who is responsible now: Office head)  │ └────────────────────────┘ │
│ Officer ✓──────────► Office head ●──► Dist nodal ○│ Saathi will say (Hindi):   │
│ R. Verma            A. Jain          due 29 Nov   │ "आज लाइनमैन आएंगे…" [Send]  │
│ WA 09:00 ✓read      WA 17:00 ✓sent    09:00 IST   │ Ask Saathi to call ›       │
│ Call 13:00 ✗no ans                                │────────────────────────────│
├───────────────────────────────────────────────────┤ ESCALATION DRAFT           │
│ TIMELINE [All|Status|Notes|Calls|Follow-ups]      │ To: Exec. Engineer, Indore │
│ 28 Nov 17:00 ↑ Escalated to office head A. Jain   │ "Filed 22 Nov, due 25 Nov, │
│ 28 Nov 13:00 🤖 Reminder call to R. Verma: no ans. │  3 d overdue, 3 reminders" │
│ 28 Nov 11:02 📞 R. Verma → citizen: didn't answer, │ [Copy] [Send to next rung] │
│              retry scheduled 16:30                │                            │
│ 27 Nov 16:10 📞 R. Verma ↔ citizen 4m05s ▶ rec.    │                            │
│ 27 Nov 16:02 🔒 Note (R. Verma): feeder fault      │                            │
│ 22 Nov 10:42 Filed by voice call · auto-assigned  │                            │
└───────────────────────────────────────────────────┴────────────────────────────┘
```

### 9.6 Officer home (phone, Hindi)
```
┌──────────────────────────────┐
│ शिकायत साथी      [हिं|EN] ☰   │
│ बिजली · इंदौर · ज़ोन 3          │
├──────────────────────────────┤
│ ↑ आपको भेजी गई (Escalated  2) │  ← vermilion banner, only if >0
│   0001 · 3 रिमाइंडर · कॉल 13:00 │
├──────────────────────────────┤
│ ┌──────────────────────────┐ │
│ │ ⚠  देरी (Late)        4  │ │  ← solid vermilion
│ └──────────────────────────┘ │
│ ┌──────────────────────────┐ │
│ │ ⏱  आज तक (Due today)  7  │ │  ← amber outline
│ └──────────────────────────┘ │
│ ┌──────────────────────────┐ │
│ │ ●  नई (New)           3  │ │  ← navy outline
│ └──────────────────────────┘ │
├──────────────────────────────┤
│ ⚠ 3 दिन देरी    ▲ ज़रूरी        │
│ 3 दिन से बिजली नहीं            │
│ विजय नगर · शिव मंदिर के पास      │
│ [📞 कॉल करें] [काम शुरू करें ▶]  │
├──────────────────────────────┤
│ ⏱ 5 घंटे बाकी   ■ सामान्य       │
│ गलत बिजली बिल · राजवाड़ा       │
│ [📞 कॉल करें] [हल हो गया ✓]     │
├──────────────────────────────┤
│ [मेरा काम]  [शिकायतें]  [प्रोफ़ाइल]│
└──────────────────────────────┘
```

### 9.7 Masked call panel (bottom sheet on phone, side sheet on desktop)
```
 1. Ringing you            2. Connecting citizen      3. In call
┌──────────────────────┐  ┌──────────────────────┐  ┌──────────────────────┐
│ 📲 Ringing your phone │  │ 📞 Calling Sunita Bai │  │ ● In call   02:14    │
│ +91 ••••• ••457       │  │ • • •                │  │ Sunita Bai           │
│ Pick up to continue. │  │ Her number stays     │  │ Power cut, 3 days    │
│ Call shows as        │  │ hidden from you, and │  │ Near Shiv Mandir     │
│ Shikayat 1800-XXX.   │  │ yours from her.      │  │ Last note: feeder    │
│ [ Cancel ]           │  │ [ Cancel ]           │  │ 🔴 Recording          │
└──────────────────────┘  └──────────────────────┘  │ (hang up on phone)   │
                                                     └──────────────────────┘
 4a. Ended                 4b. Citizen didn't answer  Disabled (outside hours)
┌──────────────────────┐  ┌──────────────────────┐  ┌──────────────────────┐
│ ✓ Call ended 4m 05s  │  │ ✗ Sunita didn't      │  │ ░ 📞 Call citizen ░  │
│ Saved to timeline    │  │   answer (rang 40 s) │  │ Calls to citizens are│
│ with recording.      │  │ Try again:           │  │ allowed 09:00–20:00   │
│ [ Add note ]         │  │ [In 1 h][18:00][Tmrw]│  │ IST. Now 20:40 IST.  │
│ [ Mark resolved ]    │  │ [Ask Saathi to try]  │  │ [Schedule for 9:00]  │
│ [ Close ]            │  │ 2 of 3 tries today   │  └──────────────────────┘
└──────────────────────┘  └──────────────────────┘
```

---

## 10. Demo-video friendliness (2-minute cut)

| Time | Screen | Story beat |
|---|---|---|
| 0:00–0:20 | Phone call (citizen side, subtitles) | Sunita calls in Hindi; Saathi asks for the pincode and reads back the reference number; an SMS arrives. |
| 0:20–0:35 | **National overview, live feed** | Her call appears live: `On call` → `Filed → Electricity, Indore`. The KPI "New today" ticks up by 1. |
| 0:35–0:55 | **Map drill** India → MP → Indore → heat table cell → queue | Shows the national scale in three clicks, with the breadcrumb and chips visibly following each click. |
| 0:55–1:20 | **Complaint detail** | Hindi original next to the English summary, playing the recording with the transcript highlighting along, then a citizen note with the Hindi preview. |
| 1:20–1:40 | **Officer home on a phone** (Hindi) | A reminder WhatsApp opens the "Escalated to you" banner. The officer taps **📞 Call citizen**: his phone rings, Sunita is bridged in, and neither number is shown (the masked call panel). He hangs up, taps "Resolved" and speaks a note. |
| 1:40–2:00 | Phone again + overview | Saathi calls Sunita with the update; the timeline shows `✓ citizen heard the note`; resolution rate ticks. Close on the follow-up funnel: "and when nobody acts, Saathi chases them, all the way up." |

Demo prep: seed data with a realistic geographic spread (not 14 rows), a "demo clock" so SLA countdowns are mid-range, a live feed driven by a script, and the amber SIMULATED DATA banner kept visible. That banner is honest and it reads well on camera.
