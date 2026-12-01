# D03 Backend Development Plan

Oct 24, 2026 · @solomon

This plan defines every backend module of the FastAPI service: what it does, its endpoints, data, rules, permissions, errors, and tests. Table and enum names come from D06. Security details are in D07, test scenarios in D08, and build order in D10.

## 1. Conventions that apply to every module

- Base path `/api/v1`. All endpoints require a valid access token unless marked public. JSON field names are `snake_case`.
- Layers: router, service, repository (D01 §9.1). Each request runs in one database transaction opened by a dependency; the service commits once at the end. Services never call other modules’ repositories directly; they call the other module’s service.
- Money in JSON is a string with 2 decimals. Percent-based amounts are rounded half up to 2 decimals. Dates are `YYYY-MM-DD`, timestamps RFC 3339 UTC.
- Group-scoped endpoints load the caller’s membership for the group and reject callers who are not active members (except where stated). A resource id from another group returns `404 NOT_FOUND`, never `403`, to avoid leaking existence.
- Mutations marked **\[idem\]** require the `Idempotency-Key` header (`400 IDEMPOTENCY_KEY_REQUIRED` if missing). A repeated key with the same body replays the stored response; with a different body it returns `409 IDEMPOTENCY_CONFLICT`.
- Every state-changing service call writes an audit record in the same transaction (D06 §11) and, where listed, emits a notification event (B12).
- Role letters: **O** owner, **T** treasurer, **S** secretary, **M** member, **A** auditor, **P** platform admin. “Own” means data linked to the caller’s own membership. The full permission matrix is in D07 §3; the matrix wins if this text differs.
- Time: services take the current time from an injectable clock so tests can control it. Business dates (due, late, overdue) are evaluated in the group’s time zone.

## 2. Error model

Response body for every error:

```json
{"code": "PAYMENT_ALREADY_VERIFIED", "message_key": "errors.payment.alreadyVerified", "message": "This payment was already verified.", "details": [{"field": "amount", "issue_key": "errors.field.tooLarge"}], "request_id": "..."}
```

| HTTP | Codes |
| --- | --- |
| 400 | IDEMPOTENCY\_KEY\_REQUIRED, INVALID\_CURSOR |
| 401 | AUTH\_INVALID\_TOKEN, AUTH\_TOKEN\_EXPIRED, AUTH\_ACCOUNT\_DISABLED |
| 403 | AUTH\_FORBIDDEN, MEMBERSHIP\_NOT\_ACTIVE, MFA\_REQUIRED, SELF\_APPROVAL\_NOT\_ALLOWED |
| 404 | NOT\_FOUND |
| 409 | CONFLICT (version mismatch), IDEMPOTENCY\_CONFLICT, GROUP\_NOT\_ACTIVE, INVALID\_STATE\_TRANSITION, ROUND\_NOT\_OPEN, ROUND\_CLOSED, PAYMENT\_ALREADY\_VERIFIED, DUPLICATE\_PAYMENT\_REFERENCE, OVERPAYMENT, PAYOUT\_ALREADY\_EXISTS, RECIPIENT\_NOT\_ELIGIBLE, INSUFFICIENT\_FUNDS, COLLECTION\_INCOMPLETE, APPROVAL\_REQUIRED, APPROVAL\_NOT\_PENDING, PENALTY\_ALREADY\_PAID, DOCUMENT\_LOCKED, POLL\_CLOSED, ALREADY\_VOTED\_SAME, QUORUM\_NOT\_MET, RECONCILIATION\_UNRESOLVED, CLOSURE\_BLOCKED, MEMBER\_LIMIT\_REACHED, DRAW\_ALREADY\_DONE, INVITATION\_INVALID |
| 413 / 415 | FILE\_TOO\_LARGE / FILE\_TYPE\_NOT\_ALLOWED |
| 422 | VALIDATION\_ERROR (field-level `details`), RULE\_VIOLATION (business rule, message\_key explains) |
| 429 | RATE\_LIMITED (with `Retry-After`) |
| 500 | INTERNAL\_ERROR (generic message; details only in logs) |

Domain exceptions live in each module’s `errors.py` and are mapped to this model by one global handler. Unexpected exceptions are logged with the request id and reported to Sentry.

## 3. Module map and implementation order

| ID | Module | Depends on | Phase (D10) |
| --- | --- | --- | --- |
| B01 | Platform core | none | 1 |
| B02 | Auth and users | B01 | 1 |
| B03 | Groups and settings | B01, B02 | 2 |
| B04 | Memberships, invitations, join requests | B03 | 2 |
| B05 | Payout order and draws | B04 | 3 |
| B06 | Rounds and obligations | B03, B04, B05 | 3 |
| B07 | Payments and receipts | B06, B10 (ledger writes), B15 | 4 |
| B15 | Documents and files | B01, B04 | 4 |
| B10a | Ledger writes and opening balance (partial) | B03 | 4 |
| B10b | Adjustments, expenses, reconciliation (remainder) | B03, B11 | 6 |
| B11 | Approvals | B04 | 5 |
| B08 | Penalties | B06, B07, B11 | 5 |
| B09 | Payouts | B06, B07, B10, B11 | 5 |
| B16 | Reports and exports | B06–B10, B13, B14 | 6 |
| B13 | Announcements and meetings | B04 | 7 |
| B14 | Polls, votes, rule changes | B03, B04, B13 | 7 |
| B12 | Notifications and jobs | all event sources | 8 |
| B17 | Search | B04–B15 | 8 |
| B18 | Dashboard aggregates | B06–B10 | 3 (basic), 8 (full) |
| B19 | Audit log reads | B01 | 2 |
| B20 | Sync for offline | B07, B13, B14, B12 | 9 |
| B21 | Group closure and settlement | B06–B16 | 9 |
| B22 | Platform admin | B02, B03 | 9 |

