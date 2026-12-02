# D10 Phased Implementation Roadmap

Oct 24, 2026 · @solomon

This is the single source of truth for what is built in which order. D01 §1 says "Build only what the current phase (D10) lists." D03 §3 assigns each backend module to a phase defined here. D04 and D05 map their screens to phases here. When the master project plan's section 10 conflicts with this document on build order, scope, or timing, this document governs.

## 1. Purpose and reading guide

Every task, every pull request, and every sprint belongs to exactly one phase. A phase ships only when its exit criteria are met. Work from a later phase is not started early unless the phase detail below explicitly allows pre-work (such as defining API contracts one phase ahead so clients can begin).

Phases are numbered 0 through 12. Phases 0 through 9 deliver features; phases 10 through 12 are integration, hardening, and release. The master plan's broader phases (0 through 7) map to these through the milestone table in §6.

Dependencies between backend modules are defined in D03 §3. This document layers on the web and mobile work that accompanies each backend module and adds cross-cutting tasks (infrastructure, i18n, tests, documentation).

Approximate total: 33 to 40 weeks for one to two developers working at a steady pace. Two developers working on backend and frontend in parallel can compress phases 2 through 9 by overlapping client work with the backend of the same phase (see §4).

## 2. Timeline overview

| Phase | Name | Duration | Backend | Web | Mobile | Milestone |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | Discovery and rules | 2 w | — | — | — | Rules document signed off |
| 1 | Foundation and database | 2–3 w | B01, B02 | Auth pages, app shell | Auth pages, app shell | Repo, CI, auth working |
| 2 | Groups core | 2–3 w | B03, B04, B19 | Group CRUD, members, invites, audit | Group switcher, group detail, join flow | Group created and members invited end to end |
| 3 | Rounds and payout order | 2 w | B05, B06, B18 (basic) | Payout order, draw, rounds, obligations, basic dashboard | Schedule, my obligations, basic dashboard | A full round opens with obligations |
| 4 | Payments and documents | 3 w | B07, B15, B10 (ledger writes only) | Payment recording, verification, receipts, documents, ledger read | Submit payment with photo, payment status, receipts, documents | Payment verified and ledger entry created |
| 5 | Approvals, penalties, payouts | 2–3 w | B11, B08, B09 | Approval inbox, penalties, payout workflow | Approvals, penalty view, payout details | Full cycle: collect → verify → approve → pay out |
| 6 | Ledger completion and reports | 2–3 w | B10 (rest), B16 | Expenses, reconciliation, adjustments, reports, exports | Cashbook summary, own statement | M1: every backend module works, full cycle in Swagger |
| 7 | Communication | 2 w | B13, B14 | Announcements, meetings, polls, votes, rule changes | Announcements, meetings, voting | Meetings and rule changes working |
| 8 | Notifications, search, dashboards | 2 w | B12, B17, B18 (full) | Notification center, search, full dashboard | Push notifications, in-app list, search, full dashboard | All features functional |
| 9 | Offline, closure, admin | 2–3 w | B20, B21, B22 | Platform admin console, closure flow | Offline mode, sync, closure flow | M2/M3: web and mobile feature-complete |
| 10 | Integration and polish | 3 w | SMS gateway, job tuning | Export polish, accessibility, Amharic review | Compression, offline polish, Amharic review | M4: all integrated, i18n complete |
| 11 | Hardening and pilot | 3–4 w | Security review, load tests | Bug fixes, performance | Bug fixes, performance | M5: pilot complete, release candidate |
| 12 | Deployment and release | 2 w | Production setup | Production deploy | Store submissions | M6: production release |

## 3. Phase details

### Phase 0: Discovery and rules (2 weeks)

No code is written in this phase.

**Tasks:**

- [ ] Interview two to three real Equb organizers and document their rules (master plan §14.2)
- [ ] Finalize: payout amount rules (full pool vs fee vs reserve)
- [ ] Finalize: partial payment rules and lateness treatment
- [ ] Finalize: penalty calculation rules and waiver authority
- [ ] Finalize: what happens when a paid-out member stops contributing
- [ ] Finalize: shared shares and multiple shares rules
- [ ] Finalize: payout approval authority (owner, treasurer, or both)
- [ ] Decide: is this a portfolio project, free tool, or commercial product (affects legal, hosting, support)
- [ ] Decide: priority notification channels (push, SMS, or both)
- [ ] Decide ADR-006: SMS gateway selection (Ethiopian-reachable provider)
- [ ] Write the complete role and permission matrix (feeds D07 §3)
- [ ] Draw wireframes for all modules (paper or Figma, both languages)
- [ ] Draw the full ERD and review against D06 and the business rules in D03
- [ ] Write `docs/open-questions.md` and close or defer every item
- [x] Create `docs/adr/` directory with ADR-001 through ADR-005 (already decided in D02 §15) and ADR-006

**Exit criteria:**

- All 8 open questions from the master plan §14.2 have written answers
- Role and permission matrix reviewed and consistent with D07 §3
- ERD matches D06 tables
- ADR-006 decided
- Wireframes cover every module listed in the master plan §3

---

### Phase 1: Foundation and database (2–3 weeks)

**Backend tasks:**

