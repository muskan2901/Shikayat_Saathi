# 07 — Console UX review: functional test matrix, bugs, target UX

Status: review only. No code or data was changed. Tested 29 Nov 2026, 00:20–00:50 IST, against
http://localhost:5173/admin (Vite dev server) and http://localhost:8000 (FastAPI).
Method: Playwright drives the real UI (click, select, type, back/forward). Each check then calls the API
directly with the same parameters, from a separate cookie session, and compares the count and the first 20
ticket ids. Scripts and raw JSON results: `scratchpad/ux/{matrix,drill,scope_ui,tasks}.py` and
`*-v5.json` (session scratchpad). Screenshots: `docs/plan/screens/ux/`.

## 0. Which versions were tested

The redesign was landing while I tested. Fingerprint = `shasum` of every file under `frontend/src`.

| run | time (IST) | frontend fingerprint | data | what ran |
|---|---|---|---|---|
| v1 | 00:22 | `a7b63b5` | 325 complaints | first look, screenshots `v1-*` |
| v2 | 00:27 | `858eda6` | 325 | full matrix, drill-downs, scope/Hindi/phone (`v2-*`) |
| v3 | 00:33 | `2dc5048` (adds ⌘K `CommandMenu`) | 325 | persona tasks (`v3-*`) |
| v4 | 00:35–00:39 | `aca120c` → `719d1ad` mid-run | 325 → re-seeded during run | full re-run, partly invalid (data grew under it) |
| **v5 (final)** | 00:41–00:45 | **`719d1ad`** (unchanged start to end) | **3,025** (someone re-seeded; stable for the whole run) | full matrix + drill-downs + scope/Hindi/phone + tasks |

All numbers below are from **v5** unless marked v2. Every v2 FAIL reproduced on v5, with the same root
cause. The v5 frontend has a collapsible "Filters" button on phones, the ⌘K menu, and the redesigned officer home.

## 1. Functional test matrix

**Totals (v5): 77 PASS, 23 FAIL.** That is 89 scripted checks (75 PASS / 14 FAIL) plus 11 targeted checks
(2 PASS / 9 FAIL). A PASS means the UI count equals the API count **and** the first 20 rows match in order.

### 1.1 Queue filters (superadmin, `/admin/complaints`)

| # | check (done in the UI) | UI | API | result |
|---|---|---|---|---|
| 1 | no filters | 3,025 | 3,025 | PASS |
| 2 | State select → Madhya Pradesh | 1,106 | 1,106 | PASS |
| 3 | District select → Indore (enabled only after state) | 441 | 441 | PASS |
| 4 | Area select → Vijay Nagar | 124 | 124 | PASS |
| 5 | change state MP → Maharashtra: district + area cleared, Undo toast shown | 250 | 250 | PASS |
| 6 | Undo restores MP/Indore/Vijay Nagar | 124 | 124 | PASS |
| 7 | remove the "District" chip: area goes too | 1,106 | 1,106 | PASS |
| 8 | Department multi: Electricity + Water (`dept=electricity,water`) | 1,154 | 1,154 | PASS |
| 9 | Status multi: New + Acknowledged | 747 | 747 | PASS |
| 10 | Priority multi: Critical + High | 476 | 476 | PASS |
| 11–14 | SLA on_track / due_soon / due_today / breached | 507 / 67 / 62 / 863 | same | PASS ×4 |
| 15–19 | Date Today / 7 d / 30 d / This month / FY (IST from–to computed independently) | 11 / 772 / 1,959 / 1,914 / 3,025 | same | PASS ×5 |
| 20 | Date → "Custom range…" shows From/To | inputs never appear | — | **FAIL** (B3) |
| 21 | 30 d + "Resolved date" (More) | 1,034 | 1,034 | PASS |
| 22 | Language Hindi | 1,665 | 1,665 | PASS |
| 23 | Language Hindi + English | 2,206 | 2,206 | PASS |
| 24 | Source Voice call | 2,095 | 2,095 | PASS |
| 25–30 | Search: full id `SIM-SS-20260930-0001`, suffix `EGEE9X`, lower-case id, `Vijay Nagar`, `बिजली`, `"  meter  "` (trimmed) | 1 / 1 / 1 / 124 / 155 / 95 | same | PASS ×6 |
| 31 | combo: MP + Electricity + Breached + Medium | 53 | 53 | PASS |
| 32 | combo + 30 d + Hindi (6 filters) | 13 | 13 | PASS |
| 33 | remove chip "Medium" | 24 | 24 | PASS |
| 34 | browser Back restores Medium | 13 | 13 | PASS |
| 35 | browser Forward removes it again | 24 | 24 | PASS |
| 36 | Clear all → bare URL, no chips | 3,025 | 3,025 | PASS |
| 37 | 6-filter URL opened in a fresh browser after login: same chips, count, rows | 13 | 13 | PASS |
| 38 | the same URL opened while **signed out** → after login you land on it | lands on `/admin` | — | **FAIL** (B6) |
| 39 | sort header Priority (`sort=-priority`) | rows = API `-priority` | | PASS |
| 40 | sort header Age once → oldest first (`created_at`) | rows match | | PASS |
| 41 | Age twice → newest first (`-created_at`) | rows match | | PASS |
| 42 | Next → page 2: total stable, 0 overlap with page 1, "Showing 21–40 of 3,025" | 3,025 | 3,025 | PASS |
| 43 | last page 152: "Showing 3,021–3,025" | rows match | | PASS |
| 44 | empty: MP + Banking + Low + Due today: "No complaints match…" + "Clear the SLA filter?" | 0 | 0 | PASS |
| 45 | phone (390 px) sort select → priority | rows match | | PASS |