B10 is split into two deliveries: B10a (ledger writes and opening balance) ships in Phase 4 because B07 depends on it; B10b (adjustments, expenses, reconciliation resolution) ships in Phase 6 after B11 (approvals) is available.

## 4. Modules

### B01 Platform core

- **Purpose:** shared infrastructure used by every module.
- **Logic:** settings from environment; async database engine and per-request transaction dependency; JWT verification with cached JWKS; dependencies `current_user`, `require_member(group_id)`, `require_role(group_id, roles)`; request id middleware; idempotency store (D06 `idempotency_keys`); keyset pagination helper; `AuditService`; injectable clock; money utilities (`Decimal`, quantize, split allocation); rate limiter; structured logging; Sentry; global exception handlers.
- **Endpoints:** `GET /health` (liveness, public), `GET /ready` (database check, public), `GET /app-config` (public: `min_mobile_version`, maintenance message, public feature flags).
- **Validation / errors:** all schemas reject unknown fields. Error mapping per §2.
- **Security:** public endpoints return no data beyond the above. CORS allows only configured web origins. Security headers on all responses.
- **Tests:** token validation (expired, wrong audience, bad signature), idempotency replay and conflict, pagination cursors, money rounding vectors, error shape contract.

### B02 Auth and users

- **Purpose:** map Supabase identities to application users and manage profiles, devices, and preferences.
- **Logic:** the first authenticated request upserts the `users` row from token claims (`sub`, email, phone). Disabled users receive `401 AUTH_ACCOUNT_DISABLED`. Account deletion anonymizes the profile (D06 §13).
- **Endpoints:** `GET /me`; `PATCH /me` (display\_name, phone, language, calendar); `GET /me/groups` (memberships with role and status); `GET /me/overview` (see B18); `POST /me/devices`, `DELETE /me/devices/{token}`; `GET /me/notification-preferences`, `PATCH /me/notification-preferences`; `GET /me/export` (JSON of the caller’s own data); `DELETE /me`. Avatar upload uses B15 (`POST /me/avatar`).
- **Validation:** display\_name 2–80 characters; phone in E.164 (`+2519xxxxxxxx` or `+2517xxxxxxxx` for Ethiopian numbers, other countries allowed); language in `en`, `am`; calendar in `gregorian`, `ethiopian`.
- **Permissions:** any authenticated user, own data only. Sole owner of an active group cannot delete the account (`RULE_VIOLATION`).
- **Security:** phone changes require re-verification before `phone_verified` becomes true; device tokens are unique and reassigned on sign-in from another account.
- **Depends on:** B01. **Tests:** provisioning, disabled user, delete blocked for sole owner, preference defaults, export contains no other users’ data.

### B03 Groups and settings

- **Purpose:** create and configure Equb groups and run their lifecycle.
- **Logic:** creation locks the `group_counters` row, increments, and assigns `group_no` as `EQ-NNNNNN` (D06 §4). It then produces a `draft` group, default `group_settings`, default `approval_policies` (D06 §4), and an active owner membership with member\_no 1. Lifecycle: draft → active (activate) → suspended (suspend) → active (resume); active → completed (B21); completed → archived; a never-activated draft can go straight to archived. **Activation preconditions:** active members equal `rounds_total`; every member has a payout position (fixed rotation) or the draw is executed (random draw); `start_date` is today or later in the group’s time zone; at least two distinct users hold the owner or treasurer role. Activation creates all rounds (`scheduled`) with dates computed from `start_date`, frequency, and `schedule_calendar` (weekly: +7 days; biweekly: +14; custom\_days: +interval; monthly: same day of month in the chosen calendar, clamped to the month’s last day, and Pagume clamps to its length), assigns each round’s recipient from payout positions, and writes the first `group_settings_history` version.
- **Endpoints:** `POST /groups`; `GET /groups/{id}`; `PATCH /groups/{id}`; `GET /groups/{id}/settings`; `PATCH /groups/{id}/settings`; `POST /groups/{id}/activate` **\[idem\]**; `POST /groups/{id}/suspend`, `POST /groups/{id}/resume`, `POST /groups/{id}/archive` **\[idem\]**; `GET /groups/{id}/approval-policies`; `PUT /groups/{id}/approval-policies` (owner, draft status or through rule change).
- **Validation:** field limits from D06 §4; `contribution_amount` 1 to 10,000,000; percentages 1–100; `reminder_days` values 0–30; currency is an ISO 4217 code with 2 decimals; time zone is a valid IANA name.
- **Permissions:** create: any user. Read: active members and auditors. `PATCH` and settings in draft: O. After activation, only the changes allowed by B14 rule changes (O applies), except description and name (O). Immutable after activation: `rounds_total`, `payout_method`, `frequency`, `interval_days`, `schedule_calendar`, `currency`, `timezone`, `start_date`.
- **Errors:** `INVALID_STATE_TRANSITION`, `RULE_VIOLATION` (activation preconditions listed in `details`), `CONFLICT`.
- **Security:** only owner may change status; every change audited with before and after.
- **Depends on:** B01, B02. **Tests:** each precondition failing, date generation for all frequencies in both calendars (including Pagume and month-end clamping), immutability after activation, default policy seeding.

### B04 Memberships, invitations, join requests