- [ ] Initialize monorepo structure per D02 §4 (apps/, services/, packages/, infra/, docs/)
- [x] Set up Python environment: `uv`, Python 3.13, `pyproject.toml`, Ruff, mypy strict (D01 §9.1)
- [x] Create `services/api/app/core/`: config, database engine, session dependency, JWT verification with cached JWKS (B01)
- [x] Implement `current_user`, `require_member`, `require_role` dependencies (B01)
- [x] Implement request-id middleware, global exception handlers, error model per D03 §2 (B01)
- [x] Implement idempotency store using `idempotency_keys` table (B01)
- [x] Implement keyset pagination helper (B01)
- [x] Implement `AuditService` (B01)
- [x] Implement injectable clock, money utilities (Decimal, quantize, split), rate limiter (B01)
- [x] Set up structured logging with structlog and Sentry integration (B01)
- [x] Create `GET /health`, `GET /ready`, `GET /app-config` endpoints (B01)
- [ ] Set up Alembic; write initial migrations in the order from D06 §10: extensions, helpers, users, devices, groups, settings, memberships, invitations, rounds, obligations, payments, receipts, penalties, payouts, ledger, expenses, reconciliations, approvals, communication, polls, notifications, documents, reports, audit, platform tables
- [x] Write idempotent seed script: reference data (default approval policies, notification categories, feature flags, app_config) per D06 §10
- [x] Write development seed: one demo group, five members in each role, three rounds, mixed states (D06 §10)
- [ ] Implement B02 Auth and users: `GET /me`, `PATCH /me`, `GET /me/groups`, device registration, notification preferences, avatar upload, `DELETE /me`, user provisioning from token claims
- [x] Write `Makefile` targets: `db-up`, `api-install`, `migrate`, `seed`, `api-dev`, `worker-dev`, `gen`, `test`, `lint`
- [x] Set up Docker Compose for local development (API, worker, local Supabase) per D09 §3

**Web tasks:**

- [ ] Initialize React app with Vite, TypeScript strict, pnpm (D02 §2)
- [ ] Set up ESLint, Prettier, Tailwind CSS with design tokens (D01 §3), Radix UI
- [x] Configure React Router with route-level guards, TanStack Query, React Hook Form, Zod
- [x] Set up i18next with `packages/i18n/en.json` and `am.json`, ICU message format (D01 §8)
- [x] Build app shell: top bar (group switcher, search, notifications, profile), sidebar, responsive layout (D01 §6)
- [x] Build shared components from D01 §5: AppButton, AppTextField, AppSelect, MoneyInput, MoneyText, DateField (with Ethiopian calendar), StatusBadge, DataTable, StatCard, PageHeader, EmptyState, ErrorState, LoadingSkeleton, ForbiddenState, ConfirmDialog, FileUploadField, RoleGuard, Toast, LanguageSwitcher, CalendarSwitcher
- [x] Build auth pages: login, register, password reset, phone verification (B02)
- [x] Set up API client layer: generated typed client from `openapi.json`, auth token interceptor, idempotency key interceptor, error handler mapping `code` to i18n keys
- [x] Set up Sentry integration

**Mobile tasks:**

- [ ] Initialize Flutter app, pin version with fvm (D02 §2)
- [ ] Set up Dart analyzer strict rules, Riverpod, go_router, Dio ApiClient (D01 §9.3)
- [ ] Set up Flutter intl with generated ARB files from `packages/i18n/`
- [ ] Build app shell: bottom navigation (5 items max), safe-area padding, tablet two-pane from 600 dp (D01 §6)
- [ ] Build shared widgets from D01 §5: AppButton, AppTextField, MoneyText, DateField (Ethiopian calendar), StatusBadge, ListTile and Card patterns, PageHeader
- [ ] Build auth pages: login, register, password reset, biometric unlock (local_auth)
- [ ] Set up Dio interceptors: auth token, error mapping, retry with backoff, connectivity check
- [ ] Set up secure token storage (Keychain/Keystore), Sentry, firebase_messaging skeleton

**Shared tasks:**

- [x] Create `packages/contracts/`: `openapi.json` snapshot, `test-vectors/calendar.json` with the 5 vectors from D01 §8
- [x] Create `packages/design-tokens/tokens.json` and generators for CSS variables and Dart ThemeData (D01 §3)
- [x] Create `packages/i18n/en.json` and `am.json` with shared keys for auth, common terms, errors, statuses
- [x] Set up GitHub Actions `ci.yml`: lint, type check, unit tests, OpenAPI diff, i18n completeness (D09 §6.1)
- [ ] Write `.env.example` files for API, web, and mobile (D09 §5)
- [x] Decide ADR-007: mobile cache encryption approach
- [x] Decide ADR-008: container host confirmation (Fly.io)
- [x] Decide ADR-009: Ethiopian calendar library vs in-house converter (test against shared vectors)
- [ ] Decide ADR-010: Supabase region (measure latency from Addis Ababa)

**Tests required:**

- [x] B01: token validation (expired, wrong audience, bad signature), idempotency replay and conflict, pagination cursors, money rounding vectors, error shape contract (D08 §2.1, §2.2)
- [ ] B02: provisioning, disabled user, delete blocked for sole owner, preference defaults, export contains no other user's data (D08 §2.1, §2.2)
- [x] Web: auth flow component tests (D08 §2.6)
- [ ] Mobile: auth flow widget tests (D08 §2.8)
- [ ] Ethiopian calendar converter against all 5 test vectors on both clients (D08 §2.11)

**Exit criteria:**

- `make api-dev` serves `/health`, `/ready`, `/docs`
- `make web-dev` shows login page in English and Amharic
- `make mobile-run` shows login page with biometric option
- All CI checks pass
- Auth flow works end to end: register via Supabase → login → JWT verified by API → `/me` returns profile
- ADR-007 through ADR-010 decided

