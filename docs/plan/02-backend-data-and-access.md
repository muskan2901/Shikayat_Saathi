# 02 — Backend: data model, routing, access, voice tools

Status: design only. Nothing here is built yet. All stored times are UTC; everything shown to a citizen or officer is IST.

What exists today (read from `backend/app`): `Complaint` (free-text `location`, `ward`, plain `phone`, `category` enum with 4 values, `ticket_id` `SIM-SS-YYYYMMDD-NNNN`), `StatusEvent`, `PriorityEvent`, `AdminAuthFailure` (PIN lockout), `Conversation` + `ConversationMessage` (web chat, already redacted by `engine/safety.redact_sensitive`). Schema changes are applied by `db._ADDED_COLUMNS` on SQLite. Auth is one shared `X-Admin-Pin`. This design keeps all of that working and adds to it.

---

## 1. Data model

Conventions: `id BIGINT` primary key (UUIDs only where an id is exposed outside); `created_at`/`updated_at timestamptz`; enums are `TEXT` + `CHECK` (easy to extend without a migration).

### 1.1 Geography (LGD)

| table | columns | notes |
|---|---|---|
| `state` | `lgd_code INT PK`, `name_en`, `name_hi`, `iso_code` ("MP"), `active` | 36 rows |
| `district` | `lgd_code INT PK`, `state_code FK`, `name_en`, `name_hi`, `aliases TEXT[]` | ~780 rows |
| `area` | `lgd_code INT PK`, `district_code FK`, `state_code FK` (denormalised for scope filters), `kind` (`ward`,`ulb`,`block`,`gram_panchayat`), `parent_area_code FK NULL` (ward → ULB, GP → block), `name_en`, `name_hi`, `aliases TEXT[]`, `pincodes TEXT[]` | ~300k rows; GIN index on `aliases`, trigram index on `name_en`/`name_hi` for `resolve_location` |
| `pincode_map` | `pincode`, `district_code`, `area_code NULL` | many-to-many; India Post directory |

LGD codes are the stable ids everywhere. Wards are not in LGD for every city; where missing we mint codes ≥ 9,000,000 and keep a `source` column (`lgd`|`local`).

### 1.2 Department and Office

`department`: `code TEXT PK` (`municipal`, `electricity`, `water`, `cyber_fraud`, `banking`, `consumer`, `general`), `name_en`, `name_hi`, `subcategories JSONB` (code → labels + required `fields` schema), `default_sla_hours INT`, `helpline` ("1930", "1915"), `active`.

`office` — one row per department × jurisdiction:

| column | notes |
|---|---|
| `id`, `department_code FK` | |
| `level` | `national` \| `state` \| `district` \| `area` |
| `state_code`, `district_code`, `area_code` | NULL above the office's level; `CHECK` that the right ones are set for `level` |
| `name_en`, `name_hi`, `phone`, `email`, `address_en`, `address_hi`, `office_hours` | read out and sent by SMS |
| `sla_policy JSONB` | `{"default_hours":72,"by_subcategory":{"hazard":4,"outage":24},"by_priority":{"critical":4},"escalate_to_office_id":123}` |
| `head_user_id FK NULL`, `nodal_user_id FK NULL` | office head; district/state offices also name a nodal officer — the follow-up ladder (§5.2) |
| `next_steps_en`, `next_steps_hi` | template text, e.g. "Visit Zone 5 office with your bill" |
| `active` | |

Unique index: `(department_code, level, state_code, district_code, area_code)` with `NULLS NOT DISTINCT` (PG15), so a jurisdiction has one office per department.

### 1.3 Users, sessions, API clients