- **Purpose:** manage who belongs to a group and in what role.
- **Logic:** officers can register members who have no app account (name and phone only); such a membership is claimed later when the person signs up and uses an invitation tied to it. Members are never hard deleted. Suspended members keep their obligations and can view data but cannot submit payments, vote, or RSVP. Removing a member requires an approval (`member_remove`) and is blocked while the member has outstanding obligations unless the approval payload sets `settle_arrears: acknowledge`. Replacement: for a member who has not received a payout, a new membership takes over the payout position and future obligations; the old membership’s unpaid obligations stay with the old membership as arrears, or move with `transfer_arrears: true`. Role changes: only O; a group always keeps at least one active owner; at least two distinct users with owner or treasurer role while the group is active.
- **Endpoints:** `GET /groups/{id}/members` (filters `status`, `role`, `q`); `POST /groups/{id}/members` (register) **\[idem\]**; `GET /members/{id}`; `PATCH /members/{id}` (name, phone; role: O only); `GET /members/{id}/financial-summary` (contribution history, missed payments, outstanding balance, payout turn); `POST /members/{id}/suspend`, `POST /members/{id}/reinstate`, `POST /members/{id}/remove` **\[idem\]**, `POST /members/{id}/replace` **\[idem\]**; invitations: `POST /groups/{id}/invitations`, `GET /groups/{id}/invitations`, `DELETE /invitations/{id}` (revoke), `GET /invitations/{code}` (authenticated preview: group name and member count), `POST /invitations/{code}/join` **\[idem\]**; join requests: `GET /groups/{id}/join-requests`, `POST /join-requests/{id}/approve` **\[idem\]**, `POST /join-requests/{id}/reject`.
- **Validation:** `member_no` assigned by the server; total memberships (excluding removed and left) cannot exceed `rounds_total` (`MEMBER_LIMIT_REACHED`); invitation codes are 10 characters from an unambiguous alphabet, expiry at most 30 days, `max_uses` 1–500; a person can have at most one pending join request per group.
- **Permissions:** register, invite, approve requests: O, S. Role change, remove, replace: O (with approval policy). Suspend and reinstate: O. List and read: all active members see name, member\_no, status, role; phone numbers only for O, T, S, A. Financial summary: own for M; any member for O, T, S, A.
- **Errors:** `MEMBER_LIMIT_REACHED`, `INVITATION_INVALID` (expired, revoked, used up), `RULE_VIOLATION`, `APPROVAL_REQUIRED`.
- **Security:** invitation codes are random, looked up by exact match, rate-limited (10 attempts per minute per user), revocable, and never written to logs.
- **Depends on:** B03. **Tests:** claim flow, replacement with and without arrears transfer, last-owner protection, member limit, role visibility of phone numbers, invitation expiry and reuse.

### B05 Payout order and draws

- **Purpose:** decide who receives the pool in which round.
- **Logic:** fixed rotation: owner supplies the full ordered list of active member ids; positions are 1..N. Random draw: server shuffles the active members with a cryptographically secure generator, stores the ordered result and its SHA-256 hash, assigns positions, and announces the result. Both are allowed only while the group is `draft`. After activation, positions change only through B04 replacement. A draw can run once per group.
- **Endpoints:** `GET /groups/{id}/payout-order`; `PUT /groups/{id}/payout-order` **\[idem\]** (fixed rotation); `POST /groups/{id}/draw` **\[idem\]** (random draw); `GET /groups/{id}/draw`.
- **Validation:** the list must contain every active member exactly once; method must match the group’s `payout_method`.
- **Permissions:** O executes; all active members read.
- **Errors:** `DRAW_ALREADY_DONE`, `INVALID_STATE_TRANSITION`, `VALIDATION_ERROR`.
- **Tests:** uniqueness and completeness, draw runs once, result hash matches stored order, statistical sanity test over many shuffles (each position roughly uniform), blocked after activation.

### B06 Rounds and obligations

- **Purpose:** run each contribution round and track what each member owes.
- **Logic:** the scheduled job `open_due_rounds` (every 10 minutes) opens `scheduled` rounds whose `opens_on` is today or earlier in the group’s time zone. Opening copies the group rules into `rules_snapshot`, then creates one obligation per `active` or `suspended` membership (including the recipient) with `base_amount`, `due_on = opens_on + due_offset_days`, and `grace_ends_on = due_on + grace_days`, and emits `round.opened`. Later settings changes never alter an open round. **Closing:** requires the round’s payout to be `completed`; if `require_reconciliation_on_close`, a reconciliation with status `balanced` or `resolved` and `as_of` on or after the payout date; and no obligation in state `pending` or `partial`. If only the last condition fails, the round can close through an `round_close_override` approval; unpaid obligations then remain as arrears and stay collectible. Closed rounds are locked except for arrears payments and reversals. Payment state is derived as in D06 §2.
- **Endpoints:** `GET /groups/{id}/rounds` (with totals); `GET /groups/{id}/schedule` (rounds with recipient, dates, payout status); `GET /rounds/{id}`; `PATCH /rounds/{id}` (O: dates, only while `scheduled`); `POST /rounds/{id}/open` **\[idem\]** (O, T: open a scheduled round early); `POST /rounds/{id}/close` **\[idem\]**; `GET /rounds/{id}/obligations` (filters `state`, `member_id`); `GET /obligations/{id}`.
- **Validation:** date changes keep rounds in order and `due_on >= opens_on`; early open only if the previous round is open or closed.
- **Permissions:** read: members see all obligations’ payment state and amounts for their group (transparency), and nothing beyond that; officers and auditors see everything. Open, close, edit: O, T.
- **Errors:** `ROUND_NOT_OPEN`, `ROUND_CLOSED`, `RECONCILIATION_UNRESOLVED`, `INVALID_STATE_TRANSITION`, `APPROVAL_REQUIRED`.
- **Tests:** job idempotency (running twice creates no duplicates), snapshot immutability, time zone boundaries around midnight, derived payment states for every date case, closing rules, override path.

