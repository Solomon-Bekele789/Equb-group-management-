# D06 Database Design and Data Management Plan

Oct 24, 2026 · @solomon

This is the authoritative definition of the data model. Backend (D03), web (D04), and mobile (D05) must match it exactly; if code and this document disagree, this document wins until it is changed through the process in D00 §7. Engine: PostgreSQL 17 on Supabase, schema managed by Alembic.

## 1. Conventions

| Topic | Rule |
| --- | --- |
| Names | Plural `snake_case` tables; singular column names; foreign keys `<table_singular>_id` |
| Primary keys | `id uuid` default `gen_random_uuid()`, except where noted |
| Timestamps | `created_at timestamptz NOT NULL DEFAULT now()`; `updated_at` on mutable tables, maintained by trigger |
| Money | `numeric(14,2)`, `CHECK (amount > 0)` unless stated; currency comes from the group |
| Enumerations | `text` with a `CHECK (col IN (...))` constraint; values listed in §2 |
| Group scope | Every group-owned table has `group_id uuid NOT NULL REFERENCES equb_groups(id)` and an index starting with `group_id` |
| Deletes | `ON DELETE RESTRICT` on all financial tables. No hard deletes of financial, audit, or approval rows. Non-financial rows use `deleted_at` where deletion is allowed |
| Concurrency | Rows edited by several users carry `version int NOT NULL DEFAULT 1`, incremented on each update |
| Row security | RLS enabled on every table with no policies; the API connects as role `app_backend` which is exempt through explicit grants |
| Extensions | `pgcrypto`, `pg_trgm`, `citext` |

## 2. Enumerations (single source for all apps)

| Name | Values |
| --- | --- |
| group\_status | draft, active, suspended, completed, archived |
| contribution\_frequency | weekly, biweekly, monthly, custom\_days |
| schedule\_calendar | gregorian, ethiopian |
| payout\_method | fixed\_rotation, random\_draw |
| membership\_role | owner, treasurer, secretary, member, auditor |
| membership\_status | pending, active, suspended, removed, left |
| round\_status | scheduled, open, closed |
| obligation\_status | open, paid, cancelled |
| payment\_state (derived, not stored) | pending, partial, paid, late, overdue, cancelled |
| payment\_method | cash, bank\_transfer, mobile\_money |
| payment\_status | submitted, verified, rejected, reversed |
| penalty\_type | fixed, percentage |
| penalty\_status | applied, waived |
| payout\_status | pending, approved, completed, cancelled |
| ledger\_type | opening\_balance, contribution, penalty, payout, fee, expense, adjustment, reversal |
| ledger\_direction | in, out |
| expense\_status | pending, posted, rejected |
| reconciliation\_status | balanced, unresolved, resolved |
| approval\_status | pending, approved, rejected, expired, cancelled |
| approval\_action | payout\_approve, ledger\_adjustment, expense\_post, penalty\_waive, payment\_reverse, rule\_change\_apply, member\_remove, round\_close\_override, reconciliation\_accept, group\_close |
| meeting\_status | scheduled, held, cancelled |
| attendance\_status | present, absent, excused |
| rsvp\_status | yes, no, maybe |
| poll\_kind | proposal, poll |
| poll\_status | open, closed, passed, rejected, cancelled |
| vote\_choice (proposals) | yes, no, abstain |
| rule\_change\_status | pending\_application, applied, cancelled |
| notification\_channel | in\_app, push, sms |
| delivery\_status | pending, sent, failed, skipped |
| document\_kind | payment\_evidence, payout\_evidence, expense\_evidence, meeting\_minutes, group\_agreement, receipt\_pdf, report, avatar |
| report\_status | queued, running, done, failed |
| language | en, am |
| calendar\_preference | gregorian, ethiopian |
| device\_platform | android, ios, web |
| notification\_category | contribution\_reminder, contribution\_overdue, payment\_update, receipt, penalty, payout, draw, round\_lifecycle, membership, group\_rules, meeting, announcement, poll, approval, reconciliation, group\_closure |

Payment state rules (computed in one SQL expression and one service function, never in clients): `cancelled` if the obligation is cancelled; `paid` if `verified_amount >= base_amount + penalty_amount`; otherwise `partial` if `verified_amount > 0` and today is on or before `due_on`; `pending` if nothing verified and today is on or before `due_on`; `late` if today is after `due_on` and on or before `grace_ends_on`; `overdue` if today is after `grace_ends_on`. Dates are evaluated in the group’s time zone.