### 1.2 Overview drill-downs (superadmin, default 30 d = 31 Oct–29 Nov IST)

All six KPI values match `/stats/summary` with the same from/to (Open 1,437; New today 11; Breached 863 /
35.2 %; Median 4.5 d, P90 19.9 d; Callback 76 %; Resolution 44 %). What fails is **where the tiles lead**.

| # | entry point | the overview says | queue shows | API (what it should be) | result |
|---|---|---|---|---|---|
| 46 | KPI Open → `status=open4` | 1,437 | 1,437 | 1,437 | PASS |
| 47 | KPI New today → `range=today` | 11 | 11 | 11 | PASS |
| 48 | KPI SLA breached → `sla=breached&range=30d` | **863** | **444** | 863 (`sla=breached`) | **FAIL** (B1) |
| 49 | KPI Median time to resolve → `status=resolved&range=30d` | 1,034 resolved in period | 668 | 1,034 (`date_field=resolved`) | **FAIL** (B2) |
| 50 | KPI Callback success → `range=30d` (every complaint) | 76 % of 118 due callbacks | 1,959 | — (no callback filter) | **FAIL** (B9, dead end) |
| 51 | KPI Resolution rate → `status=resolved,closed&range=30d` | 868 | 868 | 868 | PASS |
| 52 | map tile MP → `/admin?state=23`, breadcrumb India / MP, chip | Open 516 | — | 516 | PASS |
| 53 | district tile Indore → `/admin?state=23&district=435` | Open 215 | — | 215 | PASS |
| 54 | area tile Vijay Nagar → queue | 78 | 78 | 78 | PASS (but the tile said "44 open", see U6) |
| 55 | Back ×3 undoes one drill each: district → state → India | | | | PASS |
| 56 | heat cell MP × Electricity → queue (cell total) | 161 | 161 | 161 | PASS |
| 57 | heat row header → drills the overview | `/admin?state=23` | | | PASS |
| 58 | heat column header → filters the overview by department | `/admin?dept=electricity` | | | PASS |
| 59 | Top problems #1 "Power cut 122" → `dept=electricity&q=Power cut` | **122** | **66** | 122 (`subcategory=outage`) | **FAIL** (B4) |
| 60 | Offices row #1 "National Consumer Helpline: 22 open breached" | 22 | 22 | **65** open+breached right now | **FAIL** (B10) |
| 61 | header button "Breached queue" | 863 | 444 | 863 | **FAIL** (B1) |