### B07 Payments and receipts

- **Purpose:** record what members actually paid, verify it, and issue receipts.
- **Logic:** a payment belongs to exactly one obligation. A member submits a payment confirmation for their own obligation (`submitted`); an officer can record a payment on behalf of any member (also `submitted`, with `recorded_for_member = true`). Verification, in one transaction: lock the obligation row; confirm status is `submitted`; split the amount into principal (up to the remaining base amount) and penalty parts; reject if `verified_amount + amount` exceeds `base_amount + penalty_amount`; insert ledger entries through B10 (a `contribution` entry and, if any, a `penalty` entry, with the payment method and reference); update `verified_amount` and set the obligation `paid` when fully covered; allocate the next receipt number (`<group_no>-R<seq>`, gapless); mark the payment `verified`; audit; emit `payment.verified` and `receipt.issued`. Reject requires a reason. Reversal of a verified payment goes through an approval (`payment_reverse`); on approval the service writes reversal ledger entries, sets the payment `reversed`, recalculates the obligation, and voids the receipt (the receipt record stays, flagged by the payment status). A submitter can edit or withdraw a payment only while `submitted`.
- **Endpoints:** `POST /obligations/{id}/payments` **\[idem\]**; `GET /payments/{id}`; `GET /groups/{id}/payments` (filters `status`, `round_id`, `member_id`, `method`, `from`, `to`); `PATCH /payments/{id}` (while submitted); `POST /payments/{id}/withdraw`; `POST /payments/{id}/documents` (link up to 5 uploaded evidence documents); `POST /payments/{id}/verify` **\[idem\]**; `POST /payments/{id}/reject` **\[idem\]**; `POST /payments/{id}/reverse` **\[idem\]**; `GET /payments/{id}/receipt`; `GET /receipts/{id}/pdf`.
- **Validation:** `amount` greater than 0 and not more than the outstanding amount; if `allow_partial_payments` is false the amount must equal the outstanding amount; `paid_on` not in the future (group time zone) and not before the group’s `start_date`; `reference` required for bank transfer and mobile money (3–64 characters, letters, digits, `-`, `_`, `/`); `method` in the enum; note up to 500 characters.
- **Permissions:** submit: M for own active membership obligations. Record for others: O, T. Verify and reject: O, T, and the verifier must not be the submitter and must not be the payer’s own user (`SELF_APPROVAL_NOT_ALLOWED`). Read: M own payments with evidence and references, other members’ payment state only (B06); O, T, S, A all.
- **Errors:** `PAYMENT_ALREADY_VERIFIED`, `DUPLICATE_PAYMENT_REFERENCE`, `OVERPAYMENT`, `ROUND_NOT_OPEN`, `MEMBERSHIP_NOT_ACTIVE`, `SELF_APPROVAL_NOT_ALLOWED`.
- **Security:** evidence documents must belong to the same group; references are never logged in clear text; amounts are never accepted from the client for allocation (the server calculates the split).
- **Depends on:** B06, B10, B15. **Tests:** two officers verifying the same payment concurrently (exactly one succeeds), partial payments across several submissions, penalty allocation, duplicate reference, receipt numbering without gaps under concurrency, reversal restoring balances, property tests that the ledger sum always equals the sum of verified payments.

### B15 Documents and files

- **Purpose:** store and serve evidence, minutes, agreements, and generated files.
- **Logic:** the API receives the multipart upload, checks size and magic bytes, computes SHA-256, writes to the private bucket at `groups/{group_id}/{kind}/{uuid}.{ext}`, and inserts a `documents` row. Links to entities go through `document_links`. Downloads return a signed URL valid for 60 seconds after a permission check. A scheduled job removes unlinked uploads after 7 days.
- **Endpoints:** `POST /groups/{id}/documents` (multipart: file, kind, optional entity); `GET /groups/{id}/documents` (filter by `kind`); `GET /documents/{id}`; `GET /documents/{id}/url`; `DELETE /documents/{id}`; `POST /me/avatar`.
- **Validation:** max 10 MB; allowed types JPEG, PNG, WebP, PDF; file names sanitized and stored only as metadata; at most 5 evidence files per payment, payout, or expense.
- **Permissions:** upload: any active member for payment evidence on their own payments; O, T for payout and expense evidence; O, S for minutes and agreements. Read: anyone who can read the linked entity. Delete: the uploader or O, only if not linked to a verified payment, completed payout, or posted expense (`DOCUMENT_LOCKED`).
- **Errors:** `FILE_TOO_LARGE`, `FILE_TYPE_NOT_ALLOWED`, `DOCUMENT_LOCKED`, `NOT_FOUND`.
- **Security:** private buckets only; the service-role key never leaves this module; an antivirus scan hook interface exists and is enabled if a scanner is available.
- **Tests:** type spoofing (wrong extension), oversize, cross-group access, signed URL expiry, locked deletion.

### B10 Ledger, expenses, reconciliation, adjustments