The SQL expression for use in queries (replace `$today` with `CURRENT_DATE AT TIME ZONE g.timezone`):

```sql
CASE
  WHEN o.status = ‘cancelled’ THEN ‘cancelled’
  WHEN o.verified_amount >= o.base_amount + o.penalty_amount THEN ‘paid’
  WHEN o.verified_amount > 0 AND $today <= o.due_on THEN ‘partial’
  WHEN o.verified_amount = 0 AND $today <= o.due_on THEN ‘pending’
  WHEN $today > o.due_on AND $today <= o.grace_ends_on THEN ‘late’
  WHEN $today > o.grace_ends_on THEN ‘overdue’
END AS payment_state
```

A reusable SQL function `fn_payment_state(obligation_status, verified_amount, base_amount, penalty_amount, due_on, grace_ends_on, group_timezone)` must be created in the first migration of Phase 3 (when obligations are introduced) and used by B06, B07, B16, B17, and B18.

## 3. Identity and access tables

| Table | Columns | Constraints and indexes |
| --- | --- | --- |
| users | id uuid PK (equals auth user id); display\_name text NN; email citext; phone text; phone\_verified bool NN default false; language text NN default 'en'; calendar text NN default 'gregorian'; avatar\_document\_id uuid; is\_platform\_admin bool NN default false; disabled\_at; anonymized\_at; created\_at; updated\_at | UQ(email) where not null; UQ(phone) where not null |
| device\_tokens | id; user\_id FK users NN; platform NN; token text NN; app\_version text; last\_seen\_at; revoked\_at; created\_at | UQ(token); index(user\_id) |
| notification\_preferences | user\_id FK NN; category text NN; push bool NN default true; sms bool NN default false; in\_app bool NN default true | PK(user\_id, category) |
| idempotency\_keys | user\_id NN; key text NN; method text; path text; request\_hash text NN; response\_status int; response\_body jsonb; created\_at; expires\_at | PK(user\_id, key); index(expires\_at) |

## 4. Group and membership tables

| Table | Columns | Constraints and indexes |
| --- | --- | --- |
| group\_counters | last\_group\_no int NN default 0 | Single row, locked during group creation. `group_no` is formatted as `EQ-` followed by the counter zero-padded to 6 digits (for example `EQ-000123`). The service locks this row, increments, formats, and assigns `group_no` in the same transaction as group creation. |
| equb\_groups | id; group\_no text NN (generated from `group_counters` as `EQ-NNNNNN`); name text NN (3–80); description text (≤500); status NN default 'draft'; currency char(3) NN default 'ETB'; timezone text NN default 'Africa/Addis\_Ababa'; contribution\_amount numeric(14,2) NN; frequency NN; interval\_days int (custom\_days only, 1–365); schedule\_calendar NN default 'gregorian'; rounds\_total int NN (2–500); start\_date date NN; due\_offset\_days int NN default 0 (days from round opening to due date, 0–30); grace\_days int NN default 0 (0–14); payout\_method NN; created\_by FK users NN; activated\_at; completed\_at; archived\_at; version; created\_at; updated\_at | UQ(group\_no); CHECK(contribution\_amount > 0); CHECK interval\_days present only for custom\_days |
| group\_settings | group\_id PK FK; penalty\_enabled bool NN default false; penalty\_type; penalty\_value numeric(14,2); penalty\_cap numeric(14,2); penalty\_recurring bool default false; allow\_partial\_payments bool NN default true; payout\_requires\_full\_collection bool NN default true; payout\_deduction\_type text NN default 'none' (none, fixed, percentage); payout\_deduction\_value numeric(14,2) default 0; require\_reconciliation\_on\_close bool NN default true; reminder\_days int\[\] NN default {3,1,0}; voting\_required\_for\_rule\_changes bool NN default false; quorum\_percent int NN default 50; approval\_threshold\_percent int NN default 50; allow\_member\_join\_requests bool NN default true; sms\_enabled bool NN default false; version int NN default 1; updated\_by; updated\_at | CHECK percentages 1–100 |
| group\_settings\_history | id; group\_id NN; version int NN; snapshot jsonb NN (group columns plus settings); changed\_by; rule\_change\_id; changed\_at | UQ(group\_id, version) |
| approval\_policies | group\_id NN; action text NN (approval\_action); required\_count int NN default 1 (1–5); approver\_roles text\[\] NN | PK(group\_id, action). Defaults seeded on group creation: required\_count 1 and approver\_roles {owner,treasurer} for every action; group\_close and member\_remove are owner-only |
| memberships | id; group\_id NN; user\_id FK users (null until the person has an account); member\_no int NN; display\_name text NN; phone text; role NN default 'member'; status NN default 'pending'; payout\_position int; joined\_at; left\_at; status\_reason text; invited\_by; claimed\_at; version; created\_at; updated\_at | UQ(group\_id, member\_no); UQ(group\_id, user\_id) where user\_id is not null; UQ(group\_id, payout\_position) where not null (deferrable); index(user\_id) |
| invitations | id; group\_id NN; code text NN; created\_by NN; role\_on\_join text NN default 'member'; membership\_id (claim a pre-registered member); expires\_at; max\_uses int; use\_count int NN default 0; revoked\_at | UQ(code) |
| join\_requests | id; group\_id NN; user\_id NN; invitation\_id; message text; status NN default 'pending' (pending, approved, rejected); decided\_by; decided\_at; created\_at | UQ(group\_id, user\_id) where status = 'pending' |
| draws | id; group\_id NN; executed\_by NN; executed\_at NN; result jsonb NN (ordered membership ids); result\_hash text NN; created\_at | UQ(group\_id) (one executed draw per group) |