---

### Phase 2: Groups core (2–3 weeks)

**Backend tasks:**

- [x] Implement B03 Groups and settings: `POST /groups`, `GET/PATCH /groups/{id}`, settings CRUD, approval policies, lifecycle actions (activate with all preconditions, suspend, resume, archive), round date generation for all frequencies and both calendars including Pagume clamping, `group_settings_history` versioning
- [ ] Implement B04 Memberships: register, invite, join request flow, claim, suspend, reinstate, remove (with approval), replace (with arrears transfer option), role change with owner/treasurer minimum guard
- [x] Implement B19 Audit log reads: `GET /groups/{id}/audit-logs` with filters, redaction of sensitive fields

**Web tasks:**

- [x] Group create page: wizard form with fields from D06 §4 (name, description, amount, frequency, start date, rounds, payout method, currency, timezone)
- [x] Group detail page: info, settings tab (editable in draft, read-only after activation), lifecycle action buttons (activate, suspend, resume, archive) with confirmation dialogs
- [x] Group settings page: all `group_settings` fields, approval policies editor
- [x] Member list page: DataTable with status/role filters, search, phone visibility by role
- [x] Member detail page: profile, financial summary tab, role management, suspend/reinstate/remove actions
- [x] Invitation management: create invitation, list active invitations, revoke
- [x] Join request list: approve/reject with comment
- [x] Audit log viewer: filterable table (actor, action, entity, date range)

**Mobile tasks:**

- [ ] Group switcher: list user's groups with role badges, switch active group
- [ ] Group detail: info card, member count, status, settings (read-only for members)
- [ ] Member list: searchable list with role and status badges
- [ ] Join flow: enter invitation code, preview group, request to join
- [ ] Invitation sharing: generate and share invitation link

**Tests required:**

- [ ] B03: each activation precondition failing, date generation for all frequencies in both calendars (Pagume, month-end clamping), immutability after activation, default policy seeding (D08 §2.1, §2.2)
- [ ] B04: claim flow, replacement with and without arrears transfer, last-owner protection, member limit, phone visibility per role, invitation expiry and reuse (D08 §2.1, §2.2)
- [ ] B19: every audited action produces a record, append-only, unauthorized roles rejected (D08 §2.2)
- [ ] Permission matrix tests for B03 and B04 endpoints: every role tested (D08 §6)
- [ ] Cross-group isolation: resource from group A returns 404 for group B member (D08 §6)

**Exit criteria:**

- A user can create a group, configure settings, invite members, accept join requests, and activate the group
- All five roles tested against group and member endpoints
- Audit log records every group and membership action
- Round dates generated correctly for weekly, biweekly, monthly, and custom_days in both calendars

---

### Phase 3: Rounds and payout order (2 weeks)

**Backend tasks:**

- [x] Implement B05 Payout order and draws: `PUT /groups/{id}/payout-order`, `POST /groups/{id}/draw`, uniqueness and completeness validation, cryptographic shuffle with SHA-256 hash, blocked after activation
- [ ] Implement B06 Rounds and obligations: `open_due_rounds` job (every 10 minutes), rules snapshot on open, one obligation per active/suspended member, closing with payout and reconciliation checks, override path, payment state derivation
- [x] Implement B18 Dashboard (basic): `GET /groups/{id}/dashboard` with officer view (total/active members, expected/collected current round, next payout) and member view (own next due, own outstanding, own payout turn); `GET /me/overview`

**Web tasks:**

- [x] Payout order page: drag-and-drop list for fixed rotation, draw button for random draw, result display with hash
- [x] Round list page: DataTable with status, dates, totals, recipient
- [x] Round detail page: obligation list with payment states, dates, amounts; open/close action buttons
- [x] Schedule page: timeline view of all rounds with recipients and dates
- [ ] Obligation detail: member, amounts (base, penalty, verified), status, due date, grace end
- [x] Basic dashboard: stat cards (members, expected, collected, balance, next payout), next deadlines list, recent activity

**Mobile tasks:**

- [ ] Schedule screen: vertical timeline of rounds with recipient names and dates
- [ ] My obligations screen: list of current and upcoming obligations with status badges, amounts, due dates
- [ ] Obligation detail: amounts, status, due date, action to submit payment (navigates to payment in Phase 4)
- [ ] Basic dashboard: stat cards (own outstanding, next due, payout turn), next payout info

**Tests required:**

- [ ] B05: uniqueness and completeness, draw once only, hash matches stored order, statistical sanity over many shuffles, blocked after activation (D08 §2.1)
- [ ] B06: job idempotency (no duplicates), snapshot immutability, timezone boundaries around midnight, derived payment states for every date case, closing rules, override path (D08 §2.1, §2.2)
- [ ] B18: totals match, role-based response shapes, empty group, performance on seed dataset (D08 §2.1)

**Exit criteria:**

- A group can be activated with fixed rotation or random draw
- Rounds open automatically on schedule and create obligations
- Dashboard shows correct totals
- Payment states derive correctly based on dates and amounts

---

### Phase 4: Payments and documents (3 weeks)

**Backend tasks:**

