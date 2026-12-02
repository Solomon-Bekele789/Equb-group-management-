# Equb (`Gekub`) — Local Implementation Roadmap

**Created:** December 1, 2026  
**Authority:** Aligned with [D00](file:///e:/ppt/EKUB/Gekub/docs/D00%20Document%20Map%20and%20Shared%20Decisions.md), [D03](file:///e:/ppt/EKUB/Gekub/docs/D03%20Backend%20Development%20Plan.md), [D04](file:///e:/ppt/EKUB/Gekub/docs/D04%20Web%20Client%20Development%20Plan.md), [D05](file:///e:/ppt/EKUB/Gekub/docs/D05%20Mobile%20Client%20Development%20Plan.md), [D06](file:///e:/ppt/EKUB/Gekub/docs/D06%20Database%20Design%20and%20Data%20Management%20Plan.md), [D07](file:///e:/ppt/EKUB/Gekub/docs/D07%20Security%20and%20Access%20Control%20Plan.md), [D08](file:///e:/ppt/EKUB/Gekub/docs/D08%20Testing%20Strategy%20and%20Test%20Plan.md), [D09](file:///e:/ppt/EKUB/Gekub/docs/D09%20Deployment%20Environments%20and%20Operations%20Plan.md), and [D10](file:///e:/ppt/EKUB/Gekub/docs/D10%20Phased%20Implementation%20Roadmap.md).  
**Companion Report:** [Project Assessment Report.md](file:///e:/ppt/EKUB/Gekub/docs/Project%20Assessment%20Report.md)

---

## 1. Guiding Sequencing Principles

1. **Fix the foundation before adding features:** `B07`–`B11` (payments, ledger, approvals, penalties, payouts) cannot be built safely on top of broken router auth dependencies (`rounds/router.py`, `dashboard/router.py`, `groups/router.py`), IDOR gaps (`memberships/router.py`), or mocked-only tests.
2. **Real PostgreSQL verification early:** Introduce `tests/integration/` against PostgreSQL 17 before building Phase 4 so triggers, row locks (`SELECT ... FOR UPDATE`), deferrable constraints, `fn_payment_state`, and RLS are verified continuously.
3. **Strict backend dependency chain:**
   `B01`–`B06` stabilized → `packages/` contracts → `B15` & `B10a` → `B07` → `B11` → `B08` & `B09` → `B10b` & `B16` → `B13` & `B14` → `B12` (Worker) & `B17` & `B18 (full)` → `B20`, `B21`, `B22`.
4. **Parallelize clients via shared contracts:** Once `packages/contracts/`, `packages/design-tokens/`, `packages/i18n/`, and Stage 1 backend APIs are ready, Web and Mobile can advance in vertical slices right behind each backend stage.

---

## 2. Step-by-Step Implementation Plan

### Stage 0 — Local Alignment & Housekeeping (Day 1)
*Prerequisites: Approval of assessment and roadmap.*

- [x] **Confirm repository directory layout (`Q-014`):** Kept `backend/`, `frontend/`, `mobile/`, flattened `frontend/frontend/` into `frontend/`, removed stray `frontend/package-lock.json`, and deleted unused `backend/src/backend/main.py`.
- [x] **Record Phase 0/1 decisions (`docs/adr/`, `docs/open-questions.md`, `docs/versions.md`):** Created `docs/adr/0001`–`0010`, created `docs/versions.md`, and resolved `Q-010`, `Q-011`, `Q-012`, `Q-014`, `Q-016` in `docs/open-questions.md`.

**Exit Criteria:** Clean folder layout, zero leftover template files in `backend/src/`, ADRs 001–010 documented.

---

### Stage 1 — Stabilize & Harden Existing Backend (Phases 1–3 Repair)
*Dependencies: Stage 0. Blocks all further backend and client work.*

- [x] **Unify JWT Verification & Auth Dependencies (`B01`, `D07 §2`, `D07 §4`):** Unified `app/core/auth.py` on top of `JwtVerifier` (`RS256`/`ES256`, `iss`, `aud`, `exp`, `sub`, `aal`, `amr`), added `require_recent_auth` (`AUTH_REAUTH_REQUIRED`), `require_platform_admin` (`MFA_REQUIRED`), and `require_role`, and committed request transactions cleanly in `app/core/database.py:get_session`.
- [x] **Fix All Confirmed Runtime Crashes (`B03`, `B05`, `B06`, `B18`):** Fixed `rounds/router.py` and `dashboard/router.py` `require_member` calls, updated `DashboardService` to accept `MemberContext` and fixed `act_res` variable reuse, fixed `groups/router.py` `_require_group_reader` and removed `is_platform_admin` bypass, fixed `activate_group` random-draw `"order"` key lookup, injected `Clock` into `RoundService`, and expanded `rules_snapshot`.
- [x] **Fix Security & Business Logic Gaps (`B03`, `B04`, `B19`):** Added officer role guards to `DELETE /invitations/{id}`, `POST /join-requests/{id}/approve`, and `POST /join-requests/{id}/reject`; implemented real `MembershipService.get_financial_summary`; added `POST /groups/{id}/join-requests`; fixed `approve_join_request` name & member limit; hid member phones (`None`) in `get_payout_order`; restricted non-group `GET /audit-logs/{id}` reads; added sensitive-field redaction in `AuditService.log`; added currency/IANA timezone validation and full `GroupSettingsHistory` snapshot.
- [x] **Wire `B01` Cross-Cutting Controls:** Enforced `IdempotencyDep` on all `[idem]` endpoints in `B03`–`B06`, wired `slowapi` rate limiting, `structlog` JSON logging, Sentry SDK, security headers, 1 MB/10 MB body-size guard, 503 maintenance gate, and DB-backed `GET /app-config`.
- [x] **Migration & Schema Fixes (`D06`):** Added `202612010000_phase1_3_schema_hardening.py` (deferrable `uq_memberships_payout_position`, partial unique index on `join_requests`, `ck_groups_interval_days`, `citext` email, `pg_trgm` GIN index, RLS enabled on all 18 tables) and idempotent `app/seed.py`.
- [x] **Zero Out Lint/Type Errors & Tests (`D08`):** `ruff check .` (0 errors), `mypy app` (0 errors across 55 files), 225 unit/router regression tests passing (`pytest -m "not integration"`), and `tests/integration/test_schema_and_rls.py` ready for Postgres CI runs. *(Note: live Postgres integration execution awaits local/CI PostgreSQL instance.)*

**Exit Criteria:** `ruff check .`, `mypy app`, and unit/regression tests pass 100%; PostgreSQL integration suite ready for CI/local Postgres.

---

### Stage 2 — Shared Contracts, Design Tokens, i18n & CI (`D01`, `D02`, `D09`)
*Dependencies: Stage 1 (for clean `openapi.json` baseline).*

- [x] Created `packages/contracts/` (`openapi.json` snapshot, `scripts/export_openapi.py` with `--check`, and `test-vectors/` `calendar.json`, `money.json`, `payment-state.json`, `penalty.json`, `payout.json`) + verified via `test_shared_vectors.py`.
- [x] Created `packages/design-tokens/tokens.json` and `generate.py` generating `frontend/src/styles/tokens.css` and `mobile/lib/core/theme/app_tokens.dart`.
- [x] Created `packages/i18n/en.json` and `am.json` (126 keys covering all 42 `ErrorCode` keys, status badges, navigation, common/auth labels) + `check_i18n.py` + `generate.py` generating web JSON locales and Flutter ARB files.
- [x] Created root `Makefile`, `backend/Dockerfile`, `backend/Dockerfile.worker`, `docker-compose.yml`, and `.github/workflows/ci.yml`.

**Exit Criteria:** `make gen` / generator scripts regenerate tokens/i18n/OpenAPI; CI checks validate i18n parity (126 keys) and OpenAPI snapshot.

---

### Stage 3 — Backend Financial Core: Phases 4 & 5 (`B15`, `B10a`, `B07`, `B11`, `B08`, `B09`)
*Dependencies: Stage 1 & Stage 2. Must be built in strict dependency order because money invariants span these modules.*

- [x] **Alembic Migration for Phase 4 & 5 Tables (`D06 §5`, `§6`):** `202612010100_phase4_5_financial_core.py` creating `documents`, `document_links`, `ledger_counters`, `ledger_entries` (immutable trigger), `payments` (verified immutability trigger + partial unique reference index), `receipts`, `receipt_counters`, `approval_requests`, `approval_decisions` (no-self-approval trigger), `penalties`, `payouts`, plus RLS enabled on all 11 tables.
- [x] **B15 Documents & Files:** `StorageBackend` + `SupabaseStorageBackend` + `InMemoryStorageBackend`, magic-byte validation + 10 MB limit + Pillow EXIF stripping + SHA-256, `document_links` (max 5), 60s signed URLs, `DOCUMENT_LOCKED` deletion guard, `POST /me/avatar` wired to `B02`, `cleanup_unlinked_documents`.
- [x] **B10a Ledger Writes & Opening Balance:** `LedgerService.post` locking `ledger_counters`, sequential `entry_no`, SHA-256 hash chain + `verify_chain`, `INSUFFICIENT_FUNDS` outflow guard, `GET /groups/{id}/ledger`, `GET /ledger/{id}`, `GET /groups/{id}/cashbook`, `GET /groups/{id}/ledger/verify-chain`, `POST /groups/{id}/ledger/opening-balance` (`[idem]`).
- [x] **B07 Payments & Receipts:** Submit/record-for-member/list/get/update/withdraw/attach-documents, `verify` (`[idem]`, obligation lock, self-verify block, principal-first allocation, ledger entries, gapless `receipt_counters`), `reject`, `reverse` (via `B11`), receipt detail & ReportLab PDF endpoint.
- [x] **B11 Approvals:** Registry & default executors (`payout_approve`, `payment_reverse`, `penalty_waive`, `member_remove`, `round_close_override`), `create_request` with SHA-256 `payload_hash` + 7-day expiry, `/approvals` inbox/group/detail/decide/cancel, `expire_pending_approvals`.
- [x] **B08 Penalties:** `apply_penalties` (fixed & percentage, `once` vs `w<n>`, `penalty_cap`, updates `Obligation.penalty_amount`), `GET /groups/{id}/penalties`, `GET /obligations/{id}/penalties`, `POST /penalties/{id}/waive` (`[idem]` via `B11`, `PENALTY_ALREADY_PAID` guard).
- [x] **B09 Payouts:** `GET /rounds/{id}/payout`, `POST /rounds/{id}/payout` (`[idem]` → `B11` `payout_approve`), `GET /payouts/{id}`, `GET /groups/{id}/payouts`, `POST /payouts/{id}/complete` (`[idem]`, 10-min `amr` re-auth, fresh-net drift guard, `payout` + `fee` ledger entries), `POST /payouts/{id}/cancel`, and `B06 close_round` requiring `payout.status == 'completed'`.
- [x] **Stage 3 Unit, Property & Mock-Concurrency Suite:** `hypothesis` invariants (`tests/property/test_financial_invariants.py`), mock-lock concurrency tests (`tests/concurrency/test_financial_concurrency.py`), and module/router suites reaching 90% coverage across Stage 3 modules (`250 passed` excluding live-DB integration).
- [ ] **Live PostgreSQL Integration & Integrity Suite (`tests/integrity/`, `pytest -m integration`):** Pending live PostgreSQL / Docker execution for trigger enforcement (`block_ledger_entry_modification`, `block_verified_payment_modification`, `block_self_approval_decision`) and real SQL row-lock contention tests.

**Exit Criteria:** End-to-end financial Equb cycle (collect → verify → penalty → payout approve → complete → reversal) passes unit, integration, property, concurrency, and integrity tests at ≥90% coverage on `B07`–`B10`.

---

### Stage 4 — Web Client Foundation + Phases 1–5 Screens (`D04`)
*Dependencies: Stage 2 + Stage 3 (can start foundation in parallel during Stage 3).*

- [x] **Web Foundation (`frontend/`):** TypeScript strict (`tsc --noEmit`), Vite 8, Tailwind CSS v4 + generated `tokens.css`, Radix UI, React Router v7, TanStack Query, React Hook Form + Zod, `openapi-fetch` + generated `src/api/schema.d.ts` (via `scripts/generate_api_types.mjs`), `@supabase/supabase-js`, `i18next` (`en`/`am`), `@sentry/react`.
- [x] **Shared Components (`src/components/`, `src/lib/`):** `calendar.ts` (Ethiopian <-> Gregorian matching all 5 vectors), `money.ts`, `errors.ts`, `DateDisplay`, `DatePickerField`, `MoneyInput`, `MoneyText`, `StatusBadge`, `DataTable`, `ConfirmDialog`, `FileUploadField`, `RoleGuard`, `ReauthDialog`, `PageState`, and `AppShell`.
- [x] **Web Feature Screens (Phases 1–5):**
  - `B02`: `/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-phone`, `/profile`, `/profile/devices`, `/profile/export`.
  - `B03`/`B04`/`B19`: `/groups`, `/groups/create`, `/groups/:groupId/settings` (`/settings`), `/members`, `/members/:id`, `/invitations`, `/join-requests`, `/join/:code`, `/audit-logs`.
  - `B05`/`B06`/`B18`: `/dashboard`, `/payout-order`, `/draw`, `/rounds`, `/rounds/:id`, `/schedule`.
  - `B07`/`B15`/`B10a`: `/payments`, `/payments/:id` (verify/reject/withdraw/reverse + separation-of-duties guard), `/receipts/:id` (PDF download), `/documents`, `/ledger`, `/cashbook` (with verify hash chain & opening balance).
  - `B11`/`B08`/`B09`: `/approvals`, `/groups/:groupId/approvals`, `/approvals/:id`, `/penalties`, `/payouts`, `/payouts/:id` (complete with `AUTH_REAUTH_REQUIRED` -> `ReauthDialog`).
- [x] **Web Component & Flow Verification (`vitest` + MSW + `axe-core`):** `tsc --noEmit`, `oxlint` (0 errors, 4 warnings), `vitest run` (`2` files, `11 passed`), `vite build` (`dist/` built, `206.39 kB` gzip JS), and `playwright test --list` (`8` E2E specs discovered).
- [x] **Remaining Group Settings & Approval Policies Form Editor (`D04` Phase 2):** Interactive edit form for all `group_settings` flags and `approval_policies` rows implemented in `frontend/src/pages/groups/GroupsPage.tsx` and verified in `Stage6Web.test.tsx`.

---

### Stage 5 — Backend Phases 6–9 & Background Worker (`B10b`, `B16`, `B13`, `B14`, `B12`, `B17`, `B18`, `B20`–`B22`)
*Dependencies: Stage 3.*

1. [x] **Migrations for Phases 6–9 Tables:**
   - `expenses`, `reconciliations`, `reconciliation_lines`
   - `report_jobs`
   - `announcements`, `announcement_comments`, `meetings`, `meeting_attendance`, `meeting_decisions`
   - `polls`, `poll_options`, `votes`, `rule_changes`
   - `notifications`, `notification_deliveries`
   - Procrastinate runtime + `pg_trgm` GIN indexes for `B17` (in `backend/migrations/versions/202612010200_phase6_9_complete_schema.py`).
2. [x] **Phase 6 (`B10b` & `B16`):**
   - `B10b`: Expenses (`POST /groups/{id}/expenses` → `expense_post` approval, list, get, cancel), Reconciliations (`POST/GET /reconciliations`, `resolve` via `ledger_adjustment` or `reconciliation_accept`), Adjustments & single-use reversals (`POST /groups/{id}/ledger/adjustments`, `POST /ledger/{entry_id}/reverse`). Wired `require_reconciliation_on_close` into `B06 close_round`.
   - `B16`: 9 report endpoints (`collection`, `outstanding`, `payouts`, `cashbook`, `punctuality`, `round/{round_no}`, `settlement`, `members/{id}/statement`, `report-jobs/{id}`), sync streaming ≤2,000 rows / async `report_jobs` (>2,000 rows), PDF with Unicode/Ethiopic font support + XLSX via `openpyxl`.
   - **Milestone M1 (Code & Contracts Verified):** Full backend API through Phase 9 (`132` OpenAPI paths) linted, typechecked, and verified in unit/router suites.
3. [x] **Phase 7 (`B13` & `B14`):**
   - `B13`: Announcements, comments, comment hiding, meetings, RSVP, attendance, minutes (`version` concurrency), decisions.
   - `B14`: Polls (2–10 options), proposals (`rule_change` payload), voting (`PUT /polls/{id}/vote`), `close_polls` quorum/threshold math, direct & voted `rule_changes`, `POST /rule-changes/{id}/apply` (`rule_change_apply` approval + `group_settings_history` + future scheduled rounds only).
4. [x] **Phase 8 (`B12`, `B17`, `B18` full):**
   - `B12` & `app/worker.py`: Procrastinate worker with all 13 idempotent jobs (`open_due_rounds`, `apply_penalties`, `send_reminders`, `mark_overdue_notifications`, `close_polls`, `expire_approvals`, `send_meeting_reminders`, `deliver_notifications`, `cleanup_uploads`, `cleanup_old_data`, `verify_ledger_chain`, `verify_obligation_sums`, `generate_report_job`), `NotificationService` (dedupe, user preferences, FCM push, `SmsGateway` interface with stub, retry backoff), `/notifications` endpoints.
   - `B17`: `GET /groups/{id}/search` using trigram/ILIKE matching with strict role scoping and Amharic/Latin support.
   - `B18`: Completed remaining dashboard fields (`total_collected`, `total_paid_out`, `ledger_balance`, `next_three_deadlines`, `pending_approvals_count`, `recent_receipts`, live `unread_count`).
5. [x] **Phase 9 (`B20`, `B21`, `B22`):**
   - `B20`: `GET /sync/since` (cursor + tombstones + role-scoped filtering) and `POST /sync/changes` (up to 20 items, `op_id` idempotency, 14-day `STALE` check).
   - `B21`: `GET /groups/{id}/closure-check`, `POST /groups/{id}/close` (`group_close` approval → `completed` + settlement report document), `POST /groups/{id}/archive` (read-only enforcement across services).
   - `B22`: `/admin/*` endpoints enforcing `is_platform_admin` + `aal2` (`403 MFA_REQUIRED`), audited, zero financial/contact fields.
6. [x] **Stage 5 Verification (`ruff`, `mypy`, OpenAPI, i18n, `pytest`):** `ruff format --check .` (`171` files), `ruff check .` (0 errors), `mypy app` (`131` files, 0 issues), `export_openapi.py --check`, `check_i18n.py` (`126` keys), and `pytest -m "not integration" -v` (`262 passed, 1 deselected`).

---

### Stage 6 — Web Phases 6–9 & Full Mobile Client (`D04`, `D05`)
*Dependencies: Stage 4 (for Web Phases 6–9) and Stage 2 + Stage 5 (for Mobile).*

1. [x] **Web Phases 6–9 (`frontend/`):**
   - [x] `B10b`/`B16`: Expenses, Reconciliations, Adjustments, all 8 Report pages + async job polling + PDF/XLSX download.
   - [x] `B13`/`B14`: Announcements, Meetings, Polls & Rule Changes.
   - [x] `B12`/`B17`/`B21`: Notification Center + preferences, Global Search, Group Closure checklist.
   - [x] `B22`: Separate `/admin/*` SPA route tree with MFA error handling.
   - [x] Vitest + MSW + `axe-core` tests (`Stage4Web.test.tsx` + `Stage6Web.test.tsx`: `11 passed`) and Playwright E2E spec suite written (`frontend/e2e/critical_flows.spec.ts`, `8` critical flows discovered; live browser execution pending Chromium download & staging server). (**Milestone M2: Web code & unit tests complete**).
2. **Mobile Client (`mobile/` — Code & Tests Written; Flutter SDK Execution Pending):**
   - [x] Dart/Flutter application code & test files authored under `mobile/lib/` and `mobile/test/`: dependencies configured in `pubspec.yaml`, `core/` (`ApiClient`, `AppTheme`, `AppLocalizations` EN/AM, Ethiopian calendar converter, Drift encrypted cache + 4-action `sync_queue` + `SyncService`, shared widgets, screenshot guard), `app/router.dart` (`38` routes), all Phase 1–9 feature screens, and test suites (`ethiopian_calendar_test.dart`, `offline_sync_queue_test.dart`, `widget_screens_test.dart`).
   - [ ] External SDK execution & device verification: `flutter pub get`, codegen (`build_runner`/`gen_l10n`), `flutter analyze`, `flutter test`, golden tests, and Android/iOS builds pending a machine with Flutter/Dart SDK installed (**Milestone M3 runtime verification pending**).

---

### Stage 7 — Integration, Hardening, Pilot & Production Release (`D10` Phases 10–12)
*Dependencies: Stage 5 & Stage 6.*

1. **Phase 10 — Integration & Polish (Artifacts Written; External Tooling/Reviews Pending):**
   - [x] Containerization, CI/CD & operational artifacts written: `backend/Dockerfile`, `backend/Dockerfile.worker`, `docker-compose.yml`, `.github/workflows/{ci.yml,deploy-staging.yml,release.yml,backup.yml}`, `backend/tests/performance/{query_budgets.json,k6_baseline.js,test_query_budgets.py}` (verified in pytest), and `docs/runbooks/{deployment.md,restore-drill.md,incident-response.md}`.
   - [ ] External integrations & reviews: real Ethiopian-reachable SMS gateway (`ADR-006`), native-speaker Amharic review, Web dark-mode/cross-browser/LCP verification, Mobile cold-start profiling, ERD export (`docs/erd/`), and nightly `pg_dump` execution on staging/prod (**Milestone M4 pending external infra**).
2. **Phase 11 — Hardening & Pilot:**
   - OWASP ASVS L2 internal audit, OWASP ZAP baseline scan on staging, k6 load testing (<300 ms read / <500 ms write p95, `query_budgets.json` N+1 checks), concurrency stress testing.
   - Legal confirmation (`Q-LEGAL`: Ethiopian data protection / record-only compliance).
   - Live staging pilot with ≥1 real Equb group (≥5 members, web + mobile, EN + AM, Ethiopian calendar, offline mode) over ≥2 complete rounds (`D08 §10`). (**Milestone M5**).
3. **Phase 12 — Production Release:**
   - Separate production Supabase, Firebase, Fly.io (`equb-api`, `equb-worker`), and Vercel/CDN projects; enable PITR; complete `docs/runbooks/*` and execute initial backup restore drill; staged Play Store & TestFlight/App Store rollout. (**Milestone M6**).

---

## 3. Recommended First Local Execution Batch

When ready to begin coding, execute in this exact sequence:
1. **Batch 1 (Stage 0 + Stage 1A):** Clean up directory layout (`frontend/` flattening, remove `backend/src/backend/main.py`), unify `auth.py`/`security.py`, fix the 4 live router/service crashes (`rounds/router.py`, `dashboard/router.py`, `dashboard/service.py`, `groups/router.py`, `activate_group` draw key), and fix the `B04`/`B19` authorization gaps.
2. **Batch 2 (Stage 1B):** Enforce `Idempotency-Key` on `[idem]` endpoints, wire `Clock`, complete `get_financial_summary`, apply schema fix migration (deferrable `payout_position`, RLS, partial indexes) + seed script, eliminate all `mypy`/`ruff` errors, and stand up PostgreSQL integration tests.
3. **Batch 3 (Stage 2):** Create `packages/` (`contracts/`, `design-tokens/`, `i18n/`) + `Makefile` + `ci.yml`, then proceed directly into Stage 3 (`B15` → `B10a` → `B07` → `B11` → `B08` → `B09`).