## 5. Contribution and money tables

| Table | Columns | Constraints and indexes |
| --- | --- | --- |
| contribution\_rounds | id; group\_id NN; round\_no int NN; status NN default 'scheduled'; opens\_on date NN; due\_on date NN; grace\_ends\_on date NN; recipient\_membership\_id FK; rules\_snapshot jsonb; opened\_at; closed\_at; closed\_by; close\_override bool NN default false; version | UQ(group\_id, round\_no); index(group\_id, status, opens\_on) |
| contribution\_obligations | id; group\_id NN; round\_id NN; membership\_id NN; base\_amount numeric(14,2) NN; penalty\_amount numeric(14,2) NN default 0; verified\_amount numeric(14,2) NN default 0; status NN default 'open'; due\_on date NN; grace\_ends\_on date NN; paid\_at; version; created\_at; updated\_at | UQ(round\_id, membership\_id); CHECK(verified\_amount >= 0); index(group\_id, membership\_id); index(group\_id, status, due\_on) |
| payments | id; group\_id NN; obligation\_id NN; membership\_id NN; amount numeric NN; principal\_amount numeric default 0; penalty\_amount numeric default 0; method NN; paid\_on date NN; reference text; status NN default 'submitted'; submitted\_by NN (user); recorded\_for\_member bool NN (true when an officer recorded it); verified\_by; verified\_at; rejected\_by; rejected\_at; rejection\_reason text; reversed\_at; note text; version; created\_at; updated\_at | UQ(group\_id, method, reference) where reference is not null and status in ('submitted','verified'); CHECK(principal\_amount + penalty\_amount = amount when verified); reference required when method is not cash (enforced in service and CHECK); index(obligation\_id); index(group\_id, status, created\_at) |
| receipts | id; group\_id NN; payment\_id NN; receipt\_no text NN; issued\_at NN; issued\_by NN | UQ(payment\_id); UQ(group\_id, receipt\_no) |
| receipt\_counters | group\_id PK; last\_no int NN | Locked row increments inside the verification transaction |
| penalties | id; group\_id NN; obligation\_id NN; period\_key text NN; type NN; rule\_value numeric NN; amount numeric NN; reason text; status NN default 'applied'; applied\_at NN; waived\_by; waived\_at; waived\_reason text; approval\_request\_id | UQ(obligation\_id, period\_key) prevents the job from applying twice |
| payouts | id; group\_id NN; round\_id NN; recipient\_membership\_id NN; gross\_amount numeric NN; deduction\_amount numeric NN default 0; net\_amount numeric NN; status NN default 'pending'; prepared\_by NN; approved\_at; approval\_request\_id; paid\_on date; reference text; completed\_by; completed\_at; note; version; created\_at; updated\_at | UQ(round\_id) where status <> 'cancelled'; CHECK(net\_amount = gross\_amount - deduction\_amount) |
| expenses | id; group\_id NN; title text NN; category text; amount numeric NN; incurred\_on date NN; payee text; method NN; status NN default 'pending'; requested\_by NN; decided\_by; decided\_at; decision\_note; ledger\_entry\_id; approval\_request\_id; created\_at | index(group\_id, status) |
| ledger\_counters | group\_id PK; last\_entry\_no bigint NN; last\_hash text NN | Row locked for every ledger insert |
| ledger\_entries | id; group\_id NN; entry\_no bigint NN; type NN; direction NN; amount numeric(14,2) NN; method NN; occurred\_on date NN; round\_id; membership\_id; payment\_id; payout\_id; expense\_id; penalty\_id; reverses\_entry\_id FK ledger\_entries; reference text; memo text; created\_by NN; created\_at; prev\_hash text NN; entry\_hash text NN | UQ(group\_id, entry\_no); UQ(reverses\_entry\_id) where not null (an entry is reversed at most once); BEFORE UPDATE or DELETE trigger raises an exception; index(group\_id, occurred\_on); index(payment\_id); index(payout\_id) |
| reconciliations | id; group\_id NN; as\_of date NN; round\_id; ledger\_balance numeric NN; counted\_total numeric NN; difference numeric NN; status NN; note text; created\_by NN; resolved\_by; resolved\_at; resolution\_entry\_id; approval\_request\_id; created\_at | index(group\_id, as\_of) |
| reconciliation\_lines | reconciliation\_id NN; method NN; ledger\_amount numeric NN; counted\_amount numeric NN | PK(reconciliation\_id, method) |