- [x] Implement B07 Payments and receipts: submit, record for another, verify with row lock (obligation lock, principal/penalty split, ledger entry via B10, receipt numbering via receipt_counters, separation of duties), reject, withdraw, reverse (with approval), receipt PDF endpoint
- [x] Implement B15 Documents and files: multipart upload with size and magic-byte validation, SHA-256, private bucket storage, signed URL downloads, document linking, scheduled cleanup of orphaned uploads, avatar upload
- [x] Implement B10 Ledger writes only: `LedgerService.post(...)` with `ledger_counters` row lock, entry_no assignment, hash chain computation, opening balance endpoint. Do NOT implement adjustments, expenses, or reconciliation yet (those depend on B11 approvals)

**Web tasks:**

- [x] Payment list page: DataTable with status, round, member, method, date filters
- [x] Record payment form: amount, method, paid_on, reference, note, evidence upload
- [x] Verification workflow: payment detail with evidence viewer, verify/reject buttons with confirmation, separation-of-duties guard in UI
- [x] Receipt view: receipt detail with PDF download link
- [x] Document list page: filter by kind, file previews
- [x] Document upload: drag-and-drop with progress, type/size validation before upload
- [x] Ledger view (read-only): DataTable of entries with type, direction, amount, method, date, reference; cashbook summary with opening/in/out/closing
- [x] Opening balance form: amount, method (available only before first payment)

**Mobile tasks:**

- [ ] Submit payment screen: amount, method selector, paid_on date picker, reference field, note, camera/gallery evidence upload with compression to under 2 MB
- [ ] My payments list: status badges, amounts, dates
- [ ] Payment detail: full detail with evidence thumbnail, receipt link
- [ ] Receipt screen: receipt detail, share/save PDF
- [ ] Document browser: list by kind, thumbnail previews, download via signed URL

**Tests required:**

- [ ] B07: concurrent verification (one succeeds), partial payments across submissions, penalty allocation, duplicate reference, gapless receipt numbering under concurrency, reversal restoring balances, property tests (ledger sum = verified payments sum) (D08 §2.1, §2.2, §2.3, §2.4)
- [ ] B15: type spoofing, oversize, cross-group access, signed URL expiry, locked deletion (D08 §2.2, §6)
- [ ] B10: hash chain verification, concurrent postings produce contiguous entry_no (D08 §2.3, §2.4)
- [ ] Security: self-verification blocked, cross-group file access denied (D08 §6)

**Exit criteria:**

- A member can submit a payment with evidence; an officer can verify it; a receipt is issued; a ledger entry is created
- Hash chain is intact after multiple verifications
- Evidence files upload, store privately, and serve via signed URLs
- Receipt numbers are gapless even under concurrent verification
- Property tests pass: ledger sum always equals sum of verified payments

---

### Phase 5: Approvals, penalties, payouts (2–3 weeks)

**Backend tasks:**

- [x] Implement B11 Approvals: registry of validators and executors, `approval_requests` creation with payload hash, eligible decider resolution, decide flow (one rejection rejects, required_count approvals approve), executor runs in same transaction with re-validation and hash check, expiry job
- [x] Implement B08 Penalties: `apply_penalties` daily job (group timezone 00:30), fixed and percentage calculation, period_key uniqueness (once vs recurring weekly), cap enforcement, increment obligation penalty_amount, waiver with approval
- [x] Implement B09 Payouts: preview (gross, deduction, net), prepare with preconditions (round open, recipient active, collection complete if required, sufficient funds, no active payout), approval via B11, complete with evidence and ledger entries (payout + fee), cancel and re-prepare

**Web tasks:**

- [x] Approval inbox: list pending approvals across groups, filter by group and action type
- [x] Approval detail: payload summary, requester info, decide buttons (approve with optional comment, reject with required comment)
- [x] Penalty list page: DataTable with status, round, member filters; waiver request button
- [x] Penalty waiver flow: reason field (10+ characters), creates approval request
- [ ] Payout preview: gross, deduction breakdown, net amount display
- [x] Payout prepare: confirmation dialog showing amounts, creates approval request
- [x] Payout detail page: status, amounts, evidence, approve/complete/cancel actions
- [x] Payout complete form: paid_on, method, reference, evidence upload

**Mobile tasks:**

- [ ] Pending approvals screen: list of items awaiting user's decision
- [ ] Approval detail: summary, approve/reject with comment
- [ ] Penalty list: own penalties with status, amount, obligation link
- [ ] Payout schedule: upcoming payouts with recipient and expected amounts
- [ ] Payout detail: status, amounts, evidence thumbnails

**Tests required:**

- [ ] B11: self-approval blocked (service and trigger), multi-approver counts, expiry, executor failure path, payload tamper detection, concurrent decisions (D08 §2.1, §2.2, §2.4, §6)
- [ ] B08: job idempotency (no duplicate period), cap enforcement, fixed vs percentage rounding, recurring periods, waiver of partly paid penalty, obligation fully paid after waiver (D08 §2.1, §2.3)
- [ ] B09: double-prepare race (one wins), duplicate completion, ineligible recipient, insufficient funds, deduction math, cancel and re-prepare, ledger entries and hash chain after completion (D08 §2.1, §2.3, §2.4)
- [ ] Full cycle end-to-end test: create group → activate → open round → submit payment → verify → approve payout → complete payout (D08 §2.7)

**Exit criteria:**

- A complete Equb cycle runs end to end: collect, verify, apply penalties, approve payout, pay out
- Approval flow works with separation of duties enforced at every step
- Penalties apply automatically on schedule and respect caps
- Payout amounts are computed server-side and match expectations
- **Milestone candidate: all core financial features working**

---

### Phase 6: Ledger completion and reports (2–3 weeks)