- **Purpose:** the group’s cashbook: every movement of money and the checks that it matches reality.
- **Logic:** `LedgerService.post(...)` is the only writer of `ledger_entries`. It locks `ledger_counters`, assigns `entry_no`, computes `prev_hash` and `entry_hash`, and inserts. Callers: B07 (contribution, penalty), B09 (payout, fee), expenses, adjustments. **Opening balance:** O may post one opening balance before the first payment is recorded, for groups that start mid-cycle. **Adjustments:** a T or O proposes an adjustment (direction, amount, method, reason of at least 10 characters, optional entry to reverse); approval `ledger_adjustment` posts it as an `adjustment` entry, or a `reversal` entry when `reverses_entry_id` is set (equal and opposite amount, once only). **Expenses:** T or O submits (title, category, amount, date, payee, method, evidence); approval `expense_post` posts an `expense` entry and sets `posted`. **Reconciliation:** T enters counted amounts per payment method as of a date; the service computes ledger amounts per method up to that date and stores the difference; zero difference gives `balanced`, otherwise `unresolved`. Resolution is either an approved adjustment (`ledger_adjustment`) or an approved acceptance with a note (`reconciliation_accept`), giving `resolved`.
- **Endpoints:** `GET /groups/{id}/ledger` (filters `type`, `method`, `round_id`, `member_id`, `from`, `to`, `q`; cursor); `GET /ledger/{id}`; `GET /groups/{id}/cashbook?from=&to=` (opening balance, money in, money out, closing balance by type and method); `POST /groups/{id}/ledger/opening-balance` **\[idem\]**; `POST /groups/{id}/ledger/adjustments` **\[idem\]**; `POST /groups/{id}/expenses` **\[idem\]**; `GET /groups/{id}/expenses`; `GET /expenses/{id}`; `POST /expenses/{id}/cancel`; `POST /groups/{id}/reconciliations` **\[idem\]**; `GET /groups/{id}/reconciliations`; `GET /reconciliations/{id}`; `POST /reconciliations/{id}/resolve` **\[idem\]**.
- **Validation:** all amounts greater than 0; as-of date not in the future and not before the group’s first ledger entry; a payment method’s counted amount cannot be negative; expense evidence required above a configurable amount (default 1,000).
- **Permissions:** read: O, T, S, A fully; M sees cashbook totals and group balance only. Write: O, T as listed; approvals per B11.
- **Errors:** `APPROVAL_REQUIRED`, `INSUFFICIENT_FUNDS` (an outflow cannot make a payment method balance negative), `RECONCILIATION_UNRESOLVED`, `RULE_VIOLATION`.
- **Security:** database triggers block updates and deletes; no endpoint edits an entry; all corrections are new entries.
- **Depends on:** B03, B11. **Tests:** hash chain verification and tamper detection, concurrent postings produce contiguous `entry_no`, reversal only once, balances by method and date, reconciliation difference flows, property tests on sums.

### B11 Approvals

- **Purpose:** one mechanism for every high-impact action that needs a second person.
- **Logic:** a registry maps each `approval_action` to a validator and an executor. When a service needs approval it creates an `approval_requests` row (payload and its hash, required count from the group policy, expiry in 7 days) and returns `202` with the request id. Eligible deciders are active members whose role is in the policy’s `approver_roles`, who are not the requester. One rejection rejects the request; `required_count` approvals approve it. On the final approval the executor runs in the same transaction, re-validates preconditions, and verifies the payload hash. If re-validation fails the request becomes `rejected` with the reason in `result`, and the requester is notified. A job expires pending requests.
- **Endpoints:** `GET /approvals` (requests waiting for the caller across groups; filter `group_id`); `GET /groups/{id}/approvals` (filter `status`, `action`); `GET /approvals/{id}`; `POST /approvals/{id}/decide` **\[idem\]** (`decision`, `comment`); `POST /approvals/{id}/cancel` (requester).
- **Validation:** comment required on rejection (at least 5 characters); a decider can decide once.
- **Permissions:** read: requester, eligible deciders, O, A. Decide: eligible deciders only.
- **Errors:** `SELF_APPROVAL_NOT_ALLOWED`, `APPROVAL_NOT_PENDING`, `AUTH_FORBIDDEN`.
- **Security:** payload is immutable once created; the executor uses the stored payload, never request input.
- **Tests:** self-approval blocked at service and database level, multi-approver counts, expiry, executor failure path, payload tamper detection, concurrent decisions.

### B08 Penalties

- **Purpose:** apply configured late-payment penalties automatically and let officers waive them with approval.
- **Logic:** the daily job `apply_penalties` (group time zone, 00:30) finds obligations past `grace_ends_on` that are not fully paid, in groups with `penalty_enabled`. Fixed penalties use `penalty_value`; percentage penalties use `penalty_value` percent of `base_amount`. A penalty row is unique per `(obligation_id, period_key)`: `once` for non-recurring rules, or `w<n>` (n = whole weeks past the grace end) for recurring rules. The sum of an obligation’s applied penalties never exceeds `penalty_cap` when set. Applying a penalty increases `obligations.penalty_amount` in the same transaction and emits `penalty.applied`. Penalties enter the ledger only when paid (B07 allocation). Waiver: T proposes with a reason; approval `penalty_waive` sets the penalty `waived` and reduces `penalty_amount`. The already-paid part of a penalty cannot be waived.
- **Endpoints:** `GET /groups/{id}/penalties` (filters `status`, `round_id`, `member_id`); `GET /obligations/{id}/penalties`; `POST /penalties/{id}/waive` **\[idem\]**.
- **Validation:** waiver reason at least 10 characters.
- **Permissions:** read: O, T, S, A; M own. Waive request: T, O; approval per policy.
- **Errors:** `PENALTY_ALREADY_PAID`, `APPROVAL_REQUIRED`, `INVALID_STATE_TRANSITION`.
- **Tests:** job idempotency (no duplicate period), cap enforcement, fixed vs percentage rounding, recurring periods, waiver of partly paid penalty, obligation becoming fully paid after waiver.

