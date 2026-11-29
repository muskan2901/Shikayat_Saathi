# 06 — National console backend: API as built (MVP)

Status: built on branch `feat/national-console` (backend only). Everything is **simulated**: no complaint goes to a
real department, no SMS is sent, and voice calls are placed only when you configure the voice platform yourself.
All stored times are UTC; anything spoken or shown to people is IST.

Where this differs from docs 02/05, the difference is listed in [Deviations](#deviations-from-02--05).

## 1. Auth

| caller | how | notes |
|---|---|---|
| Console user | `POST /api/auth/login {email, password}` → `ss_session` cookie (HttpOnly, SameSite=Strict, server-side session: 12 h idle, 7 days absolute) | `email` may be the demo handle (`superadmin` = `superadmin@shikayat.demo`). 5 wrong passwords → locked 15 min, doubling per lock (max 24 h); 30 failures per IP in 15 min → 429. Messages say how many tries are left. |
| Legacy shared PIN | `X-Admin-Pin` | Kept while `LEGACY_PIN_ENABLED=true` (default). Maps to a built-in **super admin**. Existing `/api/complaints*` and `/api/admin/*` routes accept the cookie or the PIN. |
| Voice-agent tools | `X-Shikayat-Key` | `SHIKAYAT_VOICE_API_KEY`, or generated into `backend/data/.voice_api_key` (0600). |
| Voice platform webhook | `X-Shikayat-Webhook-Secret` | `VOICE_WEBHOOK_SECRET`, or generated into `backend/data/.voice_webhook_secret` (0600). |

Roles: `super_admin` (sees everything, including the general queue and unmapped rows), `dept_admin` (one
department, state scope), `officer` (department + district, or a list of areas).

**Scope.** Every console query, detail, write, stat and export goes through `app/authz.py`
(`scope_clause` / `load_complaint`). A complaint outside your scope returns **404**, never 403.

**Phones.** No console response contains a phone number, for any role, super admin included. Phones are stored
AES-GCM encrypted (`PHONE_ENCRYPTION_KEY`, or `backend/data/.phone_key`), plus an HMAC hash for lookup and the
last 4 digits. The API shows only `caller_phone_masked: "+91 ••••• ••210"` (legacy `phone` field: the same mask).
Exports never include phone numbers. The plaintext `phone` column is cleared for every row, old rows included.
The one exception is the citizen's own `POST /api/complaints` response, which echoes back the number the citizen
just typed.

## 2. Endpoints

### Auth
- `POST /api/auth/login`, `POST /api/auth/logout` (204), `GET /api/auth/me` → `{user_id, name, role, via, office, is_office_head, phone_masked, scopes[{department_code, level, state_code, state_name, district_code, district_name, area_codes, area_names}], locked_filters{department?, state?, district?}}`
- `PUT /api/auth/me/phone {phone}`: your own mobile, stored encrypted. Masked calls ring this phone first.

### Console v2 (cookie or PIN)
Common filters on list, export and every stats route: `state`, `district`, `area` (LGD codes, comma lists),
`department` or `dept` (comma list), `subcategory`, `status`, `priority` (comma lists),
`sla=breached|due_soon|due_24h|due_today|ok|on_track|met|missed|any`, `from`/`to` (IST dates, inclusive),
`date_field=created|resolved`, `language`, `source=web|voice`, `q`, `assigned=me` (or `assigned_to_me=true`),
`unassigned=true`, `office_id`, `routing_level`, `callback=due|delivered|failed` (complaints with a citizen-update
call, any time: delivered = outcome `connected_and_delivered`, failed = any other or no outcome). A bad value
returns 422 with a message that names the valid values.

`q` matches (case-insensitive) the ticket id, place, summary and description; it also matches the full id pasted
inside a sentence ("Your ref SS-MP-261129-PD4JX2.") and the spoken suffix with spaces ("H B M Z C 9", at least
4 single characters), as a citizen reads it back.

| method + path | what |
|---|---|
| `GET /api/v2/departments` | 7 departments with subcategories (en/hi), helplines and SLA hours |
| `GET /api/v2/geo/states`, `/geo/districts?state=`, `/geo/areas?district=` | filter-bar cascades: `{items[…], scope_limited}`. Super admin: every row, `scope_limited:false`. Scoped users: only places inside their scopes (any department), `scope_limited:true`. A state/district *above* the scope counts (an Indore area officer gets Madhya Pradesh and Indore), areas only when covered (Ravi: Vijay Nagar, Palasia and their child wards). Out-of-scope `state=`/`district=` → `items: []` |
| `GET /api/v2/offices?department=&state=&district=` | offices visible to you, with their head |
| `GET /api/v2/complaints?…&sort=-created_at\|created_at\|sla\|-priority\|-updated_at&limit=50&offset=0` | `{items, total, limit, offset}`. An item has ticket_id, ticket_id_spoken, department{code,name_en,name_hi}, subcategory{code,label_en,label_hi}, summary, state/district/area{code,name_en,name_hi}, priority, status, sla_due_at, sla_state, sla_hours_left, assignee, office, routing_level, source, language, caller_phone_masked, created_at, age_hours |
| `GET /api/v2/complaints/export.csv?…` | up to 5000 rows; no phone column |
| `GET /api/v2/complaints/{ticket_id}` | the list item fields, plus: description_original (citizen's words, often Hindi), summary_en, fields, urgency_flags, citizen_name, landmark, pincode, office, deadlines{ack_due_at, first_action_due_at, sla_due_at, sla_breached_at, acknowledged_at, first_action_at, resolved_at}, assignees[], can_call + call_disabled_reason, earlier_complaints_from_caller, transcripts[], followups[], allowed_transitions, timeline[] |
| `POST …/{ticket_id}/status {status, note, citizen_visible?}` | ALLOWED_TRANSITIONS. Invalid → 409 `"Can't move SS-… from closed to in_progress. Closed tickets can't be reopened…"`. Resolved and rejected default to citizen-visible, which triggers a citizen update (SMS log + voice update call) |
| `POST …/acknowledge {note?}`, `…/resolve {resolution_note}`, `…/escalate {reason}`, `…/priority {priority, reason}` | shortcuts |
| `POST …/notes {text, visibility: internal\|citizen}` (201) | a citizen note counts as first action and notifies the citizen |
| `POST …/assignees {user_id, role: lead\|support, reason}`, `DELETE …/assignees/{user_id}?reason=` | allowed for the office head, a dept_admin or a super admin. The target must cover the complaint, else 422 `"Arjun Singh doesn't cover SS-… (electricity, Indore)…"`. Field officers get 403 |
| `GET …/assignable-officers` | officers covering the complaint, with their open load and `can_reassign` |
| `POST /api/complaints/{ticket_id or id}/call-citizen {reason?}` | masked call, see §4 |
| `GET /api/v2/stats/summary` | KPIs per 03 §3.1: open (and 7 days ago), new_today (and the same weekday last week), sla_breached + breach_rate (and previous), median and P90 resolution hours, callback_success, resolution_rate and rejection_rate, created_in_period, sparkline |
| `GET /api/v2/stats/by?dim=state\|district\|area\|department\|status\|priority\|office\|language\|source\|subcategory\|routing_level&rank=total\|count\|rate&min_count=30&live=false` | `{dim, rank, min_count, live, items[{key, label_en, label_hi, total, open, breached_open, resolved, breach_rate, too_few_to_rate}]}`. Numbers are for complaints in the from/to window. `too_few_to_rate` = total < `min_count`. rank: `total` (default, biggest first), `count` (most `breached_open` first), `rate` (rows with ≥ min_count by breach rate, worst first, then the "too few" rows by count, never by rate). `live=true` adds `open_now` / `breached_open_now` with no date window (= queue `status=…open` / `sla=breached` without from/to), one extra query |
| `GET /api/v2/stats/matrix?rows=state\|district&rank=count\|rate\|total&min_count=30&live=false` | department × state heat table: `{rank, min_count, live, columns, rows[{key, label_en, label_hi, too_few_to_rate, cells{dept: {total, open, breached_open, breach_rate, too_few_to_rate}}, total{total, breached, open, breached_open, breach_rate}}]}`. **Default rank is `count`** (most open-breached first; it was breach rate). `rate` never ranks a row with total < min_count by rate. `live=true` adds `open_now` / `breached_open_now` to rows and cells |
| `GET /api/v2/stats/trend?days=30&dim=department` | per IST day: created, resolved, breached_open_eod (+ by_department) |
| `GET /api/v2/stats/top-subcategories?limit=10` | count, previous period, change %, `rising` badge |
| `GET /api/v2/stats/offices?rank=count\|rate&min_count=30&limit=10` | offices needing attention, see [below](#stats-offices) |
| `GET /api/v2/stats/sla` | breached / due_soon / on_track / met / missed |
| `GET /api/v2/stats/facets` | count per filter option, see [below](#stats-facets) |
| `GET /api/v2/stats/followups` | reminders by channel and status, SMS delivery and voice answer rates, response rate, median hours to respond, escalations per 100 complaints, reached_super_admin, funnel, office leaderboard, see [below](#stats-followups) |
| `POST /api/admin/followups/run` | super admin only: runs one follow-up engine pass now |

Console errors are `{"detail": "<what failed, for which ticket, what to do next>"}` with the correct status code.

<a id="stats-offices"></a>**`/stats/offices`** keeps live and period numbers apart:
```json
{"rank": "count", "min_count": 30, "live_as_of": "…", "period": {"from": "…", "to": "…"},
 "items": [{"office_id": 141, "office": "National Consumer Helpline – 1915", "level": "national",
   "department": "consumer", "district": null, "owner": {"user_id": "…", "name": "…"} | null,
   "live":   {"open": 131, "open_breached": 65, "oldest_overdue_hours": 1057.5, "median_overdue_hours": 532.1,
              "oldest_overdue": {"ticket_id": "SIM-SS-…", "overdue_hours": 1057.5, "assignee": {"user_id", "name"} | null}},
   "period": {"created": 177, "breached": 35, "breach_rate": 0.1977, "too_few_to_rate": false},
   "open_breached": 65, "oldest_overdue_hours": 1057.5, "median_overdue_hours": 532.1,
   "total": 177, "breach_rate": 0.1977, "too_few_to_rate": false}]}
```
`live.*` ignores from/to (every other filter applies): `live.open_breached` = the queue `office_id=…&sla=breached`
without a date range. `period.*` counts complaints filed in from/to. `owner` = the office head. The flat keys are
the old names (live open_breached / overdue hours, period total / breach_rate). rank=count: by live open_breached,
ties by median overdue. rank=rate: offices with `period.created ≥ min_count` by breach rate, then the rest by count.

<a id="stats-facets"></a>**`/stats/facets`** → `{department, status, priority, source, language, state, district, area: {option: count},
sla: {breached, due_soon, due_today, on_track, met, missed}, total}`. Each group is computed through the same
`where_for()` as `/complaints`, with every filter except its own (the date window and `date_field` included), so
picking an option gives exactly its count. Every status, priority, source and SLA option is present (0 when
empty); `department` lists every department for a super admin and only the user's own departments otherwise.
state/district/area list only places that have complaints in your scope (keys are LGD codes as strings; unmapped
rows have no option). `due_today` is a subset of `due_soon`.

<a id="stats-followups"></a>**`/stats/followups`** adds per channel:
```json
"sms":   {"attempts": 1536, "by_status": {"sent": 0, "delivered": 0, "not_sent": 249, "logged_not_sent": 0, "failed": 0, "simulated": 1287},
          "delivered": 0, "delivery_rate": null, "provider_configured": false,
          "status_note": "Not sent (SMS provider not configured): reminder SMS are only recorded (logged_not_sent)."},
"voice": {"attempts": 739, "by_status": {"sent": 0, "answered": 0, "not_sent": 86, "logged_not_sent": 0, "failed": 0, "simulated": 653},
          "answered": 0, "answer_rate": null, "provider_configured": false, "status_note": "Not placed (Voice reminder calls not configured): set …"}
```
The buckets don't overlap. `delivered`/`answered` = really sent by a provider and confirmed; `sent` = sent, not
confirmed; `simulated` = demo-seeder rows. `delivery_rate` = delivered / (sent + delivered), `answer_rate` likewise,
`null` when nothing was really sent; `sms_delivery_rate` / `voice_answer_rate` at the top level are the same
values. A `logged_not_sent`, `not_sent` or simulated SMS is never "delivered". `office_leaderboard` ranks only
offices with ≥ `office_leaderboard_min_followups` (20) follow-ups, worst response rate first;
`offices_too_few_to_rate` counts the rest.

### Voice tools (`X-Shikayat-Key`), paths and fields as in `docs/plan/voice-agents/*.flow.json`
Errors: `{"error": {"code", "message", "message_hi", "fields"?, "missing_fields"?}}`. `message_hi` is safe to speak.
Status codes: 401 for a bad key, 403 for a bad or used action token, 404, 409, 422 (names the field), 503 when the DB is down.
Bodies are lenient: `""`/`"null"` become null, `"23"` becomes 23, and JSON-string `fields`/`urgency_flags` are parsed.

| path | body → response |
|---|---|
| `/api/v2/voice/resolve_location` | `{spoken_text, caller_phone?, pincode?}` → `{candidates[{state{code,…}, district, area, state_code, district_code, area_code, label_hi, label_en, confidence}], needs_clarification, question_hi}`. No match → 200 with an empty list |
| `/api/v2/voice/create_complaint` | 02 §4.2 body plus `complaint_index`. **201** `{ticket_id "SS-MP-261128-7K3QX2", ticket_id_spoken "7 K 3 Q X 2", department, department_office{name, name_hi, phone, address, office_hours, level}, routing_level, priority, sla_due_at, sla_due_spoken_hi/en, next_steps_hi/en, sms_text, sms_sent:false, sms_status:"logged_not_sent", call_1930_now, spoken_hi/en, simulated}`. Same key and same body → **200** with the identical body; same key with a different body → 409 |
| `/api/v2/voice/get_complaint_status` | `{caller_phone, ticket_id?}` (full id or spoken suffix) → `{complaints[{ticket_id, ticket_id_spoken, department, department_name_hi, status, last_update_spoken, last_update_spoken_en, sla_due_at, sla_due_spoken_hi}], recent_officer_call, spoken_hi, found}`. Latest 5 open + 2 closed. Another caller's ticket gives the same empty result as "not found" |
| `/api/v2/voice/add_complaint_followup` (201) | `{ticket_id, caller_phone, text, provider_call_id?}` → `{followup_id, status, spoken_hi/en}`. Wrong phone → 404 "No complaint with that number for this phone."; closed or rejected → 409. Opens a `citizen_called_again` follow-up |
| `/api/v2/voice/officer-ack` | `{ticket_id, officer_id, followup_attempt_id, action_token, provider_call_id, action, note?, remind_after_minutes?}`. Actions: `acknowledge`, `in_progress`, `resolved` (status → resolved, then the citizen update call asks the citizen to confirm), `need_help` (internal note + head SMS + snooze 2 h), `remind_later` (snooze), `not_my_area` (drops the officer, back to the head). → `{ok, new_status, message_hi, message_en}` |
| `/api/v2/voice/bridge-outcome` | `{call_bridge_id, action_token, provider_call_id, outcome: officer_busy\|officer_declined\|wrong_officer\|connected, callback_after_minutes?, note?}` → `{ok, status, retry_at_spoken_hi, message_hi}` |
| `/api/v2/voice/citizen-response` | `{notification_id, ticket_id, action_token, provider_call_id, response: resolved\|not_resolved\|wants_officer_call\|wrong_person, note?}`. `not_resolved` on a resolved ticket **reopens** it (in_progress + `reopened` follow-up) → `{ok, new_status, message_hi}` |
| `/api/v2/voice/connect_officer` | `{call_bridge_id, caller_phone, provider_call_id}` → `{status: requested\|message_taken, call_bridge_id, eta_spoken_hi}`. Starts an officer-first bridge when possible; otherwise records the message and reminds the officer |

Action tokens are single-use, valid 2 h (48 h for citizen updates), and bound to one purpose, object, complaint and
officer. Only their SHA-256 is stored. A replayed token gets 403 with `message_hi` "Yeh link purana ho gaya hai, kripya console par update karein."

### Webhook
`POST /api/v2/webhooks/voice/call-events` (header `X-Shikayat-Webhook-Secret`) → **202**
`{accepted, duplicate, call_id, kind, attached_complaints}`. It is idempotent on `(call_id, event)`.
Routing uses `custom_args_values`: `call_bridge_id` updates the bridge status and duration, `followup_attempt_id`
sets the attempt outcome, `notification_id` sets the citizen-update outcome, and anything else is inbound and is
attached to every complaint with that `provider_call_id`. A complaint created after the webhook picks up the call
record when it is created.
Before storage: `citizen_number` and `action_token` are removed everywhere (including JSON-string
`custom_args_values` and `tool_call_logs`), phone fields are replaced by hashes, and every string is redacted
(OTP/PIN/CVV, 13–19-digit cards, Aadhaar, and any copy of the citizen number).
401 for a bad secret, 400 for invalid JSON, 422 when there is no `call_id`.

## 3. Routing, SLA, assignment, follow-ups

- **Routing**: office at area → district → state → national level for the department, else `general_queue`.
  `general` always goes to the general queue (super admin only). Unresolved geography is "Unmapped" (super admin only).
- **Demo offices**: municipal, electricity and cyber_fraud per district (27 districts), water in 13 districts, a
  state fallback for each of those four (11 states), and national offices for cyber_fraud (I4C 1930), banking
  (RBI CMS 14448) and consumer (NCH 1915). 141 offices in total.
- **Deadlines**: resolve-by = subcategory SLA (doc 04) → office policy → department default, capped for critical
  (12 h). Ack and first-action limits by priority: critical 1 h / 4 h, high 2 h / 12 h, medium 8 h / 48 h,
  low 24 h / 72 h.
- **Assignment on create**: only officers whose scope covers the complaint are candidates (an officer limited to
  some areas is never picked for another area of his office). An area-mapped officer, else the least-loaded
  covering officer in the office (ties by name), else the office head if he covers it, else unassigned (the
  `unassigned` follow-up). A critical complaint also adds the head as support. Every assignment is a timeline
  entry with its reason ("Auto-assigned: Vijay Nagar area officer, lowest open load (0)").
- **Scope repair** (`routing.repair_out_of_scope_assignments`, run by `backfill()` on every startup seed and by
  `python -m app.seed`): removes any active assignment whose officer can't open the complaint (timeline:
  "Removed: Ravi Kumar doesn't cover this complaint's area… (scope repair)") and re-runs auto-assignment.
  Idempotent; it logs how many rows changed. On the 3,025-row dev DB it removed 62 (Pooja 60, Ravi 2) and
  re-assigned all 62.
- **Follow-up engine**: an asyncio task in the app lifespan (`FOLLOWUP_SCHEDULER_ENABLED`,
  `FOLLOWUP_INTERVAL_SECONDS`=60), plus `POST /api/admin/followups/run`. Each pass marks SLA breaches and opens one
  task per complaint for the most severe trigger (resolve_overdue > first_action_overdue > ack_overdue >
  no_update(72 h)), plus `unassigned`. `citizen_called_again` and `reopened` are opened by the events themselves.
  The ladder is: assignee SMS → assignee voice reminder → office head SMS + voice → state dept_admin SMS →
  super-admin console flag (exhausted). Before each step the engine re-checks the condition. An assignee who
  doesn't cover the complaint is never reminded: the rung goes to the in-scope assignees only, and if none is
  left the attempt is `not_sent` "Not sent to Ravi Kumar, who doesn't cover SS-…'s area…" and the ladder moves on. Any officer action
  (status change, citizen note, assignment) closes the tasks whose condition no longer holds. Voice steps wait for
  08:00 IST during 21:00–08:00, except for critical complaints.
- **Notifier**: SMS goes through `LogSmsSender`: status `logged_not_sent`, the text is kept in
  `notification_outbox`, and nothing is sent. Voice goes through the voice platform `POST {VOICE_API_BASE}/calling/outbound/individual`
  (`X-API-KEY`). If any setting is missing, the row is `not_sent` with
  `"Voice calling not configured: set VOICE_API_BASE, VOICE_API_KEY, VOICE_FROM_NUMBER, VOICE_…_AGENT_ID in backend/.env and restart. Nothing was dialled."`.
  A voice platform error is `failed` with the reason. A missing phone is `not_sent` "no phone number on file for officer X".
  Every attempt appears on the complaint timeline.

## 4. Masked calling

`POST /api/complaints/{ticket_id|id}/call-citizen`. The checks, in order:
1. The complaint is in your scope (404).
2. You signed in with your own account (the PIN gets 403) and you are an active assignee or the office head (403).
3. The complaint was not closed more than 7 days ago (409).
4. The time is 09:00–20:00 IST (422).
5. The complaint is not seeded demo data (422).
6. The citizen has a phone (422) and you have a phone (422 "Add your mobile number…").
7. You have no active bridge in the last hour (409 "You already have a call in progress (started 14:05 IST)").
8. Fewer than 3 bridges per complaint and 30 per officer per IST day (429).

On success it creates a `call_bridge` and makes an outbound voice call to the officer with the Officer Connect agent
and `custom_args_values {call_bridge_id, ticket_id, ticket_id_spoken, complaint_brief_hi, citizen_name,
citizen_number, action_token}`. The citizen number goes only to the voice platform. It never appears in our responses, logs or
the outbox payload. Responses:
- 202 `{call_bridge_id, status: "dialing_officer", message}` when the voice platform accepted the call.
- 503 `{status: "not_sent", detail: "Couldn't place the call for SS-…: Voice calling not configured: set …"}`.
- 502 when the voice platform failed.

The bridge is also shown on the timeline.

Outbound custom_args sent to the voice platform:
- Officer Follow-up: `{ticket_id, ticket_id_spoken, complaint_summary, area_name, overdue_text, officer_id, followup_attempt_id, action_token}`.
- Citizen Update: `{ticket_id, ticket_id_spoken, department_name_hi, status_spoken, last_update_spoken, next_step, notification_id, action_token, citizen_language}`.

## 5. Environment variables (all optional)

| var | default | |
|---|---|---|
| `LEGACY_PIN_ENABLED` | true | keep `X-Admin-Pin` working |
| `SEED_ON_STARTUP` / `SEED_DEMO_COMPLAINTS` | true / true | geography, offices, demo accounts, 14 samples, plus 300 simulated complaints |
| `DEMO_ACCOUNTS_FILE` | `backend/data/.demo_accounts` | generated passwords (0600) |
| `DEMO_OFFICER_PHONE` | unset | your own mobile, set on all named demo officers so test calls ring you |
| `PHONE_ENCRYPTION_KEY` / `PHONE_KEY_FILE` | generated `backend/data/.phone_key` | urlsafe base64 of 32 bytes. **Losing it makes stored phones unreadable** |
| `SHIKAYAT_VOICE_API_KEY` / `VOICE_API_KEY_FILE` | generated | `X-Shikayat-Key` |
| `VOICE_WEBHOOK_SECRET` / `VOICE_WEBHOOK_SECRET_FILE` | generated | `X-Shikayat-Webhook-Secret` |
| `VOICE_API_BASE` | unset (empty) | The voice platform's REST API base URL; empty = outbound calls and call sync stay off |
| `VOICE_API_KEY`, `VOICE_FROM_NUMBER`, `VOICE_OFFICER_CONNECT_AGENT_ID`, `VOICE_OFFICER_FOLLOWUP_AGENT_ID`, `VOICE_CITIZEN_UPDATE_AGENT_ID` | unset | unset = calls are recorded as `not_sent` with the reason |
| `VOICE_AGENT_BUILDER_MCP_URL` | unset | agent-builder MCP endpoint, used only by `docs/plan/voice-agents/repoint_tools.py` |
| `PUBLIC_API_BASE` | unset | if set, sent to the voice platform as `callback_url` (`…/api/v2/webhooks/voice/call-events`) |
| `FOLLOWUP_SCHEDULER_ENABLED`, `FOLLOWUP_INTERVAL_SECONDS`, `FOLLOWUP_STALE_HOURS`, `FOLLOWUP_BATCH_LIMIT` | true, 60, 72, 500 | |
| `CALL_WINDOW_START_HOUR_IST`, `CALL_WINDOW_END_HOUR_IST`, `CALLS_PER_COMPLAINT_PER_DAY`, `CALLS_PER_OFFICER_PER_DAY` | 9, 20, 3, 30 | |
| `SESSION_COOKIE_SECURE`, `SESSION_IDLE_HOURS`, `SESSION_ABSOLUTE_DAYS`, `LOGIN_MAX_FAILURES`, `LOGIN_LOCK_MINUTES` | false, 12, 7, 5, 15 | set `SESSION_COOKIE_SECURE=true` behind HTTPS |

## 6. Demo accounts and secrets

```
cd backend
uv run python -m app.demo_accounts   # emails + generated passwords
uv run python -m app.voice_keys      # X-Shikayat-Key and X-Shikayat-Webhook-Secret
uv run python -m app.admin_pin       # legacy PIN
```
Accounts:
- `superadmin`
- `mp.electricity.admin` (dept_admin, electricity, MP)
- `mh.municipal.admin` (dept_admin, municipal, Maharashtra)
- `indore.electricity.head` (office head)
- `indore.electricity.ravi` (Vijay Nagar + Palasia areas)
- `indore.electricity.sita` (Indore district)
- `indore.municipal.head`
- `indore.municipal.imran`
- `indore.water.head`
- `indore.water.pooja` (Bhagirathpura)
- `bhopal.electricity.officer`
- `pune.municipal.officer`
- `lucknow.water.officer`

All are `@shikayat.demo`. Every other district office has a placeholder head with no password (it can't sign in),
so auto-assignment works everywhere.

## 7. Deviations from 02 / 05

- Voice auth header is `X-Shikayat-Key`, as in the flow JSONs (02 said `X-Api-Key`). There is one shared key, not
  an `api_client` table: no per-client allowed_tools, IP allow-list or rate limit (no 403 "tool not allowed" and no 429).
- `idempotency_key` is derived as `"{provider_call_id}:{complaint_index}"` when absent (05 §9). The key is globally
  unique, not per api_client.
- `provider_call_id` on complaint is **not unique**: one inbound call can file several complaints (multi-complaint flow).
- Unknown or inconsistent geo codes on `create_complaint` do **not** 422. They are dropped, geography is resolved
  best-effort from `location_text`, and the complaint routes to state/national/general (05 §9).
- `ticket_id_spoken` is spaced for TTS (`"7 K 3 Q X 2"`); 02 said `"7K3 QX2"`. Web and conversation tickets keep the
  legacy `SIM-SS-YYYYMMDD-NNNN` format so existing clients and tests work. Voice and demo-voice tickets use
  `SS-<ISO>-YYMMDD-<6>`.
- `sms_sent` is `false` with `sms_status: "logged_not_sent"`: there is no SMS provider, so we never claim "queued".
- officer-ack `resolved` moves the complaint straight to `resolved`. The Citizen Update call then asks the citizen,
  and `not_resolved` reopens it. There is no separate `resolved_pending_citizen_confirm` status.
- The legacy `category` column is kept (4 values) for the web chat. The new departments map to it as
  water → municipal, banking → consumer, general → municipal. `department_code` is the source of truth.
- List pagination is `limit/offset` + `total`, not keyset `cursor`.
- Optimistic locking (`If-Match` → 412) is not implemented.
- District LGD codes are illustrative (Indore = 435 as in 02). State codes are the real LGD codes. Area codes are
  minted locally (≥ 9,000,000).

## 8. Skipped in this MVP (next steps)

- Alembic + Postgres, RLS, the rollup table and read replica. Today it is SQLite, with additive columns through
  `db._ADDED_COLUMNS`, and stats are computed live.
- OTP login, CSRF token, impersonation, audit_log table, admin CRUD for departments/offices/users/api-clients,
  password change and reset.
- Office transfer (`/transfer`), `assignment_rule` table (round-robin and fixed pools), the escalation table and
  approval flow (the existing letter draft endpoint still works), `followup_rule` overrides per department or office.
- The outbox dispatcher with retries and backoff, citizen DND preferences, per-phone daily caps, and collapsing
  updates. Today a send is attempted once, inline, and recorded.
- Real SMS / WhatsApp providers and DLT templates. SMS is log-only.
- Recording copy to our bucket and signed-URL playback: `recording_url` is stored but not exposed, only
  `recording_available`.
- Full LGD import, pincode table, Devanagari↔Latin transliteration and fuzzy matching. resolve_location matches
  whole-word aliases in both scripts.
- Live call feed (SSE), saved views, per-state call windows, business-hours SLAs, the `waiting_on_citizen` pause,
  inbound `client_analysis.pending_problems` → `pending_intake` callbacks.
- Per-key voice-tool rate limiting.

## 9. Try it

```bash
cd backend
PW=$(uv run python -c "import json;print(json.load(open('data/.demo_accounts'))['indore.electricity.ravi@shikayat.demo'])")
KEY=$(cat data/.voice_api_key); HOOK=$(cat data/.voice_webhook_secret)

# sign in (cookie jar) and list my queue
curl -c jar -X POST localhost:8000/api/auth/login -H 'Content-Type: application/json' \
  -d "{\"email\":\"indore.electricity.ravi\",\"password\":\"$PW\"}"
curl -b jar 'localhost:8000/api/v2/complaints?sla=breached&sort=sla'
curl -b jar 'localhost:8000/api/v2/stats/summary'

# a voice complaint, exactly as the voice-agent tool sends it
curl -X POST localhost:8000/api/v2/voice/create_complaint -H "X-Shikayat-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"department":"electricity","subcategory":"outage","description":"teen din se light nahi hai","summary_en":"No power for 3 days","language":"hi","caller_phone":"+919000000123","state_code":23,"district_code":435,"area_code":9000371,"location_text":"Vijay Nagar, scheme 54","fields":{"duration":"3 days"},"urgency_flags":[],"provider_call_id":"c_demo_1","complaint_index":1}'

# status by phone, then the post-call webhook
curl -X POST localhost:8000/api/v2/voice/get_complaint_status -H "X-Shikayat-Key: $KEY" -H 'Content-Type: application/json' -d '{"caller_phone":"+919000000123"}'
curl -X POST localhost:8000/api/v2/webhooks/voice/call-events -H "X-Shikayat-Webhook-Secret: $HOOK" -H 'Content-Type: application/json' \
  -d '{"call_id":"c_demo_1","status":"completed","call_duration":95,"transcript":"OTP 123456 bataya","custom_args_values":{"citizen_number":"+919000000123"}}'

# super admin: run the follow-up engine once
curl -X POST localhost:8000/api/admin/followups/run -H "X-Admin-Pin: $(uv run python -m app.admin_pin 2>/dev/null)"
```

Tests: `cd backend && uv run pytest -o addopts="" -q`. There are 588 tests: the 510 existing ones, the national
console tests in `tests/test_national_*.py`, and `tests/test_ux_review_backend.py` (07-ux-review fixes: the
"every assignee can open every complaint assigned to them" invariant over a seeded world, facet count == list
total for every option, live office counts, follow-up delivery buckets, min_count rankings, scoped geo pickers,
spoken-id search, callback filter). They cover scope isolation (list, detail, writes, stats, export), phones in console
responses, voice tools, the webhook, assignment, the follow-up engine, masked calling and the voice platform client paths.
All voice platform HTTP is mocked.