**Backend tasks:**

- [x] Implement B10 remainder: adjustments (with approval `ledger_adjustment`), expenses (submit, approval `expense_post`, posting, cancel), reconciliation (enter counted amounts, compute difference, resolve via adjustment or acceptance approval)
- [x] Implement B16 Reports and exports: collection report, outstanding report, payout history, cashbook report, punctuality report, round report, settlement report, member statement; JSON response for small results, async `report_jobs` for large results; PDF generation with Noto Sans Ethiopic for Amharic; Excel export with openpyxl

**Web tasks:**

- [x] Expense management: submit form (title, category, amount, date, payee, method, evidence), list with status filter, cancel action
- [x] Reconciliation: enter counted amounts per payment method, view difference, resolve flow (adjustment or acceptance)
- [x] Adjustment form: direction, amount, method, reason (10+ chars), optional reversal target; creates approval request
- [x] Report list page: links to each report type
- [x] Collection report: per-round table of obligations with payment states, totals
- [x] Outstanding report: unpaid obligations with member, amount, days overdue
- [x] Payout history report: all payouts with dates, recipients, amounts, status
- [x] Cashbook report: date range, opening/in/out/closing by type and method
- [x] Punctuality report: per-member on-time percentage
- [x] Member statement: date range, contributions, payouts, penalties, running balance
- [x] Export buttons: PDF and Excel download for each report
- [x] Async report status: progress indicator for large reports, download when ready

**Mobile tasks:**

- [ ] Cashbook summary: simplified view of opening/in/out/closing balance
- [ ] Own statement: member's own contributions, payouts, penalties with date range filter

**Tests required:**

- [x] B10: hash chain after adjustments, concurrent postings, reversal once only, balance by method and date, reconciliation difference flows, property tests on sums (D08 §2.1, §2.3, §2.4)
- [x] B16: totals equal ledger sums, statement running balance, large report job path, Amharic PDF contains expected glyphs, member cannot read another member's evidence (D08 §2.1, §2.2)
- [x] Data integrity: ledger balance = sum of entries, no round with two payouts, closed rounds stay locked (D08 §2.12)

**Exit criteria:**

- Expenses, adjustments, and reconciliations work with approval workflow
- All report types generate correct totals matching ledger sums
- PDF and Excel exports work in both languages
- Amharic renders correctly in exported PDFs
- Ledger hash chain is intact after all operations

**Milestone M1:** Every backend module through B16 works; a complete Equb cycle runs in Swagger UI including expenses, reconciliation, and reports.

---

### Phase 7: Communication (2 weeks)

**Backend tasks:**

- [x] Implement B13 Announcements and meetings: announcements with comments and hiding, meetings with scheduling, RSVP, attendance recording, minutes, decisions; reminder scheduling for 24h and 1h before meetings
- [x] Implement B14 Polls, votes, rule changes: polls (2–10 options), proposals (yes/no/abstain with rule_change payload), voting with change until close, `close_polls` job, quorum and threshold calculation, rule change application with approval and settings history

**Web tasks:**

- [x] Announcement list: pinned at top, reverse chronological, comment thread with hide action for officers
- [x] Create announcement form: title, body, pin toggle, notify toggle
- [x] Meeting list: upcoming and past, status badges
- [x] Meeting detail: agenda, RSVP buttons, attendance form (officers), minutes editor with version tracking, linked decisions
- [x] Create meeting form: title, agenda, scheduled_at, duration, location/online URL
- [x] Poll list: open and closed polls, proposal and poll kinds distinguished
- [x] Create poll/proposal: kind, title, description, options (poll) or rule_change payload (proposal), closes_at
- [x] Vote screen: select option or yes/no/abstain, change vote, result display with quorum/threshold
- [x] Rule change list: pending, applied, cancelled; apply button for owner with approval flow

**Mobile tasks:**

- [ ] Announcement list: scrollable feed with comment counts
- [ ] Announcement detail: comments, reply
- [ ] Meeting list: upcoming meetings with RSVP status
- [ ] Meeting detail: agenda, RSVP buttons, minutes (read-only for members)
- [ ] Poll/proposal list: open items with closing date
- [ ] Vote screen: tap to vote, change vote, view results

**Tests required:**

- [x] B13: version conflicts on minutes, reminder scheduling, hidden comments not shown to members, suspended members cannot comment (D08 §2.1, §2.2)
- [x] B14: quorum and threshold edge cases (exactly at threshold fails), early close, vote change, rule applied only to scheduled rounds, open round unaffected, history version written (D08 §2.1, §2.2)

**Exit criteria:**

- Announcements and meetings work with reminders, attendance, and minutes
- Polls and proposals work with quorum/threshold rules
- A passed rule change updates settings for future rounds and writes settings history
- All communication features available in both languages

---

### Phase 8: Notifications, search, dashboards (2 weeks)

**Backend tasks:**

- [x] Implement B12 Notifications and jobs: event-driven notification creation, recipient resolution, preference checking, delivery queue (in-app, push via FCM, SMS via gateway interface), retry with backoff (up to 5 attempts), dedupe_key, template rendering in recipient's language, all scheduled jobs (open_due_rounds, apply_penalties, send_reminders, mark_overdue, close_polls, expire_approvals, meeting_reminders, deliver_notifications, cleanup_uploads, cleanup_old_data, verify_ledger_chain, verify_obligation_sums, generate_report_job)
- [x] Implement B17 Search: trigram similarity and prefix matching across members, payments, ledger entries, rounds, receipts, documents, announcements, meetings, polls; role-scoped results; Amharic and Latin support
- [x] Implement B18 Dashboard full: complete officer and member dashboards with all aggregate queries (pending approvals count, outstanding breakdown, overdue notifications, recent activity feed)