### B09 Payouts

- **Purpose:** pay the pooled money to the round’s recipient, once, with approval and evidence.
- **Logic:** **Preview** shows gross (sum of verified contribution entries for the round), deduction (from settings: none, fixed, or percentage of gross), and net. **Prepare** (T) requires the round `open`; the recipient’s membership `active`; if `payout_requires_full_collection`, all obligations paid; ledger balance by method at least the net amount; and no active payout for the round. Prepare creates the payout `pending` and an approval request `payout_approve` (payload: round, recipient, gross, deduction, net). On approval the payout becomes `approved`. **Complete** (T, not the approver of record being the same person unless policy allows more than one approval) records `paid_on` (not in the future), the payment method, a `reference` for bank or mobile money, and at least one evidence document or a reference. Completion posts a `payout` ledger entry (out, net) and, when a deduction exists, a `fee` entry (out, deduction), then emits `payout.completed`. **Cancel** is allowed before completion with a reason; the unique index frees the round for a new payout.
- **Endpoints:** `GET /rounds/{id}/payout` (preview or current payout); `POST /rounds/{id}/payout` **\[idem\]** (prepare); `GET /payouts/{id}`; `GET /groups/{id}/payouts` (filters `status`, `member_id`); `POST /payouts/{id}/complete` **\[idem\]**; `POST /payouts/{id}/cancel` **\[idem\]**. Approval uses B11.
- **Validation:** a payout cannot be prepared for a closed round; deduction value from the round’s `rules_snapshot`, not the live settings.
- **Permissions:** read: members see recipient, status, amounts (transparency); evidence for O, T, S, A. Prepare, complete, cancel: T, O. The preparer cannot be the sole approver (B11).
- **Errors:** `PAYOUT_ALREADY_EXISTS`, `RECIPIENT_NOT_ELIGIBLE`, `COLLECTION_INCOMPLETE`, `INSUFFICIENT_FUNDS`, `APPROVAL_REQUIRED`, `ROUND_NOT_OPEN`.
- **Security:** amounts are computed server-side at prepare time and stored; completion refuses if the stored net no longer equals a fresh calculation unless the approval is renewed.
- **Depends on:** B06, B07, B10, B11. **Tests:** double-prepare race (one wins), duplicate completion, ineligible recipient, insufficient funds, deduction math, cancel and re-prepare, ledger entries and hash chain after completion.

### B16 Reports and exports

- **Purpose:** summaries and statements for officers and members, with PDF and Excel export.
- **Logic:** reports are read-only queries over obligations, payments, payouts, and the ledger. `format=json` returns data; `pdf` and `xlsx` stream a file when the estimated row count is at most 2,000, otherwise the request creates a `report_jobs` row (202) processed by the worker and delivered as a document. Definitions: *punctuality* = share of obligations whose payment was fully verified on or before `due_on`; *late* = fully paid after `due_on`; *overdue* = unpaid after the grace period; *participation* = meetings attended and votes cast over those available.
- **Endpoints:** `GET /groups/{id}/reports/collection?round_id=`; `GET /groups/{id}/reports/outstanding`; `GET /groups/{id}/reports/payouts`; `GET /groups/{id}/reports/cashbook?from=&to=`; `GET /groups/{id}/reports/punctuality`; `GET /groups/{id}/reports/round/{round_no}`; `GET /groups/{id}/reports/settlement`; `GET /members/{id}/statement?from=&to=`; `GET /report-jobs/{id}`.
- **Validation:** date ranges at most 3 years; `format` in `json`, `pdf`, `xlsx`.
- **Permissions:** group-wide reports: O, T, S, A. Members: own statement, the schedule, group totals, and the per-member payment state in the round collection report (status and amount only). PDFs embed Noto Sans Ethiopic so Amharic renders; report text uses the requester’s language and calendar preference.
- **Errors:** `VALIDATION_ERROR`, `NOT_FOUND`, `AUTH_FORBIDDEN`.
- **Tests:** totals equal ledger sums, member statement ordering and running balance, large report job path, Amharic PDF contains expected glyphs, member cannot read another member’s evidence or references.

### B13 Announcements and meetings

- **Purpose:** coordinate the group: announcements, discussion, meetings, attendance, minutes.
- **Logic:** announcements are one-way posts by officers; members reply as comments, which O and S can hide. Meetings have status `scheduled`, `held`, `cancelled`. Saving minutes sets `held`. Reminders are sent 24 hours and 1 hour before `scheduled_at` (B12). Decisions recorded for a meeting can link to a poll (B14).
- **Endpoints:** `GET /groups/{id}/announcements`; `POST /groups/{id}/announcements`; `PATCH /announcements/{id}`; `DELETE /announcements/{id}` (soft); `GET /announcements/{id}/comments`; `POST /announcements/{id}/comments`; `POST /announcement-comments/{id}/hide`; `GET /groups/{id}/meetings`; `POST /groups/{id}/meetings`; `GET /meetings/{id}`; `PATCH /meetings/{id}`; `POST /meetings/{id}/cancel`; `PUT /meetings/{id}/rsvp`; `PUT /meetings/{id}/attendance`; `PUT /meetings/{id}/minutes`; `GET /meetings/{id}/decisions`; `POST /meetings/{id}/decisions`.
- **Validation:** title 3–120 characters; body up to 5,000; minutes up to 20,000 characters; `scheduled_at` in the future when created; attendance can be recorded only after `scheduled_at`; edits use `version`.
- **Permissions:** create and edit: O, S. Comment and RSVP: active members. Read: all members and A.
- **Errors:** `CONFLICT`, `INVALID_STATE_TRANSITION`, `VALIDATION_ERROR`.
- **Tests:** version conflicts on minutes, reminder scheduling, hidden comments not shown to members, suspended members cannot comment.