`app_user`: `id UUID`, `email UNIQUE`, `phone_enc` + `phone_hash` (officer's own mobile, for OTP, reminders, follow-up calls and the masked-call bridge), `whatsapp_opt_in`, `quiet_hours` (default `21:00–08:00` IST; critical items may override), `on_leave_until NULL`, `name`, `designation`, `role` (`super_admin` \| `dept_admin` \| `officer`), `password_hash` (argon2id), `otp_required BOOL`, `status` (`active`,`locked`,`disabled`), `failed_logins`, `locked_until`, `last_login_at`, `must_change_password`.

`office_id FK NULL` (an officer's home office; office head = `office.head_user_id`). `user_scope` (a user can hold several): `user_id FK`, `department_code FK NULL` (NULL only for super_admin), `level` (`national`,`state`,`district`,`area`), `state_code`, `district_code`, `area_code`. A `dept_admin` is a scope holder who may also manage officer accounts inside the same scope.

`auth_session`: `id` (random 256-bit, stored as SHA-256), `user_id`, `created_at`, `expires_at` (12 h idle, 7 days absolute), `ip`, `user_agent`, `impersonator_user_id NULL`, `revoked_at`.

`api_client`: `id`, `name` ("voice-prod-in"), `key_prefix` (first 8 chars, shown in UI), `key_hash` (SHA-256), `allowed_tools TEXT[]`, `allowed_ips CIDR[] NULL`, `rate_limit_per_min`, `active`, `last_used_at`, `rotated_from_id`. The voice platform sends no HMAC signature, so each client also has a shared secret for the post-call webhook header (`webhook_secret_hash`). For outbound calls we hold the voice platform's own `X-API-KEY` and the agent ids (Officer Connect, Officer Follow-up, Citizen Update) in a secret store, not in this table.

### 1.4 Complaint (extended, additive)

Existing columns stay. New columns (all nullable or defaulted, so old rows and the web chat keep working):

| column | notes |
|---|---|
| `department_code FK` | backfilled from `category` (same codes for the 4 existing ones) |
| `state_code`, `district_code`, `area_code`, `pincode` | FKs to LGD tables; NULL on legacy rows until backfilled |
| `location_text` | what the citizen said; legacy `location` copied here |
| `office_id FK`, `routing_level` (`area`,`district`,`state`,`national`,`general_queue`) | result of §2 |
| `primary_assignee_id FK NULL` | denormalised lead officer for fast "assigned to me" lists; the full set is in `complaint_assignee` |
| `landmark_text`, `ack_due_at`, `first_action_due_at`, `last_officer_update_at` | for the officer follow-up engine (§5.2) |
| `sla_due_at`, `sla_breached_at`, `sla_paused_seconds` | §5 |
| `source` | `web` (default) \| `voice` \| `admin` |
| `provider_call_id UNIQUE NULL`, `idempotency_key`, `api_client_id` | `UNIQUE(api_client_id, idempotency_key)` |
| `caller_phone_enc` (AES-GCM ciphertext), `caller_phone_hash` (HMAC-SHA256 with a server pepper), `caller_phone_last4` | §6; replaces `phone` |
| `citizen_name_enc` | name is PII; `citizen_name` becomes nullable (voice callers may not give one) |
| `summary_en`, `fields JSONB`, `urgency_flags TEXT[]`, `incident_at` (exists) | |

Ticket id: new tickets use `SS-<STATE ISO>-YYMMDD-<6 base32>` (e.g. `SS-MP-261128-7K3QX2`), random suffix, unique index — no "max of today's prefix" scan, which becomes a hotspot and a race at national volume. Legacy `SIM-SS-…` ids stay valid. For voice, the spoken form is the last 6 characters grouped "7K3 QX2".

Indexes (Postgres):
- `(department_code, state_code, district_code, status, created_at DESC)` — the main officer list.
- `(office_id, status)`; `complaint_assignee(user_id, active)`.
- partial `(sla_due_at) WHERE status NOT IN ('resolved','rejected','closed')` — SLA sweeper.
- `(caller_phone_hash, created_at DESC)` — status by phone.
- `pg_trgm` GIN on `ticket_id`, `location_text`; full-text on `summary_en`.

### 1.5 History and work tables

- `status_event` (exists): add `actor_user_id FK NULL`, `actor_kind` (`user`,`citizen`,`system`,`api_client`), `citizen_visible BOOL`. `changed_by` stays as the display string.
- `priority_event` (exists): add `actor_user_id`.
- `note`: `complaint_id`, `author_user_id`, `visibility` (`internal` \| `citizen`), `text`, `text_hi NULL`, `notified_at NULL`. Citizen notes enqueue a notification; internal notes never leave the console.
- `complaint_assignee` (current state, one complaint → one or more officers): `complaint_id`, `user_id`, `role` (`lead` \| `support`), `active`, `assigned_at`, `assigned_by_kind` (`rule`,`user`). Unique `(complaint_id, user_id)`; partial unique `(complaint_id) WHERE role='lead' AND active` = exactly one lead.
- `assignment_event` (history): `complaint_id`, `user_id`, `action` (`added`,`removed`,`lead_changed`,`office_transfer`), `to_office_id`, `rule_id NULL`, `reason`, `actor_user_id`, `created_at`. Office transfer re-runs routing and auto-assignment in the new office.
- `assignment_rule`: `office_id`, `subcategory NULL`, `area_code NULL` (rule matches the most specific one), `strategy` (`fixed` \| `round_robin` \| `least_loaded`), `pool_user_ids UUID[]`, `support_user_ids UUID[]` (always added as support), `priority_min NULL`, `rr_cursor INT`, `active`. See §2.1.
- `escalation`: `complaint_id`, `level` (1,2,3), `trigger` (`sla_breach`,`citizen_request`,`officer`), `target_office_id`, `draft_subject`, `draft_body` (from `services/escalation.build_draft`, now stored), `status` (`draft`,`approved`,`sent`,`cancelled`), `approved_by`, `sent_at`. Still a draft until a human approves it.
- `citizen_followup` (citizen adds info): `complaint_id`, `source` (`voice`,`web`), `provider_call_id`, `text` (redacted), `created_at`.
- `call_record`: `provider_call_id UNIQUE`, `complaint_id NULL` (attached once known), `direction` (`inbound`,`outbound`), `from_hash`, `started_at`, `duration_s`, `transcript_redacted JSONB`, `recording_object_key` (our bucket, not the voice platform's URL), `extracted JSONB`, `raw_webhook_redacted JSONB`, `received_at`, `purge_after`.
- `notification_outbox`: §5.
- `audit_log` (append-only, no UPDATE/DELETE grant): `id`, `at`, `actor_user_id`, `impersonator_user_id`, `api_client_id`, `action` ("complaint.view", "complaint.status", "recording.play", "user.create", "export"), `entity_type`, `entity_id`, `scope_snapshot JSONB`, `ip`, `request_id`, `details JSONB` (no PII). Monthly partitions.

### 1.6 Migration of existing tables (additive)

1. Move to Alembic; revision 0001 = today's schema exactly (stamped on existing SQLite DBs). `_ADDED_COLUMNS` is frozen and later removed.
2. 0002 adds the tables and nullable columns above. Nothing is renamed or dropped.
3. Backfill script (idempotent, by `seed_key` / id): `department_code = category`; `location_text = location`; geo codes from a small alias table for the seed cities (Indore → MP / Indore district / Vijay Nagar ward); `caller_phone_*` from `phone`; `source='web'`. Rows that don't resolve keep NULL geo and are visible only to super admin under "Unmapped".
4. Old municipal `water_supply` complaints stay `municipal` (no silent reclassification); new ones route to `water`.
5. `phone` and `location` are dropped only in a later release, after every reader uses the new columns.
6. The 4-value `Category` enum keeps working for the web chat; `department_code` is the source of truth.

## 2. Routing: department + geography → office

`resolve_office(department, state, district, area)` walks up and takes the first active office:

1. office at `area` level for that area (then the area's parent ULB/block)
2. office at `district` level
3. office at `state` level
4. `national` office for that department (cyber_fraud → I4C/1930, banking → RBI CMS, consumer → NCH 1915)
5. none → `department_code` kept, `office_id = NULL`, `routing_level = 'general_queue'`; super admin triages

`general` always goes to the general queue.

### 2.1 Auto-assignment (runs in the same transaction as create / transfer)

1. Pick the most specific active `assignment_rule` for the office: `subcategory + area` > `subcategory` > `area` > office default.
2. Lead: `fixed` → first available user in the pool; `round_robin` → next after `rr_cursor` (`UPDATE … RETURNING` so two workers don't pick the same); `least_loaded` → fewest active lead assignments (open complaints), ties by oldest last assignment. Skip disabled officers and those `on_leave_until > now`.
3. Add `support_user_ids` as support assignees; critical priority also adds the office head.
4. No rule or empty pool → office head as lead; no head → complaint sits in the office queue and the follow-up engine treats "unassigned" as a trigger (§5.2).
5. Manual: `POST …/assignees {user_id, role}` / `DELETE …/assignees/{user_id}` / `POST …/lead {user_id}` — target must be in the complaint's office or a scope that covers it, else 422 `"Ravi Kumar works in Dewas district and can't be assigned SS-MP-…, which is in Indore."` Every change → `assignment_event` + timeline. Each step is one indexed lookup; the whole office table (tens of thousands of rows) is cached in memory per process and refreshed on any office edit. `routing_level` is stored so dashboards can show "how many fell through to state level" per district — that is the to-do list for onboarding offices.

## 3. Authorization

**One scope filter.** Every complaint query goes through `scoped(query, principal)` in `app/authz.py`; routers never build their own `WHERE`. A principal = user + list of scopes. The filter is `OR` over scopes of:
`department_code = :dept AND state_code = :s [AND district_code = :d [AND area_code = :a]]`.
Super admin = no filter. Area scope also matches the area's child wards. Detail and write endpoints load through the same function, so an out-of-scope id returns **404** (not 403 — don't leak that it exists). The general queue and unmapped rows are super-admin only.

Defence in depth: Postgres Row Level Security on `complaint` and child tables, keyed on `SET LOCAL app.user_scopes = '<json>'` per transaction. A forgotten filter then returns zero rows instead of another district's data. A test asserts every route that touches `complaint` uses `scoped`.

**What an officer sees.** Assigned officers (and anyone else in scope) see citizen name, exact location and landmark, the problem, fields, transcript and recording — **never the citizen's phone number**. No API returns it to any console user, super admin included: responses carry only `caller_phone_last4` and a `can_call: true` flag. The decryption key for `caller_phone_enc` is granted only to the dialer/notification worker's service identity (separate KMS key, separate DB role that is the only one with `SELECT` on the ciphertext columns); the web API's DB role cannot read them. Exports never include phone.

**Login.** `POST /api/auth/login {email, password}` → if `otp_required`, returns `{otp_challenge_id}` and sends a 6-digit SMS OTP (5 min, 3 tries); `POST /api/auth/otp`. Success sets an `HttpOnly; Secure; SameSite=Strict` session cookie (server-side session, so logout and "disable officer" take effect at once — preferred over JWT) plus a CSRF token. Lockout: 5 wrong passwords → 15 min lock, doubles each time, per account and per IP (reuses the `AdminAuthFailure` idea, now keyed by user). Super admins must use OTP. Passwords: argon2id, min 10 chars, breached-password check. Error text example: `"That email and password don't match. 3 tries left before the account is locked for 15 minutes."`

**Impersonation.** `POST /api/admin/impersonate {user_id, reason}` (super admin only) creates a session with `impersonator_user_id`, 30 min max, read-only by default; a banner shows in the UI; every audit row carries both ids. Writes during impersonation need `allow_write: true` and are flagged.

**Replacing the PIN.** Phase 1 keeps `X-Admin-Pin` behind a flag (`LEGACY_PIN_ENABLED`, default on for the demo) mapped to a built-in super admin; phase 2 turns it off.

## 4. API surface

### 4.1 Officer / admin (session cookie)

- `GET /api/v2/complaints?state=23&district=…&area=…&department=electricity&status=new,in_progress&priority=critical&sla=breached|due_24h|ok&from=2026-11-01&to=2026-11-28&q=…&assigned=me&cursor=…&limit=50` — keyset pagination on `(created_at, id)`; dates are IST days.
- `GET /api/v2/complaints/{ticket_id}` (detail, timeline = status + notes + assignments + calls).
- `POST …/{ticket_id}/acknowledge | /assignees | /transfer {office_id, reason} | /status {status, note, citizen_visible} | /notes {text, visibility} | /resolve {resolution_note} | /escalate {reason}`. Transitions use today's `ALLOWED_TRANSITIONS`; invalid → 409 `"Can't move SS-MP-261128-7K3QX2 from closed to in_progress: closed tickets can't be reopened. Create a follow-up instead."` Optimistic lock: `If-Match: <updated_at>` → 412 if someone else changed it.
- `POST /api/complaints/{id}/call-citizen` — masked call, §5.3.
- `GET …/{ticket_id}/recording` → 302 to a 10-minute signed URL; audited.
- `GET /api/v2/stats/summary`, `/stats/by?dim=state|district|area|department|status|office`, `/stats/trend?days=30&dim=department`, `/stats/sla` — all pass through the scope filter, read from rollups (§7).
- Admin: CRUD `/api/v2/departments`, `/offices`, `/users` (+ scopes, reset password, disable), `/api-clients` (create returns the key once), `/audit-log?actor=&entity=`.

### 4.2 Voice tools (header `X-Api-Key`)

The inbound agent is a multi-node flow on the voice platform: a router node, then one node per department. Every department node has the same four API tools: `resolve_location`, `create_complaint`, `get_complaint_status` and `add_complaint_followup`. In the tool body, `caller_phone` is filled from `{{call_data.from_number}}` and `provider_call_id` from `{{call_data.id}}`. The agent never asks the caller for these, so we can trust them to identify the caller (they arrive with our API key).

Shared rules: JSON errors `{"error":{"code":"…","message":"…","message_hi":"…"}}`; `message_hi` is safe for the agent to speak. 401 bad key, 403 tool not allowed for this key, 422 validation (names the field), 429 rate-limited (with `Retry-After`), 503 DB down ("Please try again in a minute"). Target p95 < 300 ms; the agent has a caller waiting.

**resolve_location**
```json
POST /api/v2/voice/resolve_location
{"spoken_text": "Indore mein Vijay Nagar, scheme 54 ke paas", "caller_phone": "+919000000001"}
200 {"candidates": [
  {"state":{"code":23,"name_en":"Madhya Pradesh"},"district":{"code":435,"name_en":"Indore"},
   "area":{"code":9000371,"kind":"ward","name_en":"Vijay Nagar (Ward 37)"},
   "label_hi":"विजय नगर, इंदौर, मध्य प्रदेश","label_en":"Vijay Nagar, Indore, Madhya Pradesh","confidence":0.91}],
 "needs_clarification": false}
```
Matching: normalise (lower, transliterate Devanagari → Latin both ways), pincode if spoken, then trigram + alias match on area within likely districts; caller's past complaint district is a tie-breaker only. No match → 200 with `candidates: []` and `needs_clarification: true` (not an error: the agent asks again).

**create_complaint**
```json
POST /api/v2/voice/create_complaint
{"department":"electricity","subcategory":"outage","description":"teen din se light nahi hai",
 "summary_en":"No power for 3 days","language":"hi","caller_phone":"+919000000001","citizen_name":"Sunita",
 "state_code":23,"district_code":435,"area_code":9000371,"pincode":"452010",
 "location_text":"Vijay Nagar, scheme 54","fields":{"consumer_number":"N3412xxxx"},
 "urgency_flags":[],"incident_at":"2026-11-25T08:00:00+05:30",
 "provider_call_id":"c_8f2…","idempotency_key":"c_8f2…:1"}
201 {"ticket_id":"SS-MP-261128-7K3QX2","ticket_id_spoken":"7K3 QX2",
 "department_office":{"name":"MPWZ DISCOM, Vijay Nagar Zone","phone":"0731-XXXXXXX","address":"…"},
 "routing_level":"area","sla_due_at":"2026-11-29T09:30:00Z","sla_due_spoken_hi":"कल शाम 3 बजे तक",
 "next_steps_hi":"…","next_steps_en":"…","sms_text":"Shikayat SS-MP-261128-7K3QX2 darj. …","sms_sent":true}
```
Same `(api_client, idempotency_key)` again → 200 with the original body (retries are safe). Same key with a different body → 409 `"This idempotency key was already used for a different complaint (SS-…). Use a new key for a new complaint."` Unknown department/subcategory or a code not in LGD → 422 naming the field. Missing required dept field → 422 `missing_fields: ["consumer_number"]` so the agent can ask. The voice platform has no in-call SMS tool, so the backend sends the receipt SMS itself. It writes an outbox row in the same transaction and sends it through our SMS provider (§5.4). `sms_sent` means "queued"; the agent only reads it out ("aapko SMS aa jayega"). Description, summary and fields are redacted (§6) before storing. `cyber_fraud` with `urgency_flags` containing `money_lost_recent` returns `"call_1930_now": true` — the agent says "call 1930" first; the backend never blocks on that.

**get_complaint_status** — `{"ticket_id":"7K3QX2"}` (full id or spoken suffix + caller phone) or `{"caller_phone":"+91…"}` → `200 {"complaints":[{"ticket_id","department","status","last_update_spoken":"हम ने बिजली विभाग को भेज दिया है…","sla_due_at"}]}`, latest 5 open + 2 recent closed. A ticket id that belongs to a different phone returns the same empty result as "not found" (no ticket enumeration over the phone line).

**add_complaint_followup** — `{ticket_id, caller_phone, text}` → 201 `{"followup_id", "status"}`; phone must match the ticket (else 404 "No complaint with that number for this phone"); closed tickets → 409 with a hint to file a new one.

**Post-call webhook** — `POST /api/v2/webhooks/voice/call-events`. Each voice agent's `event_subscriptions` sends event `all_processing_completed` here, inbound and all three outbound agents alike. The voice platform cannot sign the request, so it sends a configurable header `X-Shikayat-Webhook-Secret`, which we compare in constant time against `api_client.webhook_secret_hash`; a wrong or missing secret returns 401. Body fields we use: `call_id, call_sid, status, sub_status, call_type, call_duration, transcript, recording_url, client_analysis, from_number, to_number, custom_args_values, tool_call_logs, parent_call_id`. Routing by `custom_args_values`: if it carries `call_bridge_id`, the call updates that bridge (§5.3); `followup_attempt_id` updates that follow-up attempt; `notification_id` updates that citizen update; anything else is an inbound call. Before storing, we delete `citizen_number` from `custom_args_values` and from `tool_call_logs` (§6). We upsert `call_record` by `(call_id, event)` (duplicates are no-ops), redact the transcript, copy the recording into our bucket in a background job, and attach to the complaint by `provider_call_id`. If the complaint isn't there yet (webhook raced the tool call) it is attached when it is created. Returns 202 fast.

## 5. SLA, officer follow-up, masked calling, notifications

### 5.1 SLA and citizen-facing escalation

**SLA.** `sla_due_at = created_at + hours` from office policy (subcategory → priority → office default → department default). Business-hours SLAs (e.g. consumer) count only office hours in IST. `waiting_on_citizen` status pauses the clock. Recomputed on priority change or transfer, with a `status_event` noting the new due time.

**Scheduler.** One worker process (APScheduler first; Celery/Temporal later) runs every minute: `SELECT … WHERE sla_due_at < now() AND sla_breached_at IS NULL AND status open FOR UPDATE SKIP LOCKED LIMIT 500`. For each: set `sla_breached_at`, create `escalation(level=1, status='draft', target = office.sla_policy.escalate_to_office_id or parent-level office)`, open the `resolve_overdue` follow-up task for the officers (§5.2), enqueue a citizen update. Level 2 after a further SLA period. A second breach never creates a duplicate (unique `(complaint_id, level)`).

### 5.2 Officer follow-up engine

Three deadlines per complaint, from `office.sla_policy` (`{"ack_hours":4,"first_action_hours":24,"resolve_hours":72, "by_priority":{"critical":{"ack_hours":1,"first_action_hours":4,"resolve_hours":12}}}`): `ack_due_at`, `first_action_due_at` (first status change past acknowledged, or a citizen-visible note), `sla_due_at` (resolve-by).

`followup_rule` (seeded with national defaults; departments/offices can override):

| column | notes |
|---|---|
| `id`, `department_code NULL`, `office_id NULL`, `priority NULL` | most specific wins |
| `trigger` | `ack_overdue`, `first_action_overdue`, `resolve_overdue`, `no_update_hours`, `citizen_called_again`, `reopened`, `critical_untouched`, `unassigned` |
| `params JSONB` | `{"hours":48}` for `no_update_hours`, `{"minutes":30}` for `critical_untouched` |
| `ladder JSONB` | ordered steps, e.g. `[{"level":"assignee","channels":["sms","whatsapp"],"wait_min":60},{"level":"assignee","channels":["voice"],"wait_min":120},{"level":"office_head","channels":["sms","voice"],"wait_min":240},{"level":"district_nodal",…},{"level":"state_nodal",…},{"level":"super_admin","channels":["console"]}]` |
| `respect_quiet_hours` | default true; false for `critical_untouched` |
| `active` | |

`followup_task` — one open task per `(complaint_id, trigger)` (partial unique `WHERE status='open'`): `rule_id`, `current_step`, `status` (`open`,`satisfied`,`exhausted`,`cancelled`), `opened_at`, `next_step_at`, `closed_at`, `closed_reason` ("officer marked in progress by voice").

`followup_attempt` — every reminder: `task_id`, `step`, `target_user_id`, `channel` (`sms`,`whatsapp`,`voice`,`console`), `outbox_id`, `status`, `outcome` (`delivered`,`no_answer`,`pressed_1_in_progress`,`pressed_2_call_back_later`,`said_not_my_area`,`failed`), `provider_call_id NULL`, `at`.

**Engine loop** (same worker as the SLA sweeper, every minute, `SKIP LOCKED`):
1. *Open*: deadline-based triggers come from indexed due columns; event triggers (`citizen_called_again` from `add_complaint_followup` or an inbound call, `reopened` from a status change) open a task directly in the same transaction.
2. *Advance*: for tasks with `next_step_at <= now`, re-check the condition first (if the officer already acted → `satisfied`, no message). Otherwise resolve the step's `level` to users — `assignee` = active assignees, `office_head` = `office.head_user_id`, `district_nodal`/`state_nodal` = `nodal_user_id` of the department's district/state office, `super_admin` = console alert — and enqueue one outbox row per user × channel. Quiet hours: if inside the officer's quiet hours, push to its end (unless the rule says otherwise). Then `current_step += 1`, `next_step_at = now + wait_min`. Past the last step → `exhausted`, and the complaint is flagged on the super-admin dashboard.
3. *Close*: any officer action on the complaint (ack, status, citizen note, assignment change by a human) closes the matching tasks with the reason.

**Officer voice reminder.** An outbound voice agent (separate agent from the citizen one) says: "Complaint SS-MP-261128-7K3QX2, Vijay Nagar, Indore, power cut, is 2 days overdue. Say or press 1 to mark it in progress, 2 to be reminded in 2 hours, 3 if it is not your area." Mechanism: the outbox dispatcher calls the voice platform `POST {VOICE_API_BASE}/calling/outbound/individual` (header `X-API-KEY`). It sends `{name, mobile_number: <officer E.164>, agent_id: <"Officer Follow-up" agent>, from_number: <Shikayat DID>, custom_args_values: {ticket_id, complaint_summary, area_name, overdue_text, officer_id, followup_attempt_id, action_token}, callback_url}`. The agent's node API tool calls `POST /api/v2/voice/officer-ack {ticket_id, officer_id, action: "acknowledge"|"in_progress"|"need_help", note, followup_attempt_id, action_token}`. The coordinator's example path is `/api/v1/voice/officer-ack`; this doc keeps `/api/v2/voice/` for every voice tool. Authentication is our API key plus `action_token`, a single-use signed token valid 2 h and bound to that officer, complaint and attempt, so no officer password is ever used on a phone line. Any other ticket, officer or a replayed token returns 403 with `message_hi` "Yeh link purana ho gaya hai, kripya console par update karein". `acknowledge` and `in_progress` are status changes made by the officer as actor (`actor_kind` `user`, via `voice`), checked against the normal transitions; `need_help` sends a reassign request to the office head and snoozes the task 2 h. The spoken menu maps to these three. If the officer doesn't answer, the post-call webhook's `status`/`sub_status` marks the attempt `no_answer` and the ladder moves on. Every attempt and outcome appears in the complaint timeline and the audit log.

### 5.3 Masked calling (officer ↔ citizen)

`call_bridge`: `id UUID`, `complaint_id`, `officer_user_id`, `status` (`requested`,`dialing_officer`,`dialing_citizen`,`connected`,`completed`,`officer_no_answer`,`citizen_no_answer`,`failed`,`rejected`), `direction` (`officer_to_citizen` \| `citizen_callback`), `recording_consent` (`not_asked`,`given`,`refused`), `recording_object_key NULL`, `provider_bridge_id`, `started_at`, `connected_at`, `ended_at`, `duration_s`, `failure_reason`, `created_at`.

`POST /api/complaints/{id}/call-citizen` (body `{"reason":"need exact landmark"}`)
- Checks: complaint in caller's scope **and** caller is an active assignee or office head; complaint not closed > 7 days; 09:00–20:00 IST (citizen side); citizen has no `no_calls` preference; limits — 3 bridges per complaint per day, 30 per officer per day, 1 active bridge per officer; officer phone present.
- Inserts `call_bridge(status='requested')` + outbox row, returns `202 {"call_bridge_id":"…","status":"requested","message":"We are calling your phone first. When you pick up, we will connect the citizen. Both sides will see the Shikayat Saathi number."}`.
- Errors: 403 `"Only officers assigned to SS-MP-… can call the citizen."`; 409 `"You already have a call in progress (started 14:05 IST)."`; 422 `"Calls to citizens are allowed 09:00–20:00 IST. Try again after 09:00 IST, or add a citizen-visible note instead."`; 429 with the limit that was hit.
- The dialer worker (the only component that can decrypt both numbers) bridges officer ↔ citizen through the voice platform. The voice platform has no native conference/masking product, so the bridge is **outbound call + transfer** (verified in the voice platform's code; see `05-voice-agents.md`):
  1. `POST {VOICE_API_BASE}/calling/outbound/individual` (header `X-API-KEY`) with `{name: officer_name, mobile_number: <officer phone>, agent_id: <"Officer Connect" agent>, from_number: <Shikayat DID>, custom_args_values: {call_bridge_id, ticket_id, complaint_brief_hi, citizen_name, citizen_number}, callback_url}`.
  2. The Officer Connect agent briefs the officer in one sentence, asks "connect karun?", and on yes runs the voice platform's `CALL_TRANSFER_TOOL` with destination `{{citizen_number}}`. Its prompt never reads `citizen_number` aloud.
  3. On Plivo the transferred leg shows the Shikayat DID as caller ID, so neither side sees the other's real number. **Before launch, verify on a real call** that the caller ID on the citizen's handset is the DID (Twilio/Exotel numbers need `transfer_caller_id` set).
  4. Status: the voice platform's `all_processing_completed` webhook for that call (`call_id`, `status`, `sub_status`, `call_duration`, `custom_args_values.call_bridge_id`) updates `call_bridge`. Our receiver is `POST /api/v2/webhooks/voice/call-events` (shared-secret header, idempotent by `(provider_call_id, event_type)`). `provider_bridge_id` = the voice platform `call_id`.
  - Limitation: the citizen leg's answer/no-answer arrives as the transfer outcome in `sub_status`/`tool_call_logs`, not as a separate status stream; `citizen_no_answer` is derived from it.
- Recording: off unless the citizen consents to a short prompt at connect ("this call may be recorded for your complaint"); stored like other recordings.
- Audit: request, every status change, duration; timeline shows "Ravi Kumar called the citizen, 3 min 12 s".

**Citizen calls the Shikayat number back.** Inbound calls first hit the citizen voice agent, which calls `get_complaint_status {caller_phone}`. The response adds `recent_officer_call: {call_bridge_id, ticket_id, officer_name, at}` when a bridge to this phone hash happened in the last 48 h. The agent offers "Ravi ji ne aapko call kiya tha, unse baat karni hai?"; on yes it calls `POST /api/v2/voice/connect_officer {call_bridge_id}` and the backend (if the officer is inside working hours and not in another bridge) does **not** transfer the live call (unverified whether a the voice platform transfer destination can come from a tool output). Instead the agent says "main Ravi ji ko abhi bata rahi hoon, woh aapko 10 minute mein isi number se call karenge", and the backend immediately starts the normal officer-first bridge above (`direction='citizen_callback'`). Otherwise the agent takes a message → `citizen_followup` + `citizen_called_again` trigger to the assignees.

### 5.4 Notification outbox

**Outbox.** Any change the citizen should hear about writes a `notification_outbox` row in the **same transaction** as the change:

`id, complaint_id, audience (citizen|officer), target_user_id NULL, channel (sms|whatsapp|voice_callback|officer_voice|bridge), template, payload JSONB, to_phone_enc, dedupe_key UNIQUE, status (pending|sending|sent|failed|skipped), attempts, next_attempt_at, last_error, provider_request_id, sent_at`.

The dispatcher picks due rows with `SKIP LOCKED`, calls the channel adapter, then retries failures with backoff 1 m, 5 m, 30 m, 2 h, 6 h (max 5), then `failed` and shows on the officer's screen ("Couldn't reach the citizen by SMS after 5 tries"). Rules: SMS any time for the filing receipt; voice callbacks only 09:00–20:00 IST (else `next_attempt_at` = next 09:00 IST); max 1 callback per complaint per day and 3 per phone per day; several updates within 30 min collapse into one call; DND/opt-out list (`citizen_preference` keyed by phone hash: `no_calls`, `sms_only`, `language`) checked before each send; transactional SMS uses a DLT-registered template.

Channel adapters: **SMS** goes through our own SMS provider adapter (MSG91 or Plivo SMS, DLT-registered templates and sender id; the voice platform has no SMS tool). **Citizen update calls** use the voice platform outbound API with the "Citizen Update" agent (`custom_args_values: {ticket_id, status_spoken, last_update_spoken, next_step, notification_id}`). **Officer reminders** use the "Officer Follow-up" agent (§5.2), and **masked calls** use "Officer Connect" (§5.3). All three are the same `outbound/individual` call with a different `agent_id`. `sent` means the voice platform accepted the call; the delivery result (answered / no answer / busy) comes from the post-call webhook, and no answer schedules the next retry. **WhatsApp** goes through its own provider adapter.

## 6. Privacy and safety

- **Phone**: stored as AES-GCM ciphertext (key in cloud KMS, envelope encrypted) + HMAC hash for lookup + last 4 for display. No console user can reveal it (§3); only the dialer/notification worker decrypts, just before handing it to the voice platform, and it is never logged. Officers reach citizens only through masked calling (§5.3).
- **Names, addresses** in `fields`: encrypted column for name; free text kept but redacted.
- **Redaction** (extend `engine/safety.redact_sensitive`, already used for web chat): OTPs, UPI PINs, CVV, card numbers (Luhn-checked 13–19 digits), Aadhaar (Verhoeff-checked 12 digits), bank account numbers after words like "account/khata", passwords. Applied to descriptions, follow-ups, transcripts and webhook payloads **before** they are written. Webhook payloads also have `citizen_number` removed from `custom_args_values` and `tool_call_logs`. The citizen's number does go to the voice platform inside `custom_args_values` for masked calls, which is the one place it leaves the dialer worker, so that has to be covered by our data agreement with the voice platform. The cyber flow keeps the transaction id/UTR and last 4 of the card, which the 1930 report needs.
- **Recordings**: our private bucket, signed URLs 10 min, only users in scope (bridge recordings too), each play audited; never sent to the browser as a long-lived link.
- **Retention**: recordings 90 days after closure; transcripts 1 year; complaints 3 years then anonymised (phone/name ciphertext deleted, aggregates kept). Nightly purge job, logged. Citizen can ask for deletion through the helpline (super-admin action, audited).
- **Logs**: no raw phone, transcript or name in application logs — ids and hashes only.
- Data stays in India-region infrastructure (DPDP Act 2023).

## 7. Scale and tech choices

Assumptions (to confirm): year-1 target 20k complaints/day nationally, peak 5× during outages/floods; 3 years ≈ 22M complaints; ~50k officers; 500 concurrent calls → ~20 tool calls/s peak.

- **Postgres 16** (managed, India region), `pg_trgm`, `unaccent`. PostGIS not needed in v1 (we route by LGD codes, not coordinates); add it if we take GPS from a web form.
- Keep SQLite only for local dev and tests of the demo; CI runs the suite on Postgres too.
- `complaint` partitioned by `created_at` month once past ~10M rows.
- **Rollups**: `complaint_daily_rollup(day_ist, state_code, district_code, area_code, department_code, status, priority, created_count, resolved_count, breached_count, open_count)`, updated incrementally by a job every 5 min from changed rows (not a full `REFRESH MATERIALIZED VIEW`). National and state dashboards read only rollups; scope filter applies to the rollup's columns too. Live list pages hit the base table through the composite index.
- Read replica for dashboards and exports; voice tools hit the primary.
- Redis for rate limits and the office cache invalidation pub/sub (optional in MVP).

## 8. Delivery plan and tests

**MVP demo (2–3 weeks)**: Alembic + Postgres; LGD tables seeded for 2–3 states (MP, Karnataka, Delhi); departments + ~30 offices; `app_user` with password login (OTP stubbed to log); scope filter + RLS; voice-tool endpoints + webhook with API keys; SLA sweeper, auto-assignment (round-robin), officer follow-up engine (SMS step + console alerts) and outbox with a fake the voice platform sender that logs; `call-citizen` endpoint + `call_bridge` + one real the voice platform outbound call to an Officer Connect agent on a stage DID, tested between our own two phones; officer list/detail/actions; dashboards from live queries. Legacy PIN still on.

**Production**: full LGD import (all states), office + officer onboarding tools (CSV import incl. nodal ladder), the three outbound voice agents (Officer Connect, Officer Follow-up, Citizen Update) live on a Plivo DID, SMS provider + DLT templates, WhatsApp templates, real OTP and DLT SMS templates, KMS encryption, recordings bucket, rollups, read replica, retention jobs, pen test, PIN removed, load test at 5× assumed peak.

**Test plan**
- Assignment: rule specificity, round-robin under two concurrent creates (no duplicate lead), least-loaded, leave skip, one lead invariant; no API response or export for any role contains a citizen phone (scan all response bodies in the test suite for the seeded numbers).
- Follow-up: each trigger opens exactly one task; officer action closes it before the next step; ladder walks assignee → head → district → state → super admin; quiet hours delay; voice action token single-use and bound to officer/complaint.
- Masked calling: non-assignee 403, hours/limits/DND, duplicate webhooks, `citizen_number` absent from every stored webhook row, final bridge state worked out correctly from real `tool_call_logs` samples (answered + transferred, officer no-answer, citizen no-answer), and a real test call proving that neither phone shows the other's number. Citizen callback starts an officer-first bridge.
- Scope: property test — random users and complaints across states/districts; assert no list/detail/stat/export returns an out-of-scope row; RLS test with the app filter deliberately removed.
- Routing: table tests for each fallback level and the general queue.
- Voice tools: idempotent retry returns same ticket; conflicting reuse → 409; webhook before and after create; duplicate webhook; wrong/missing webhook secret header → 401; p95 latency under load with 22M-row synthetic data.
- SLA: frozen-clock tests across IST midnight and office hours; pause/resume; no duplicate escalations under two workers.
- Outbox: quiet hours, daily caps, DND, retry/backoff, crash between commit and send (row still sent exactly once per dedupe key).
- Redaction: corpus of real-style Hindi/Hinglish transcripts with OTPs, cards, Aadhaar; zero leaks, UTR kept.
- Migration: run on a copy of the current SQLite DB with seed data; every existing test passes unchanged; seed rows appear with geo codes.
- Auth: lockout, OTP expiry, session revoke on disable, impersonation audit rows.

**Open questions**: who owns office data per state (we or the department)? Is there a ward-level LGD feed for big cities? Can citizens get status by phone without a ticket id (current design: yes, last 5)? Who maintains officer phone numbers and the nodal-officer ladder per state/district? Is WhatsApp (Business API, template approval) in v1 for officer reminders? Do departments need their own SLA overrides vs the official citizen charter? Which SMS provider (MSG91 vs Plivo SMS), and who registers the DLT entity and templates? Can a recording-consent line be played to the citizen before a transferred leg connects? Is "submitted to department" real integration (CPGRAMS/DISCOM APIs) or our console only in v1?