**Web tasks:**

- [x] Notification center: dropdown and full page, unread count badge, mark read, mark all read, grouped by date
- [x] Notification preferences: per-category toggles for push, SMS, in-app
- [x] Search: global search bar in top bar, results grouped by type, role-scoped, Amharic support
- [x] Full dashboard: all stat cards, charts (collection trend, payout progress), deadlines, pending actions, recent activity feed

**Mobile tasks:**

- [ ] Push notification setup: FCM token registration, notification channels (Android), category handling
- [ ] In-app notification list: unread badge on bottom nav, swipe to mark read, tap to navigate to related entity
- [ ] Notification preferences: per-category toggles
- [ ] Search: search bar on home, results list, Amharic input support
- [ ] Full dashboard: stat cards, next actions, recent activity

**Tests required:**

- [ ] B12: dedupe (reminder not sent twice), preference and group SMS switches, language selection, retry and give-up, timezone scheduling, job idempotency (D08 §2.1)
- [ ] B17: Amharic and Latin queries, role scoping, no cross-group leakage, response time under 300 ms on seed dataset (D08 §2.2, §2.14)
- [ ] B18: totals equal report totals, role-based shapes, empty group, performance (D08 §2.1)
- [ ] Push notification integration test on real devices (D08 §2.8)

**Exit criteria:**

- Notifications deliver via in-app, push, and SMS (when configured)
- All scheduled jobs run correctly and idempotently
- Search returns relevant results for both languages within 300 ms
- Dashboard shows complete, accurate data for all roles
- **All features are now functional across backend, web, and mobile**

---

### Phase 9: Offline, closure, admin (2–3 weeks)

**Backend tasks:**

- [x] Implement B20 Sync for offline: `GET /sync/since` with cursor-based incremental sync, tombstones, `POST /sync/changes` with up to 20 queued items (payment_submit, vote_cast, meeting_rsvp, notifications_read), per-item results, 14-day stale rejection
- [x] Implement B21 Group closure and settlement: closure-check endpoint (all rounds closed, all payouts completed, no pending approvals, no unresolved reconciliation, no outstanding arrears or acknowledgment, ledger balance zero or residual note), close with approval, settlement report generation, archive (read-only)
- [x] Implement B22 Platform admin: user list/disable/enable, group list/suspend, stats, feature flags, app config; MFA required; no financial data exposed

**Web tasks:**

- [x] Platform admin console (separate app section or separate route tree): user management table, disable/enable actions, group oversight table (name, status, member count, created), suspend group with reason, stats dashboard (counts only), feature flag toggles, app config editor
- [x] Group closure flow: closure checklist display, close button (creates approval), archive button, settlement report download

**Mobile tasks:**

- [ ] Offline architecture implementation per D05 §7: Drift database setup, read cache for schedules/obligations/receipts/statements/announcements/meetings/polls, write queue for payment_submit/vote_cast/meeting_rsvp/notifications_read, sync on foreground/connectivity restored, "as of" labels, encrypted cache (SQLCipher per ADR-007), wipe on sign-out
- [ ] Offline indicators: banner when offline, queued items count, sync status
- [ ] Conflict resolution UI: failed sync items with reason, retry/discard options
- [ ] Group closure: closure checklist view (read-only for members, actionable for owner)

**Tests required:**

- [x] B20: replay of same batch, ordering, partial failure, stale items, no leakage of unreadable rows (D08 §2.1, §2.2, §2.13)
- [x] B21: each failing check blocks closing, residual balance handling, read-only after archive, settlement report totals (D08 §2.1)
- [x] B22: non-admin denied, MFA enforced, no financial fields in any admin response, audit records written (D08 §2.2, §6)
- [ ] Offline sync tests: queued changes apply once, stale rejected, no financial approval offline, conflict handling (D08 §2.13)

**Exit criteria:**

- Mobile works offline for reads and whitelisted writes, syncs correctly when reconnected
- Group closure checks all conditions and produces an accurate settlement report
- Platform admin can manage users and groups without accessing financial data
- MFA is enforced for admin access

**Milestone M2:** Web app covers all features.
**Milestone M3:** Mobile app covers all features including offline.

---

### Phase 10: Integration and polish (3 weeks)

**Backend tasks:**

- [ ] Integrate SMS gateway (ADR-006 provider), test delivery to Ethiopian numbers
- [ ] Tune all scheduled jobs: timing, concurrency, error handling, retry limits
- [ ] Polish PDF export: Amharic rendering verification, layout, header/footer, logo placeholder
- [ ] Polish Excel export: formatting, merged cells, currency formatting, sheet naming
- [x] Implement `verify_ledger_chain` and `verify_obligation_sums` nightly jobs if not yet done
- [ ] Set up automated backup: nightly encrypted pg_dump, storage bucket copy (D09 §7)

**Web tasks:**

- [ ] Accessibility audit: ARIA labels, focus management, keyboard navigation, screen reader testing for financial data, color contrast verification against D01 §3
- [ ] Amharic review: native speaker reviews all UI text, date/number formatting, currency display, PDF output
- [ ] Performance optimization: code splitting per route, lazy loading, LCP under 2.5 s on 4G, initial JS under 250 KB gzipped (D01 §10)
- [ ] Dark theme implementation and testing (D01 §3)
- [ ] Cross-browser testing: Chrome, Edge, Firefox, Safari (last two versions)