Ledger rules: a balance is `SUM(amount)` of `in` entries minus `out` entries; it is never stored on another table. `entry_hash = sha256(prev_hash || canonical JSON of the entry fields)`, computed under the `ledger_counters` row lock. A nightly job recomputes the chain and alerts on any mismatch.

## 6. Approval, communication, and platform tables

| Table | Columns | Constraints and indexes |
| --- | --- | --- |
| approval\_requests | id; group\_id NN; action NN; subject\_type text NN; subject\_id uuid NN; payload jsonb NN; payload\_hash text NN; requested\_by NN; status NN default 'pending'; required\_count int NN; reason text; expires\_at NN (default 7 days); executed\_at; result jsonb; created\_at | index(group\_id, status); index(subject\_type, subject\_id) |
| approval\_decisions | request\_id NN; decider\_user\_id NN; decision text NN (approve, reject); comment; decided\_at NN | PK(request\_id, decider\_user\_id); CHECK decider is not the requester (enforced in service and by trigger) |
| announcements | id; group\_id NN; author\_id NN; title NN; body NN; pinned bool NN default false; notify bool NN default true; published\_at NN; deleted\_at; created\_at; updated\_at | index(group\_id, published\_at desc) |
| announcement\_comments | id; announcement\_id NN; author\_id NN; body NN; hidden\_by; hidden\_at; created\_at | index(announcement\_id) |
| meetings | id; group\_id NN; title NN; agenda text; scheduled\_at timestamptz NN; duration\_min int; location text; online\_url text; status NN default 'scheduled'; minutes text; minutes\_updated\_by; created\_by NN; version; created\_at; updated\_at | index(group\_id, scheduled\_at) |
| meeting\_attendance | meeting\_id NN; membership\_id NN; rsvp text; status text; recorded\_by | PK(meeting\_id, membership\_id) |
| meeting\_decisions | id; meeting\_id NN; text NN; poll\_id; created\_by NN; created\_at |  |
| polls | id; group\_id NN; kind NN; title NN; description text; status NN default 'open'; opens\_at NN; closes\_at NN; quorum\_percent int NN (copied from settings at creation); threshold\_percent int NN; eligible\_count int NN; rule\_change\_id; result jsonb; result\_reason text; created\_by NN; closed\_at; created\_at | index(group\_id, status, closes\_at) |
| poll\_options | id; poll\_id NN; label NN; sort int NN | UQ(poll\_id, sort) |
| votes | poll\_id NN; membership\_id NN; choice text; option\_id; cast\_at NN; changed\_at | PK(poll\_id, membership\_id) |
| rule\_changes | id; group\_id NN; poll\_id; proposed\_by NN; changes jsonb NN; status NN default 'pending\_application'; effective\_from\_round\_no int; applied\_by; applied\_at; created\_at |  |
| notifications | id; user\_id NN; group\_id; category text NN; type text NN; template\_key text NN; params jsonb NN; dedupe\_key text; read\_at; created\_at | UQ(user\_id, dedupe\_key) where not null; index(user\_id, created\_at desc) |
| notification\_deliveries | id; notification\_id NN; channel NN; status NN default 'pending'; attempts int NN default 0; last\_error text; provider\_ref text; next\_attempt\_at; sent\_at | index(status, next\_attempt\_at) |
| documents | id; group\_id; kind NN; storage\_path text NN; original\_name text; mime text NN; size\_bytes int NN; sha256 text NN; uploaded\_by NN; created\_at; deleted\_at | UQ(storage\_path) |
| document\_links | document\_id NN; entity\_type text NN; entity\_id uuid NN | PK(document\_id, entity\_type, entity\_id); index(entity\_type, entity\_id) |
| report\_jobs | id; group\_id NN; requested\_by NN; type text NN; params jsonb NN; format text NN (json, pdf, xlsx); status NN default 'queued'; document\_id; error text; created\_at; finished\_at |  |
| audit\_logs | id bigserial PK; group\_id; actor\_user\_id; actor\_role text; action text NN; entity\_type text NN; entity\_id uuid; before jsonb; after jsonb; ip inet; user\_agent text; request\_id text; created\_at | Append-only trigger; index(group\_id, created\_at desc); index(entity\_type, entity\_id) |
| feature\_flags | key PK; enabled bool NN; config jsonb |  |
| app\_config | key PK; value jsonb NN | Holds `min_mobile_version`, `maintenance_message` |