### B14 Polls, votes, rule changes

- **Purpose:** record group decisions and apply approved rule changes safely.
- **Logic:** a *poll* picks among custom options (meeting date, non-financial matters) and has no effect on settings. A *proposal* has yes, no, or abstain and may carry a `rule_change` payload. Eligible voters are active members at creation (`eligible_count` stored). Votes can be changed until the poll closes. The job `close_polls` closes at `closes_at` (or earlier when all eligible members voted). **Result:** quorum met when votes cast (abstain included) divided by `eligible_count` is at least `quorum_percent`; approved when yes divided by (yes + no) is strictly greater than `threshold_percent`. A proposal is `passed` or `rejected` (`result_reason`: `quorum_not_met` or `threshold_not_met`). A passed rule proposal creates a `rule_changes` row (`pending_application`); O applies it through approval `rule_change_apply`, which updates settings or policies, writes a new `group_settings_history` version, and takes effect for rounds still `scheduled` (`effective_from_round_no`). If `voting_required_for_rule_changes` is false, O can create a rule change directly. Changeable by rule change: `contribution_amount`, `due_offset_days`, `grace_days`, penalty settings, `allow_partial_payments`, `payout_requires_full_collection`, `payout_deduction_*`, `require_reconciliation_on_close`, `reminder_days`, `quorum_percent`, `approval_threshold_percent`, `voting_required_for_rule_changes`, `sms_enabled`, and approval policies. Never changeable: `rounds_total`, `payout_method`, frequency fields, currency, time zone, start date. Quorum and threshold are copied onto the poll at creation so later changes do not alter an open vote.
- **Endpoints:** `GET /groups/{id}/polls`; `POST /groups/{id}/polls`; `GET /polls/{id}`; `PUT /polls/{id}/vote` **\[idem\]**; `POST /polls/{id}/cancel`; `GET /polls/{id}/result`; `GET /groups/{id}/rule-changes`; `POST /groups/{id}/rule-changes` (direct, O); `POST /rule-changes/{id}/apply` **\[idem\]**; `POST /rule-changes/{id}/cancel`.
- **Validation:** `closes_at` between 1 hour and 30 days after opening; polls need 2–10 options; rule-change payload validated against the changeable list and against settings limits in B03.
- **Permissions:** create proposals: O, S, T; create polls: O, S. Vote: active members, one vote each. Read: all members. Apply: O.
- **Errors:** `POLL_CLOSED`, `QUORUM_NOT_MET`, `RULE_VIOLATION`, `APPROVAL_REQUIRED`, `INVALID_STATE_TRANSITION`.
- **Tests:** quorum and threshold edge cases (exactly at threshold fails), early close, vote change, rule applied only to scheduled rounds, open round unaffected, history version written.

### B12 Notifications and jobs

- **Purpose:** keep members informed in time, in their own language, through in-app, push, and SMS channels.
- **Logic:** services emit named events; the notification service resolves recipients, checks preferences, creates `notifications` rows (with `dedupe_key`), and queues deliveries. The worker renders text from template keys in the recipient’s language, sends push through FCM and SMS through the gateway interface, retries with backoff (up to 5 attempts), and logs delivery status. SMS is sent only when the group has `sms_enabled`, the user enabled SMS for the category, and the phone number exists; SMS categories are limited to reminders, overdue notices, and payout announcements. Reminders run at 09:00 in the group’s time zone on the days in `reminder_days` before `due_on`.
- **Event catalog:** `contribution.reminder`, `contribution.overdue` (once after grace ends, then weekly), `payment.submitted` (to T, O), `payment.verified`, `payment.rejected`, `receipt.issued`, `penalty.applied`, `payout.upcoming` (all members, 3 days before), `payout.approval_requested`, `payout.approved`, `payout.completed`, `draw.completed`, `round.opened`, `round.closed`, `member.join_request`, `member.approved`, `group.rules_changed`, `meeting.scheduled`, `meeting.reminder` (24 h, 1 h), `announcement.posted`, `poll.opened`, `poll.closing_soon`, `poll.result`, `approval.requested`, `approval.decided`, `reconciliation.difference`, `group.closure_started`.
- **Scheduled jobs (worker):** `open_due_rounds`, `apply_penalties`, `send_reminders`, `mark_overdue_notifications`, `close_polls`, `expire_approvals`, `send_meeting_reminders`, `deliver_notifications`, `cleanup_uploads`, `cleanup_old_data`, `verify_ledger_chain`, `verify_obligation_sums`, `generate_report_job`. Each job is idempotent and logs counts.
- **Endpoints:** `GET /notifications` (filters `unread_only`, `group_id`; cursor); `GET /notifications/unread-count`; `POST /notifications/{id}/read`; `POST /notifications/read-all`. Preferences and devices are in B02.
- **Validation / permissions:** users read only their own notifications.
- **Errors:** delivery failures never fail the originating request; they are retried and logged.
- **Security:** templates never include bank references or evidence links; SMS text avoids sensitive amounts beyond the due amount.
- **Tests:** dedupe (reminder not sent twice), preference and group SMS switches, language selection, retry and give-up behavior, time zone scheduling, job idempotency.

### B17 Search