**Mobile tasks:**

- [ ] Image compression verification: evidence photos under 2 MB before upload
- [ ] Amharic review: same as web, plus Ge'ez script rendering in all widgets
- [ ] Performance optimization: cold start under 3 s on mid-range Android (D01 §10)
- [ ] Offline polish: edge cases, cache size management, sync reliability
- [ ] Platform testing: Android minSdk 24, iOS 15+, tablet layouts

**Shared tasks:**

- [x] Full i18n completeness check: every key in en.json exists in am.json and vice versa
- [x] OpenAPI snapshot matches actual API
- [ ] ERD generation and publication to `docs/erd/`
- [ ] CHANGELOG.md up to date
- [x] README.md with complete setup instructions

**Tests required:**

- [ ] Localization tests: identical key sets, Amharic renders in both clients and PDFs, Ethiopian calendar dates display correctly (D08 §2.11)
- [ ] Performance tests: API p95 under 300 ms reads / 500 ms writes, no N+1 queries, web LCP, mobile cold start (D08 §2.14)

**Exit criteria:**

- SMS delivery works to Ethiopian numbers
- All text reviewed and approved in both languages
- Performance budgets met on all platforms
- Dark theme working
- Accessibility audit passed

**Milestone M4:** All modules integrated, SMS and exports working, English and Amharic complete.

---

### Phase 11: Hardening and pilot (3–4 weeks)

**Backend tasks:**

- [ ] Internal security review against OWASP ASVS level 2 checklist
- [ ] OWASP ZAP baseline scan of staging API and web app
- [ ] External penetration test (if budget allows)
- [ ] Load testing: simulate pilot load (concurrent users on payment verification, payout approval)
- [ ] Concurrency stress tests: simultaneous verifications, approvals, payout preparations
- [ ] Fix all issues found in security review and load testing

**Web tasks:**

- [ ] Bug fixes from pilot feedback
- [ ] UI polish based on user testing
- [ ] Final cross-browser verification

**Mobile tasks:**

- [ ] Bug fixes from pilot feedback
- [ ] Offline sync testing with real-world connectivity patterns
- [ ] Battery and memory profiling
- [ ] Final device testing matrix

**Shared tasks:**

- [ ] Pilot deployment to staging with real Equb group
- [ ] Pilot runs for at least two complete rounds
- [ ] Pilot checklist (from D08 §10): create group, invite members, choose fixed rotation or random draw, generate obligations, record payments, verify, apply penalties, approve payouts, reconcile cashbook, hold meeting, run poll, close group with final settlement
- [ ] Both languages tested with real users
- [ ] Both clients tested with real users
- [ ] Collect and address feedback
- [ ] Dependency updates: security fixes within 7 days, all others to latest compatible

**Tests required:**

- [ ] Security test scenarios from D08 §6: all 12 threat vectors
- [ ] Backup and recovery test: restore from backup, verify integrity (D08 §2.15)
- [ ] User acceptance testing: pilot results documented (D08 §10)

**Exit criteria:**

- Security review passed with no critical or high findings open
- Load test shows acceptable performance at expected pilot scale
- Pilot group completed at least two rounds successfully
- No data integrity issues (ledger chain intact, obligation sums match)
- All critical and high bugs fixed

**Milestone M5:** Pilot feedback incorporated, release candidate ready.

---

### Phase 12: Deployment and release (2 weeks)

**Backend tasks:**

- [ ] Production Supabase project setup (separate from staging)
- [ ] Production Fly.io deployment with scaling configuration
- [ ] Production environment variables and secrets configured (D09 §5)
- [ ] Run migrations on production database
- [ ] Seed production reference data (approval policies, notification categories, feature flags)
- [ ] Enable point-in-time recovery on production Supabase
- [ ] Configure nightly backup to separate account and region (D09 §7)
- [ ] Execute backup restore drill, document in `docs/runbooks/restore-drill.md` (D09 §7.4)
- [ ] Configure monitoring and alerting (D09 §8)
- [ ] Configure secret rotation schedule (D09 §9)

**Web tasks:**

- [ ] Deploy to production static hosting (Vercel/Cloudflare Pages)
- [ ] Configure production domain, SSL, CDN
- [ ] Verify CSP headers, HSTS, security headers

**Mobile tasks:**

- [ ] Build release Android APK/AAB, sign with production key
- [ ] Build release iOS archive, sign with production certificate
- [ ] Submit to Play Store internal testing track, then staged rollout
- [ ] Submit to TestFlight, then App Store review
- [ ] Verify push notifications work with production Firebase project

**Shared tasks:**

- [ ] Production smoke test: full cycle on production
- [ ] Write `docs/runbooks/deploy-hotfix.md`
- [ ] Write `docs/runbooks/rollback-migration.md`
- [ ] Write `docs/runbooks/rotate-secrets.md`
- [x] Write `docs/runbooks/incident-response.md` per D07 §14
- [ ] Final documentation review: all ADRs complete, CHANGELOG, README, API docs

**Exit criteria:**

- Production is live and accessible
- Backup restore drill completed successfully
- Monitoring and alerting configured and verified
- Mobile apps published to stores
- All runbooks written and reviewed
- Team briefed on incident response procedure

**Milestone M6:** Production release.