## 7. Relationships

- `equb_groups` 1 to 1 `group_settings`; 1 to many `memberships`, `contribution_rounds`, `approval_policies`, `invitations`, `ledger_entries`, `announcements`, `meetings`, `polls`, `documents`.
- `memberships` many to 1 `users` (optional until claimed). A person has one membership per group and can have different roles in different groups.
- `contribution_rounds` 1 to many `contribution_obligations` (one per active member including the recipient) and 0 or 1 active `payouts`.
- `contribution_obligations` 1 to many `payments` and 1 to many `penalties`.
- `payments` 1 to 0 or 1 `receipts`; each verified payment produces 1 or 2 `ledger_entries` (contribution, and penalty when a penalty share exists).
- `payouts` produce 1 `ledger_entries` row of type `payout` when completed (and 1 of type `fee` when a deduction applies).
- `approval_requests` 1 to many `approval_decisions`; subject is addressed by `subject_type` and `subject_id` (payout, expense, penalty, payment, rule\_change, membership, round, reconciliation, group).
- `polls` 1 to many `poll_options` and `votes`; a passed rule proposal links to one `rule_changes` row.
- `documents` attach to any entity through `document_links`.

## 8. Data integrity rules

Enforced by the database where possible, and always by the service layer.

| Rule | Enforcement |
| --- | --- |
| One payout per round | Partial unique index on `payouts(round_id)` where status is not cancelled |
| One obligation per member per round | Unique `(round_id, membership_id)` |
| One payment reference per method per group (active payments) | Partial unique index on `payments` |
| Ledger and audit rows are immutable | Triggers raise on UPDATE and DELETE |
| An entry is reversed at most once | Unique `reverses_entry_id` |
| Verified payments cannot be edited | Trigger blocks changes to amount, method, reference, obligation, and paid\_on once status is `verified`; only the transition to `reversed` is allowed |
| `obligations.verified_amount` equals the sum of verified payments | Updated in the same transaction as the payment; nightly job recomputes and alerts on drift |
| Ledger hash chain is intact | Computed under row lock; nightly verification |
| Requester cannot approve own request | Trigger on `approval_decisions` |
| Payout position unique per group and within 1 to `rounds_total` | Deferrable unique constraint and CHECK |
| Group status changes follow the allowed transitions (D03 B03) | Service layer; CHECK that `activated_at`, `completed_at`, `archived_at` match status |
| Obligations and rounds are created only for groups in `active` status | Service layer |
| Closed rounds are locked | Service layer rejects changes to a closed round’s obligations except payments to arrears and reversals |
| Amounts are positive; amounts and counts are within limits | CHECK constraints |
| Receipt numbers are gapless per group | `receipt_counters` row lock |