### 1.3 Scope, roles, Hindi, phone

| # | check | evidence | result |
|---|---|---|---|
| 62 | Ravi (officer) lands on `/admin/home` after login | 1.5 s | PASS |
| 63 | Ravi home lists exactly his open assigned complaints | matches API `assigned=me&status=open4` | PASS |
| 64 | Ravi queue = API (scoped) | 61 = 61 | PASS |
| 65 | State, District, Department shown as 🔒 pills, no State select | 3 pills | PASS |
| 66 | Ravi's Area picker offers only his areas | offers भागीरथपुरा, राजवाड़ा too (not his) | **FAIL** (B7) |
| 67–70 | URL edits `state=27`, `dept=water`, `district=436`, `area=9000372` can't widen scope | 0 rows each; API also 0 | PASS ×4 (but see B8: contradictory chips) |
| 71 | Ravi opening `/admin` (national) → redirected to My work | | PASS |
| 72 | Ravi opening an out-of-state ticket → readable 404 ("No complaint … in your area. Check the ticket number…") | | PASS |
| 73 | Ravi opening **his own assigned** `SIM-SS-20260930-0001` (Rajwada) | 404, the same message | PASS for isolation, but see B5 |
| 74 | Ravi searching an out-of-scope id → 0 + "Try a wider date range…" | | PASS |
| 75 | phone home: no horizontal scroll | 390 = 390 | PASS |
| 76 | हिंदी toggle reachable on phone | header | PASS |
| 77 | Hindi home: no UI-chrome English left | summaries, place names, "New", "Low" stay English | **FAIL** (B11) |
| 78 | phone home: tap targets ≥ 44 px | हिंदी 46×32, English 70×32, avatar 32×40 | **FAIL** (U8) |
| 79 | Hindi queue: no English chrome | Status, Priority, Search, Sort, Prev/Next, "Showing", quick views, SLA chips… | **FAIL** (B11) |
| 80 | phone queue: no horizontal scroll | | PASS |
| 81 | phone queue: tap targets ≥ 44 px | 31 targets under 44 px (checkboxes 16×16, selects 36, quick views 40, Search 28) | **FAIL** (U8) |
| 82 | Hindi detail: no English chrome | Call, Status, Note, Internal, Resolve, Follow-ups, timeline text… | **FAIL** (B11) |
| 83 | phone detail: no horizontal scroll | | PASS |
| 84–86 | phone overview: no h-scroll; filter bar 280 px; first queue card at y = 446 px | | PASS ×3 |
| 87 | MP nodal lands on `/admin/overview`, pinned to MP | | PASS |
| 88 | MP nodal URL edit `state=27` → 0 | | PASS |
| 89 | MP nodal queue = API | 242 = 242 | PASS |

### 1.4 Targeted checks

| # | check | evidence | result |
|---|---|---|---|
| 90 | filter-option counts match what you get when you pick the option | Department dropdown "Electricity 46" → 65 results (v2); SLA "Breached (444)" → 863 (v5) | **FAIL** (B2-facets) |
| 91 | every SLA option has a count | only Breached and Due soon get counts; On track / Due today are blank | **FAIL** (backend facets) |
| 92 | officer home headline = number of complaints | "33 शिकायतें आपका इंतज़ार कर रही हैं", but 28 are open and assigned (v2: 6 vs 5) | **FAIL** (B12) |
| 93 | custom range with from > to | error "Swap the dates" is shown, but the count chip keeps the old "34 complaints" and offers a Retry that can't work | **FAIL** (B13) |
| 94 | `?page=40` (beyond the end) | "3,025 complaints" + "No complaints match these filters", no pager | **FAIL** (B14) |
| 95 | an assignee can open every complaint assigned to them | Ravi: 63 assigned, 61 visible, 2 → 404 | **FAIL** (B5) |
| 96 | ⌘K / Ctrl+K full ticket id → opens the detail | 1 keystroke + Enter, 3.5 s | PASS |
| 97 | ⌘K spoken suffix "H B M Z C 9" (how the citizen hears it) | search → 0 | **FAIL** (B15) |
| 98 | officer home: tapping "देरी" filters the list | the list shows only late complaints; the URL doesn't change | PASS (U-note) |
| 99 | MP nodal "Open Madhya Pradesh queue: breached" shows all breached | 4 of 9 (v3) | **FAIL** (B1) |
| 100 | follow-up "Delivered 100 %" is true | `sms_delivery_rate: 1.0` while every SMS is `logged_not_sent` / `not_sent` | **FAIL** (B16) |