## 4. Dependencies and critical path

### 4.1 Backend module dependencies

The dependency chain from D03 §3 determines what can be built in parallel:

```
B01 → B02 → B03 → B04 → B05 → B06 → B07 → B08 → B09
                                  ↓         ↗         ↗
                              B10 (writes) → B10 (rest)
                                  ↑
                              B11 ──────→ B08, B09, B10 (rest)
                              
B15 (independent after B01, B04)
B13, B14 (independent after B04)
B12 (depends on all event sources)
B17 (depends on B04-B15)
B18 (depends on B06-B10)
B19 (independent after B01)
B20, B21 (late dependencies)
B22 (independent after B02, B03)
```

### 4.2 Critical path

The longest dependency chain is: B01 → B02 → B03 → B04 → B06 → B07 → B10 writes → B11 → B09 → B10 rest → B16 → B21. This spans phases 1 through 9.

### 4.3 Parallel opportunities

Two developers can overlap work:

| Backend working on | Frontend can start on | Condition |
| --- | --- | --- |
| Phase N backend | Phase N-1 frontend (finishing) | Backend of N-1 is done |
| Phase N backend | Phase N frontend (scaffolding) | API contract for Phase N defined in OpenAPI, even if not implemented |
| B13/B14 (Phase 7) | Any Phase 7 web/mobile | B13/B14 are independent of B08/B09 |
| B12 (Phase 8) | B17 search frontend | Search API is simpler and likely done first |

Frontend developers should not wait for the backend to be fully tested before starting page scaffolding; they can build against the OpenAPI contract with MSW (web) or mocktail (mobile) mocks.

### 4.4 Phases that cannot overlap

- Phase 0 must complete before Phase 1 (decisions feed implementation)
- Phase 4 (payments) cannot start before Phase 3 (rounds) backend is done
- Phase 5 (approvals, payouts) cannot start before Phase 4 (payments) backend is done
- Phase 11 (hardening) cannot start before Phase 10 (polish) completes feature work

## 5. Risk-adjusted schedule

| Phase | Base duration | Risk | Buffer | Adjusted |
| --- | --- | --- | --- | --- |
| 0 | 2 w | Low: interviews may take longer to schedule | +0.5 w | 2.5 w |
| 1 | 2.5 w | Medium: Supabase setup, ADR decisions | +0.5 w | 3 w |
| 2 | 2.5 w | Low: straightforward CRUD | +0 w | 2.5 w |
| 3 | 2 w | Medium: calendar date generation edge cases | +0.5 w | 2.5 w |
| 4 | 3 w | **High: payments is the most complex module** — concurrent verification, row locking, receipt numbering, hash chain, split allocation | +1 w | 4 w |
| 5 | 2.5 w | High: approval workflow integration, separation of duties | +0.5 w | 3 w |
| 6 | 2.5 w | Medium: reconciliation logic, report generation | +0.5 w | 3 w |
| 7 | 2 w | Low: communication is relatively standard | +0 w | 2 w |
| 8 | 2 w | Medium: notification delivery, FCM integration | +0.5 w | 2.5 w |
| 9 | 2.5 w | **High: offline sync is novel and hard to test** | +1 w | 3.5 w |
| 10 | 3 w | Medium: Amharic review depends on external reviewer | +0.5 w | 3.5 w |
| 11 | 3.5 w | Medium: pilot may surface unexpected issues | +0.5 w | 4 w |
| 12 | 2 w | Low: mostly operational | +0 w | 2 w |
| **Total** | **30 w** | | **+6 w** | **36 w** |

Worst case with all buffers: 36 weeks. Likely case without major issues: 31 to 33 weeks. With two developers running backend and frontend in parallel: 24 to 28 weeks.

### Recommendations

- Staff Phase 4 (payments) with the most experienced developer and schedule it with the full buffer
- Prototype the offline sync approach (Phase 9) in Phase 1 as a spike to validate the architecture early (ADR-007 decision supports this)
- Identify the Amharic reviewer in Phase 0 so they are available for Phase 10
- Schedule the external penetration test (Phase 11) at least 4 weeks in advance

## 6. Milestone mapping

The master project plan §10.1 defines milestones M1 through M6. Here is the mapping to D10 phases:

| Master plan milestone | Master plan description | D10 phase | D10 exit criteria |
| --- | --- | --- | --- |
| M1 | Every backend module works through the API; a complete Equb cycle runs in Swagger UI | End of Phase 6 | All backend modules B01–B16 implemented; full cycle runs in Swagger |
| M2 | Web app covers all web features; a treasurer can run a full round and close the group | End of Phase 9 | All web screens implemented; closure flow works |
| M3 | Mobile app covers all mobile features including offline mode and push notifications | End of Phase 9 | All mobile screens implemented; offline sync works; push notifications work |
| M4 | All modules integrated, SMS and exports working, English and Amharic complete | End of Phase 10 | SMS delivery verified; exports polished; both languages reviewed |
| M5 | Pilot feedback incorporated, release candidate | End of Phase 11 | Pilot completed 2+ rounds; security review passed; bugs fixed |
| M6 | Production release | End of Phase 12 | Production live; stores published; monitoring active; runbooks written |

Note: The master plan has M2 at the end of "Phase 3" (web) and M3 at the end of "Phase 4" (mobile) in its own numbering. In D10's finer-grained system, both web and mobile reach feature-completeness at the end of D10 Phase 9, because web and mobile are built in parallel alongside the backend in each phase rather than sequentially.