## 9. Indexes

Beyond primary keys and the indexes listed with each table:

- `memberships(group_id, status)`, `memberships(group_id, role)`
- `payments(group_id, membership_id, created_at desc)`
- `ledger_entries(group_id, type, occurred_on)`, `ledger_entries(group_id, round_id)`
- `notifications(user_id, read_at)`
- Search: `gin (display_name gin_trgm_ops)` on `memberships`; `gin (reference gin_trgm_ops)` on `payments` and `ledger_entries`; `gin (title gin_trgm_ops)` on `announcements`, `meetings`, `polls`; `gin (original_name gin_trgm_ops)` on `documents`.
- Add further indexes only after `EXPLAIN` evidence from a slow query; record them in the migration message.

## 10. Migrations and seed data

- Alembic, one linear history, files named `YYYYMMDDHHMM_<slug>.py`. Every migration has a tested downgrade for development; production uses forward-only fixes.
- Order of the first migrations: extensions and helper functions (`set_updated_at`); users and devices; groups and settings; memberships and invitations; rounds and obligations; payments, receipts, penalties; payouts; ledger with triggers; expenses and reconciliations; approvals; communication; polls; notifications; documents; reports; audit; platform tables.
- Reference data (default approval policies, default notification categories, feature flags, `app_config`) is seeded by an idempotent script, not in migrations.
- Development seed: one active demo group with five members in each role, three rounds, mixed payment states, one pending payout approval.
- Each migration runs in CI on an empty database and on a copy of the previous release’s schema.
- Generate the ERD in CI (SchemaSpy or equivalent) and publish it to `docs/erd/`.

## 11. Audit trail

- Application-level audit through one `AuditService.record(...)` call inside the same transaction as the change, so a change and its audit record commit or roll back together.
- Audited actions (minimum): group create and status changes; settings changes; membership create, role change, suspend, remove; invitation create and revoke; join-request decisions; draw execution; round open, close, override; payment submit, verify, reject, reverse; penalty apply and waive; payout prepare, approve, complete, cancel; ledger adjustments and reversals; expenses; reconciliations; approval requests and decisions; rule changes; announcements and meeting minutes edits; document upload and delete; report generation; login of platform admins; user disable and enable.
- Stored: actor, role, action, entity, before and after (sensitive fields redacted), IP, user agent, request id.
- Visible to owner and auditor in the group; platform admins see only platform-level actions.

## 12. Backup and recovery

| Item | Plan |
| --- | --- |
| Database | Supabase point-in-time recovery enabled on production; plus a nightly encrypted `pg_dump` to storage in a separate account and region; keep 30 daily and 12 monthly dumps |
| File storage | Nightly copy of the storage buckets to a separate bucket; keep 30 days |
| Targets | RPO 15 minutes with point-in-time recovery, 24 hours worst case from dumps; RTO 4 hours |
| Restore drill | Quarterly: restore the latest dump into a clean project, run integrity checks (ledger chain, obligation sums, row counts), record the result in `docs/runbooks/restore-drill.md` |
| Access | Backups are encrypted; restore rights limited to two named operators |
| Details | Procedures and schedules are in D09 §7 |

## 13. Data retention and privacy

| Data | Retention |
| --- | --- |
| Financial records (payments, receipts, payouts, ledger, expenses, reconciliations, approvals) | Life of the group plus 7 years (confirm with legal advice) |
| Audit logs | Same as financial records |
| Group documents and evidence | Same as the record they are linked to |
| Announcements, meetings, polls, votes | Life of the group plus 2 years |
| Notifications | 180 days |
| Notification deliveries | 90 days |
| Idempotency keys | 48 hours |
| Device tokens | Revoked on sign-out; removed after 90 days without use |
| Report job files | 30 days |
| Orphaned uploads (not linked) | 7 days |
| Application logs | 30 days (error tracking 90 days) |

Account deletion: the user profile is anonymized (`display_name` becomes “Deleted user”, contact fields cleared, `anonymized_at` set). Memberships and financial history stay because other members need accurate records. A user cannot delete their account while they are the only owner of an active group.

Personal data is limited to name, phone, email, and optional profile picture. Exports of a member’s own data are available from the profile page. Confirm legal obligations before the pilot (D02 §14).