## 2. Bugs

Severity: S1 = wrong numbers or wrong owner on a primary task; S2 = a feature doesn't work; S3 = polish.

| id | sev | side | bug | repro |
|---|---|---|---|---|
| B1 | S1 | FE | **"SLA breached" tile, "Breached queue" button and the nodal "Open … queue: breached" link add `range=30d`** to a snapshot metric. The tile says 863 and the queue shows 444, so half the late complaints vanish. The worst cases are the oldest ones, which fall outside 30 d. | superadmin → `/admin` → click the SLA breached tile → the chip shows "Last 30 days" and 444 ≠ 863. API `sla=breached` = 863. |
| B2 | S1 | FE | **Queue filter counts use a 30-day window while the list is all-time.** In `client.ts` the facets call `stats()` uses `fallbackRange: "30d"` and the list doesn't. Every count in the Department/Status/Priority/SLA menus disagrees with the result. | `/admin/complaints` → open Department → "Electricity 46" (v2) → tick it → 65 complaints. |
| B3 | S2 | FE | **Custom date range can't be reached from the UI.** Picking "Custom range…" sets range, from and to all to undefined, so the select falls back to "Any time" and the From/To inputs never render. They only appear if the URL already has `from`/`to`. | `/admin/complaints` → Date → "Custom range…" → nothing changes. |
| B4 | S1 | FE | **Top problems → queue searches the label text** (`q=Power cut`) instead of `subcategory=outage`. It also replaces the department filter instead of adding to it. 122 → 66. | `/admin` → click "Power cut 122" → 66. API `department=electricity&subcategory=outage&from…` = 122. |
| B5 | S1 | BE | **An officer can be assigned complaints he can't see.** Auto-assignment picks the least-loaded officer in the office, but Ravi's scope is area-limited (Vijay Nagar, Palasia), so `SIM-SS-20260930-0001` (Rajwada, 58 d overdue, in_progress) and `SS-MP-261112-S2ME59` (Bhagirathpura) show "Ravi Kumar" to the super admin and return 404 to Ravi. The follow-up engine chases him for complaints he can't open. | superadmin `GET /api/v2/complaints/SIM-SS-20260930-0001` → assignee Ravi Kumar; as Ravi → 404. Fix: either assign only within `area_codes`, or let scope include rows where you are an active assignee. |
| B6 | S2 | FE | A deep link opened while signed out is lost: after login you land on the home page, not on the link. Reminder SMS links will break the same way. | open `/admin/complaints?state=23&sla=breached` in a private window → sign in → `/admin`. |
| B7 | S2 | FE + BE | Officer Area picker lists every area in the district (`/geo/areas` isn't scope-aware), so Ravi can pick Bhagirathpura or Rajwada and get 0 with no explanation. | Ravi → Complaints → Area select. |
| B8 | S3 | FE | A hand-edited URL outside your scope shows a chip that contradicts the lock ("State: महाराष्ट्र" next to 🔒 Madhya Pradesh; "District: District 436" with a raw code) and silently returns 0. | Ravi → `/admin/complaints?state=27`. |
| B9 | S2 | FE (+BE filter) | The "Callback success" KPI leads to the unfiltered 30 d queue: a dead end. There is no `callback=failed` filter. | click the Callback success tile. |
| B10 | S2 | BE | `/stats/offices` "open breached" is limited to complaints *created* in the period, but it's labelled as a live count. NCH 1915 shows 22 while 65 are open and breached. The same applies to map/heat "N open" tooltips (Vijay Nagar "44 open" vs 78 rows on click). | `/stats/offices?from=2026-10-31&to=2026-11-29` vs `/complaints?office_id=141&sla=breached`. |
| B11 | S2 | FE | **Hindi coverage is partial.** The home is mostly translated. The queue's filter bar, quick views, sort, pagination and SLA chip words stay English, and the detail page is mostly English. Area/district names stay Latin even though the API sends `name_hi` (विजय नगर). A Hindi officer sees `summary_en` on cards instead of the citizen's Hindi words. | Ravi, phone, हिंदी → home / Complaints / any detail. Screens `v5-ravi-*-phone-hi.png`. |
| B12 | S2 | FE | Officer home headline double-counts: it sums the Late + Due today + New buckets, and a new complaint that is also late counts twice ("33" vs 28 open). | Ravi → My work. |
| B13 | S3 | FE | from > to: the error is right, but the result count stays stale and a Retry that can't succeed is offered. The UI should block the input instead. | set From 20 Nov, To 15 Nov. |
| B14 | S3 | FE | A page past the end says "3,025 complaints" + "No complaints match" and shows no pager to get back. | `/admin/complaints?page=40`. |
| B15 | S3 | BE | Search doesn't match the spoken form of a ticket id ("H B M Z C 9", which is what the citizen hears and reads back), nor a partial like "MZC9". | `q=H B M Z C 9` → 0. |
| B16 | S2 | BE | Follow-up stats report SMS "Delivered 100 %" while every SMS is `logged_not_sent`. The office leaderboard ignores the ≥ 20 follow-ups minimum (03 §3.8): offices with 1–3 follow-ups rank at 0 %. | `/stats/followups`. |
| B17 | S3 | BE | `/stats/facets` returns SLA counts only for `breached` and `due_soon`, and no district/area counts. | `/stats/facets`. |
| B18 | S3 | FE | The SLA header can't reverse (`-sla` → `-sla`), and "Age ↓" means oldest first (the arrow reads as descending). | click SLA, then Age. |
| B19 | S3 | FE (dev) | The overview fires each stats endpoint ~4× on load (2× is expected from StrictMode in dev). Check in a prod build. | network log on `/admin`. |
| B20 | data | BE | Heat table and "worst this week" rank by rate with no minimum n, so a state with 8 complaints ranks first. The map hatches the same states as "too few". | `/admin` → 7 d → top row Tamil Nadu (v5), West Bengal with **1** complaint (v3). |

## 3. UX findings, ranked by impact

Task timings were measured with Playwright on a laptop against the dev server, so they are best-case.

| persona task | clicks | time | what goes wrong |
|---|---|---|---|
| Super admin: "which state/department is worst this week, and why?" | 2 (Date → 7 d, click the top heat cell) | 3.2 s | It lands on a state with 8 complaints (v3: West Bengal × Electricity, **1** complaint). "Why" is unanswered: no subcategory breakdown or owner on the way. |
| State nodal: "what's breached in my state, who owns it?" | 1 | 0.5 s | It shows 4 of 9 breached (B1). The owner column is there, but not grouped by officer/office. |
| Officer (Hindi, phone): "what do I do next?" | 1 tap on देरी | instant | Works, but each card repeats the call-window notice (5× on screen), titles are English, and the headline count is wrong (B12). |
| Anyone: "find SS-… from a citizen's SMS" | Ctrl+K + paste + Enter | 3.5 s | Good. The spoken form fails (B15), and there's no ⌘K entry point on phones. |

1. **Numbers that change when you click them (B1, B2, B4, B10).** This is the biggest trust killer for a control room. Every number must open a queue whose count equals the number.
2. **Wrong owner / invisible assignments (B5).** The oldest overdue complaint in Indore is "owned" by someone who can't see it.
3. **Hindi is skin-deep (B11).** The officer persona is Hindi-first, but the work screens (queue, detail) are English.
4. **Ranking by rate without a minimum n (B20).** "Worst" means noise. Use the 03 §3.2 "too few to rate" rule everywhere, or rank by open-breached count.
5. **Repeated, non-actionable notices on officer cards.** The 09:00–20:00 call-window text appears under every card at night. Show it once, at the top.
6. **Tooltips/labels mix snapshot and period numbers.** A tile says "44 open" and the click shows 78 complaints of every status. Label the period ("44 open · filed in last 30 d") and make the click apply `status=open`.
7. **Missing deep-link return after login (B6).** This matters because SMS/voice reminders deep-link to the complaint.
8. **Tap targets under 44 px on phone (31 on the queue).** Filter checkboxes are 16 px, language buttons 32 px.
9. **Filter discoverability.** Custom range is broken (B3). The language and source filters hide behind "More" with no hint. Officers get an Area list they can't use (B7).
10. **Phone queue.** Quick views overflow ("Assigned t…" is cut off), cards have no department line, and there's no ⌘K entry point.
11. **Dead ends.** The Callback KPI (B9), a page past the end (B14), and a stale count after a date error (B13).
12. **Heat cell colour = breach rate, click = all complaints.** Users expect the breached ones. Show "6 of 14 breached" in the cell's tooltip and offer both.

## 4. Target UX for the redesign

### 4.1 Principles
- **A number is a promise.** Any clickable number opens a queue whose result count equals that number, with the same definition (snapshot vs period, created vs resolved date).
- **Same model, fewer controls.** Every role sees the same filter bar; scope removes controls, it never shows a control that gives 0 by design.
- **Hindi end to end** for officer roles: chrome, statuses, place names (`name_hi`), the citizen's original words first.

### 4.2 Pages

**National overview (super admin).** Top to bottom: sticky filter bar → KPI strip → "Needs attention now" (top 5 offices by open-breached *snapshot*, each with its oldest overdue and owner) → map + heat table → trend → top problems → follow-ups → live feed.
- KPI tiles: snapshot tiles (Open, SLA breached) link **without** a date range. Period tiles link with the range and the right `date_field`.
- Heat table: rank rows by open-breached count by default, with a rate toggle that hides rows with n < 30 ("too few to rate"). Cell = rate + "6/14" small text. Click → `sla=breached` queue (secondary: "all 14").
- Trend: put open-breached on its own axis or as a small multiple. Today it flattens created/resolved to the floor.

**Region overview (state nodal).** Same layout, pinned to the state. Add a "By district officer" table: officer, open, late, oldest, not answering reminders, with a link to their queue.

**Queue.**
- Always visible: search (with a ⌘K hint), geography, Department, Status, SLA, Date, plus the result count. "More" holds Priority, Language, Source, Assigned to, Office and Date field, and shows a count badge when any are set.
- Option counts = the count you get by picking that option (same date window as the list), including every SLA option.
- Chips under the bar for every filter, locked scope shown as 🔒 chips that can't be removed. Out-of-scope URL params are dropped, with one notice: "Removed filters outside your jurisdiction: State Maharashtra."
- Saved views (03 §4): quick-view tabs + "Save view", shareable per office.
- Sort: a single control (desktop headers + phone select) with explicit labels: "Most overdue first", "Newest first", "Oldest first", "Priority".
- Pager: "Showing 21–40 of 3,025", page clamped to the last page.

**Detail.** Header (ticket, status, SLA chip, owner and *why*) → citizen card → what they said (original first for Hindi users) → follow-ups stepper → timeline. Right rail: Call citizen (disabled reason shown once), next-step primary button, note tabs.

**Officer home (phone).** Escalated banner → three buckets that are **mutually exclusive** and sum to the headline (Late > Due today > New) → one list → one primary next-step button per card + Call. The call-window notice appears once, above the list. Bucket taps update the URL (`?bucket=late`) so Back works.

### 4.3 Keyboard and search
- ⌘K / Ctrl+K anywhere, `/` focuses search, `g o` overview, `g c` complaints, `j/k` move rows, `Enter` open, `Esc` back to the list with filters kept.
- Ticket matching accepts the full id, the 6-char suffix, the spoken form with spaces, any case, and a paste with surrounding text ("Your ref SS-MP-261129-PD4JX2.").

### 4.4 Microcopy (EN / HI)

| key | English | हिंदी |
|---|---|---|
| late | Late · 3 d | देरी · 3 दिन |
| due today | Due today · 5 h left | आज तक · 5 घंटे बाकी |
| new | New | नई |
| seen | Seen | देख लिया |
| start | Start work | काम शुरू करें |
| resolved | Mark resolved | हल हो गया |
| filters | Filters (3) | फ़िल्टर (3) |
| clear | Clear all | सब हटाएँ |
| result | 1,106 complaints | 1,106 शिकायतें |
| empty | No complaints match. Remove "Due today"? | कोई शिकायत नहीं मिली। "आज तक" हटाएँ? |
| scope removed | Removed filters outside your area: State Maharashtra | आपके क्षेत्र के बाहर के फ़िल्टर हटाए गए: राज्य महाराष्ट्र |
| call window | Calls to citizens: 09:00–20:00 IST. Next: today 09:00 | नागरिकों को कॉल: 09:00–20:00 IST. अगला समय: आज 09:00 |
| not yours | This complaint isn't in your area. Check the number, or ask your office head. | यह शिकायत आपके क्षेत्र की नहीं है। नंबर जाँचें या अपने कार्यालय प्रमुख से पूछें। |
| sort | Most overdue first / Newest first / Oldest first | सबसे ज़्यादा देरी पहले / नई पहले / पुरानी पहले |
| pager | Showing 21–40 of 3,025 · Previous · Next | 3,025 में से 21–40 · पिछला · अगला |

### 4.5 Acceptance criteria (each one is a scripted check; rerun `matrix.py`, `drill.py`, `scope_ui.py`)

1. For every KPI tile, map tile, heat cell, top-problem row and offices row: clicking it gives a queue whose `result-count` equals the number shown, and equals the API with the same params.
2. For every filter option with a count, picking it gives exactly that count (Department, Status, Priority, all 4 SLA options).
3. Choosing "Custom range…" shows From/To. Setting them sets `from`/`to` in the URL. from > to is blocked inline and makes no request.
4. A signed-out deep link returns to the same URL after login.
5. Officer Area options = the officer's `area_codes` only. A URL with out-of-scope params shows the removal notice, with no contradictory chip.
6. Every complaint whose assignees include user U returns 200 on detail for U (backend test across all seeded officers).
7. Officer home headline = the number of distinct cards. The buckets are disjoint and sum to it.
8. In हिंदी mode, on home, queue and detail at 390×844, no Latin-script UI chrome remains (allowed: ticket ids, IST, SLA, OTP/UPI, proper names without `name_hi`). Place names use `name_hi`.
9. At 390×844 every interactive element is ≥ 44×44 px (checkbox hit area included), and nothing scrolls horizontally.
10. `q` matches the full id, suffix and spoken suffix, case-insensitive.
11. Heat table / "worst" lists never rank a row with n < 30 by rate. Those rows show "too few to rate".
12. `?page=N` beyond the end clamps to the last page.
13. Follow-up stats never call a `logged_not_sent` SMS "delivered".
14. Overview loads each stats endpoint once per filter change in a production build.

## 5. Evidence

Screenshots (`docs/plan/screens/ux/`): `v1-sa-overview.png`, `v1-sa-queue.png`, `v2-queue-facets-dept-open.png` (B2),
`v2-queue-page-beyond-end.png` (B14), `v5-ravi-assigned-but-404.png` (B5), `v5-ravi-url-edit-other-area.png` (B8),
`v5-ravi-home-phone-hi.png`, `v5-ravi-queue-phone-hi.png`, `v5-ravi-detail-phone-hi.png` (B11, U8),
`v5-sa-queue-phone.png`, `v5-sa-overview-phone.png`, `v5-overview-state-mp.png`, `v5-overview-district-indore.png`,
`v5-task1-overview-7d.png` / `v5-task1-queue.png` (B20), `v3-task2-nodal-breached.png` (B1, 4 of 9), `v3-cmdk-ticket.png`,
`v3-task3-officer-late-phone.png`, `v5-queue-empty.png`, `v5-mp-nodal-overview.png`.