- **Purpose:** find members, payments, ledger entries, rounds, receipts, documents, announcements, meetings, and polls inside one group.
- **Logic:** trigram similarity and prefix matching (D06 §9) over display names, references, receipt numbers, titles, and file names, scoped by what the caller’s role may read. Members search member names, own payments and receipts, announcements, meetings, polls. Officers and auditors search everything in the group.
- **Endpoints:** `GET /groups/{id}/search?q=&types=&limit=` (at most 20 results per type).
- **Validation:** `q` between 2 and 64 characters; `types` from an allowed list.
- **Permissions:** active members and A. **Errors:** `VALIDATION_ERROR`.
- **Tests:** Amharic and Latin queries, role scoping, no cross-group leakage, response time under 300 ms on the seed dataset.

### B18 Dashboard aggregates

- **Purpose:** the summary numbers shown on the web and mobile home screens.
- **Logic:** SQL aggregates over rounds, obligations, payments, payouts, ledger. Officers: total and active members; expected and collected for the current round; total collected and total paid out; ledger balance; next three deadlines; next payout (recipient, date, status); outstanding count and amount; pending approvals count; recent activity (last 10 safe events). Members: own next due, own outstanding, own payout turn, next payout recipient and date, recent receipts.
- **Endpoints:** `GET /groups/{id}/dashboard`; `GET /me/overview` (per group: role, next due date, outstanding amount, unread count).
- **Permissions:** active members and A; the response shape depends on role. **Errors:** `NOT_FOUND`, `MEMBERSHIP_NOT_ACTIVE`.
- **Tests:** totals equal report totals, role-based shapes, empty group, performance on the seed dataset.

### B19 Audit log reads

- **Purpose:** let owners and auditors review who did what. Writing is done by `AuditService` (B01).
- **Endpoints:** `GET /groups/{id}/audit-logs` (filters `actor_id`, `action`, `entity_type`, `entity_id`, `from`, `to`; cursor); `GET /audit-logs/{id}`.
- **Permissions:** O and A only. Sensitive fields (tokens, full phone numbers) are redacted before storage.
- **Tests:** every audited action in D06 §11 produces a record; records are append-only; non-authorized roles are rejected.

### B20 Sync for offline mobile

- **Purpose:** support the mobile offline cache and queued actions (D05 §7).
- **Logic:** `GET /sync/since` returns rows changed after an opaque cursor (built from `updated_at` and id) for the cached resource types the caller may read, including tombstones for soft-deleted rows. `POST /sync/changes` accepts up to 20 queued items processed in order, each in its own transaction. Allowed item types: `payment_submit`, `vote_cast`, `meeting_rsvp`, `notifications_read`. Each item carries an `op_id` used as its idempotency key. Items return `applied`, `duplicate`, or `rejected` with the error code; the batch never fails as a whole.
- **Endpoints:** `GET /sync/since?group_id=&cursor=`; `POST /sync/changes` **\[idem\]**.
- **Validation:** unknown item types are rejected; evidence documents referenced by `payment_submit` must already be uploaded; items older than 14 days are rejected as `STALE`.
- **Permissions:** same rules as the underlying endpoints.
- **Errors:** per item (for example `POLL_CLOSED`, `ROUND_NOT_OPEN`, `DUPLICATE_PAYMENT_REFERENCE`).
- **Tests:** replay of the same batch, ordering, partial failure, stale items, no leakage of unreadable rows.

### B21 Group closure and final settlement

- **Purpose:** finish the cycle: check everything is settled, produce the final report, lock the records.
- **Logic:** `closure-check` returns a checklist: all rounds closed; all payouts completed; no pending approvals; no unresolved reconciliation; no outstanding arrears (or an explicit acknowledgment note); ledger balance zero (or a residual note describing its disposition). Closing creates an approval `group_close`; on approval the group becomes `completed`, the settlement report (B16) is stored as a document, and members are notified. Archiving moves `completed` to `archived`; archived groups are read-only.
- **Endpoints:** `GET /groups/{id}/closure-check`; `POST /groups/{id}/close` **\[idem\]**; `POST /groups/{id}/archive` **\[idem\]**.
- **Permissions:** O only. **Errors:** `CLOSURE_BLOCKED` (lists failing checks), `APPROVAL_REQUIRED`, `INVALID_STATE_TRANSITION`.
- **Tests:** each failing check blocks closing, residual balance handling, read-only enforcement after archive, settlement report totals.

### B22 Platform admin

- **Purpose:** operate the platform without access to group financial content.
- **Endpoints:** `GET /admin/users` (filters `q`, `status`); `POST /admin/users/{id}/disable`, `POST /admin/users/{id}/enable`; `GET /admin/groups` (name, status, member count, created date); `POST /admin/groups/{id}/suspend` (reason); `GET /admin/stats` (counts only); `GET /admin/feature-flags`, `PATCH /admin/feature-flags/{key}`; `GET /admin/app-config`, `PATCH /admin/app-config/{key}`.
- **Permissions:** `is_platform_admin` and a session at assurance level 2 (multi-factor), otherwise `403 MFA_REQUIRED`. Admin endpoints never return ledger, payment, or member contact data. Every call is audited.
- **Tests:** non-admin denied, MFA enforced, no financial fields in any admin response, audit records written.

## 5. Cross-module consistency checklist

- Every table, column, and enum used above exists in D06; every endpoint above appears once in the web (D04) or mobile (D05) plan, or is documented there as not used by that client.
- Every action that D03 marks **\[idem\]** is called with an `Idempotency-Key` by both clients.
- Every error code the clients branch on is listed in §2.
- Permissions here match the matrix in D07 §3. If a change is needed, change D07 first, then this document, then the clients.
