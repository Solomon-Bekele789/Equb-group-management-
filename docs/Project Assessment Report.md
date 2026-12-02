# Equb (`Gekub`) — Full Project Assessment Report

**Assessment Date:** December 1, 2026  
**Scope:** Read-only audit of all planning documents (`docs/`), source code (`backend/`, `frontend/`, `mobile/`), Alembic migrations, configuration files, and automated test/lint/type-check results.

---

## 1. Executive Summary

The `Gekub` project has a comprehensive, authoritative specification suite (`D00`–`D10`, Master Project Plan, and `open-questions.md`), partial backend implementation covering elements of **D10 Phases 1–3**, and untouched default starter templates for both the Web (`React`) and Mobile (`Flutter`) clients.

| Area | Documented Target (`D00`–`D10`) | Actual Repository State | Status |
| --- | --- | --- | --- |
| **Planning Docs (`docs/`)** | `D00`–`D10`, Master Plan, `open-questions.md`, `adr/`, `versions.md`, `erd/`, `runbooks/` | `D00`–`D10`, Master Plan, and `open-questions.md` complete; `adr/`, `versions.md`, `erd/`, `runbooks/` not created; all 18 open questions unresolved | ~75% |
| **Shared Packages & DevOps** | `packages/` (`contracts/`, `design-tokens/`, `i18n/`), `infra/`, `.github/workflows/`, `Makefile`, Dockerfiles | None of these directories or files exist | 0% |
| **Backend (`backend/`)** | FastAPI modules `B01`–`B22`, Procrastinate worker (`app/worker.py`), 44 D06 tables, Postgres integration/property/concurrency/security tests | 8 modules partially/mostly written (`B01`–`B06`, `B18` basic, `B19`), 18 tables across 2 migrations, 209 mocked unit tests pass, 0 real Postgres tests, 41 `mypy` errors including live HTTP runtime crashes; `B07`–`B17`, `B20`–`B22`, and worker not started | ~25% |
| **Web Client (`frontend/`)** | `apps/web/` with React 19 + TypeScript strict + Tailwind/Radix + React Router + TanStack Query + RHF/Zod + `openapi-fetch` + `i18next` + Supabase SDK + Vitest/Playwright | Untouched default Vite + React 19 **JavaScript** template (`App.jsx`, `oxlint`) nested inside `frontend/frontend/` plus stray `frontend/package-lock.json` | 0% |
| **Mobile Client (`mobile/`)** | `apps/mobile/` with Flutter + Riverpod + `go_router` + Dio + `supabase_flutter` + Drift/SQLCipher + FCM + ARB i18n + offline sync | Untouched default `flutter create` counter app (`lib/main.dart`, `equb_app`) | 0% |

---

## 2. Repository Structure vs. Plan (`D02 §4`, `Q-014`)

### 2.1 Existing Layout
```text
Gekub/
├── .env
├── .gitignore
├── backend/
│   ├── alembic.ini
│   ├── pyproject.toml
│   ├── README.md                  # empty
│   ├── uv.lock
│   ├── .env.example
│   ├── app/
│   │   ├── main.py
│   │   ├── core/                  # B01 infrastructure
│   │   ├── models/                # SQLAlchemy ORM models (18 tables)
│   │   └── modules/               # audit, auth_users, dashboard, groups, memberships, rounds
│   ├── migrations/
│   │   ├── env.py
│   │   └── versions/              # 202610250000_initial_schema.py, 202610260000_phase3_obligations.py
│   ├── src/backend/main.py        # Unused `uv init` leftover
│   └── tests/
│       ├── conftest.py
│       ├── core/                  # 11 test files
│       └── modules/               # 7 test files
├── docs/                          # D00–D10, Master Plan, open-questions.md
├── frontend/
│   ├── package-lock.json          # Stray lockfile at parent level
│   └── frontend/                  # Nested Vite JS template
└── mobile/                        # Default Flutter counter template
```

### 2.2 Structural Divergences
1. **Top-level folder names (`Q-014`):** `D02 §4` and `D10` specify `services/api/`, `apps/web/`, and `apps/mobile/`, whereas the repo uses `backend/`, `frontend/`, and `mobile/`.
2. **Nested frontend directory:** The React app is nested at `frontend/frontend/` with a stray `frontend/package-lock.json` in `frontend/`.
3. **Unused `uv init` scaffold:** `backend/src/backend/main.py` contains a placeholder `{"message": "Hello from FastAPI"}` app unrelated to `backend/app/main.py`.
4. **Module folder structure (`D01 §9.1`):** `D01 §9.1` specifies `app/modules/<name>/` containing `router.py`, `schemas.py`, `service.py`, `repository.py`, `models.py`, `errors.py`, and `tests/`. The actual codebase centralizes ORM models in `backend/app/models/`, centralizes errors in `backend/app/core/errors.py`, places tests in `backend/tests/`, and omits `repository.py` (queries live directly in `service.py`).
5. **Missing shared/ops directories:** `packages/contracts/`, `packages/design-tokens/`, `packages/i18n/`, `infra/`, `.github/workflows/`, `Makefile`, `docs/adr/`, `docs/versions.md`, `docs/erd/`, and `docs/runbooks/` do not exist.

---

## 3. Observed Verification Baseline (Backend)

Commands executed read-only against `backend/` (`Python 3.13.17`, `uv`):

| Check | Command | Result | Key Observations |
| --- | --- | --- | --- |
| **Test Suite** | `uv run pytest -v` | **209 passed, 8 warnings** (24.49s) | All 209 tests are unit tests using `AsyncMock` sessions or `TestClient` with mocked service dependency overrides. **Zero** real PostgreSQL integration, migration, trigger, concurrency, or permission-matrix tests exist. 8 `RuntimeWarning`s occur because `AsyncMock` treats synchronous `session.add(...)` calls as unawaited coroutines. |
| **App Lint & Format** | `uv run ruff check app` / `ruff format --check app` | **Passed** (52 files formatted) | Code inside `app/` conforms to Ruff rules and formatting. |
| **Repo-wide Lint** | `uv run ruff check .` | **Failed: 69 errors** | Errors in `migrations/env.py`, `migrations/versions/*.py` (import sorting, `UP035`/`UP007`, long lines `E501`), and `tests/` / `src/`. |
| **Strict Type Check** | `uv run mypy app` (`strict = true`) | **Failed: 41 errors in 15 files** | Includes **live runtime crash bugs** in `rounds/router.py`, `dashboard/router.py`, `groups/router.py`, and `dashboard/service.py`, plus unparameterized `dict` types in models/schemas, `Settings()` constructor call-arg errors in `config.py`, `no-any-return` in `pagination.py`, and `Literal` mismatches in `groups`/`rounds` services. |

---

## 4. Detailed Backend Module Assessment (`B01`–`B22`)

### 4.1 Implemented & Partially Implemented Modules

#### B01 — Platform Core (`backend/app/core/`)
- **Implemented:**
  - `config.py`: `Settings` (`pydantic-settings`), `APP_NAME = "Equb"`, `SECRET_KEY` min 64 chars validator, wildcard CORS rejection.
  - `database.py`: async SQLAlchemy engine + `asyncpg` driver normalization, disabled prepared statement caches (`statement_cache_size: 0`, `prepared_statement_cache_size: 0`) for Supabase transaction pooler, `sslmode` mapping, per-request `get_session`.
  - `errors.py`: full 40-code `ErrorCode` catalog matching `D03 §2`, `{code, message_key, message, details, request_id}` envelope, handlers for `AppError`, `RequestValidationError` (without echoing submitted secrets), `StarletteHTTPException`, and unhandled `Exception`.
  - `money.py`: `Decimal` parsing/formatting, half-up rounding, `percent_of`, `split_evenly`, `allocate_in_order`, `Money`/`PositiveMoney` Pydantic types, `derive_payment_state`.
  - `pagination.py`: keyset cursor encode/decode (`INVALID_CURSOR` 400), `Page`, `PageParamsDep` (`limit` 1–100, default 25).
  - `request_id.py`: `RequestIdMiddleware` validating/generating `X-Request-ID` and setting `request_id_var`.
  - `clock.py`: `Clock` protocol, `SystemClock`, `FixedClock`, `today_in(clock, timezone)`.
  - `audit.py`: `AuditService.log(...)` writing `AuditLog` rows in the active transaction.
  - `idempotency.py`: `check_idempotency` and `store_idempotency_response` backed by `idempotency_keys`.
  - `router.py`: `GET /health`, `GET /ready`, `GET /app-config` (also `/health` and `/ready` at root).
  - `schemas.py`: `ApiModel` with `extra="forbid"`.
- **Gaps & Bugs:**
  1. **Conflicting JWT implementations (`security.py` vs. `auth.py`):** `security.py` implements `JwtVerifier` per `D02 §7` / `D07 §2` (restricts `alg` to `RS256`/`ES256`, enforces `iss`, `aud="authenticated"`, `exp`, `sub`, extracts `is_platform_admin`, `aal`, `amr`), **but it is completely unused by `main.py` and all modules**. Instead, all routers import `AuthUser` from `auth.py`, which allows `HS256` with `SECRET_KEY`, sets `verify_aud: False`, omits `iss` checks, omits `aal`/`amr`, and runs synchronous `PyJWKClient` calls on the event loop.
  2. **Idempotency never enforced:** No router calls `check_idempotency` or `store_idempotency_response`, even though `D03` marks endpoints in `B03`–`B06` (`POST /groups`, `/activate`, `/archive`, `PUT /payout-order`, `POST /draw`, `POST /groups/{id}/members`, `POST /members/{id}/remove`, `/replace`, `POST /invitations/{code}/join`, `POST /join-requests/{id}/approve`, `POST /rounds/{id}/open`, `/close`) as **`[idem]`**.
  3. **Unwired middleware & observability:** `slowapi`, `structlog`, and `sentry-sdk` are installed in `pyproject.toml`, and `rate_limit_default`, `rate_limit_auth`, `sentry_dsn_api`, `log_level`, `maintenance_message` exist in `config.py`, but none are initialized in `app/main.py`.
  4. **Missing security & operational middlewares (`D07 §5`, `D09 §10.5`):** No security headers (`X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `HSTS`), no 1 MB request body limit, no 503 maintenance-mode gate, and `GET /app-config` returns hardcoded `{}` for `feature_flags` instead of querying `app_config`/`feature_flags`.
  5. **Sensitive field redaction missing:** `AuditService.log` does not redact tokens, full phone numbers, or sensitive fields before storing `before`/`after` JSONB (`D03 B19`, `D06 §11`).

#### B02 — Auth and Users (`backend/app/modules/auth_users/`)
- **Implemented:** `GET /me`, `PATCH /me` (resets `phone_verified = False` on phone change, validates E.164, checks phone uniqueness), `GET /me/groups`, `POST /me/devices` (reassigns existing token), `DELETE /me/devices/{token}`, `GET /me/notification-preferences` (all 16 categories), `PATCH /me/notification-preferences`, `GET /me/export`, `DELETE /me` (anonymizes user, revokes device tokens, blocks sole owner of active group).
- **Gaps:**
  - `POST /me/avatar` and `avatar_url` resolution depend on unimplemented `B15`.
  - `get_current_user` uses permissive `auth.py` rather than `security.py` `TokenClaims`.
  - `delete_account` checks `Group.status == "active"` for sole-owner block (should verify whether `suspended` groups with unfinished cycles also block deletion).

#### B03 — Groups and Settings (`backend/app/modules/groups/`)
- **Implemented:** `POST /groups` (row-locks `group_counters`, assigns `EQ-NNNNNN`, seeds default `group_settings`, all 10 `approval_policies`, and owner membership #1), `GET/PATCH /groups/{id}` (optimistic `version` check, immutable schedule check after activation), `GET/PATCH /groups/{id}/settings` (draft-only), `POST /groups/{id}/activate` (validates preconditions and creates `scheduled` rounds in Gregorian or Ethiopian calendar with Pagume/month-end clamping), `suspend`, `resume`, `archive`, `GET/PUT /groups/{id}/approval-policies`.
- **Bugs & Gaps:**
  1. **Random draw activation bug (`groups/service.py:402` vs `799`):** `execute_draw` stores `draw.result = {"order": ordered_ids}`, while `activate_group` reads `draw.result.get("ordered_member_ids", [])`. Activating a `random_draw` group leaves all rounds with `recipient_membership_id = None`.
  2. **Incomplete `GroupSettingsHistory` snapshot (`groups/service.py:489`):** Stores `"settings": settings.reminder_days if settings else []` instead of the full settings snapshot (`D06 §4`).
  3. **Missing audit logs:** `update_settings` and `update_approval_policies` do not write audit records.
  4. **Platform admin bypass (`groups/router.py:51-52`):** `_require_group_reader` allows `is_platform_admin` to bypass group membership on `GET /groups/{id}`, `/settings`, `/approval-policies`, `/payout-order`, and `/draw`, violating `D03 B22` and `D07 §3` (and causing a crash on `/payout-order`).
  5. **Validation gaps:** `GroupCreateRequest` does not validate `currency` as valid ISO 4217 or `timezone` as a valid IANA name; `update_settings` does not validate `penalty_type`/`penalty_value` when `penalty_enabled=True`; `update_approval_policies` does not validate `approver_roles` or enforce owner-only policy constraints.
  6. **Missing `Idempotency-Key`:** Not enforced on `POST /groups`, `activate`, or `archive`.

#### B04 — Memberships, Invitations, Join Requests (`backend/app/modules/memberships/`)
- **Implemented:** `GET/POST /groups/{id}/members`, `GET/PATCH /members/{id}` (last-owner protection, phone masking for `member` role), `GET /members/{id}/financial-summary`, `suspend`, `reinstate`, `remove`, `replace`, invitations (`POST/GET /groups/{id}/invitations`, `DELETE /invitations/{id}`, `GET /invitations/{code}`, `POST /invitations/{code}/join` including claim flow), join requests (`GET /groups/{id}/join-requests`, `approve`, `reject`).
- **Critical Security & Functional Gaps:**
  1. **Broken Access Control (IDOR) in `memberships/router.py:205-270`:** `DELETE /invitations/{id}`, `POST /join-requests/{id}/approve`, and `POST /join-requests/{id}/reject` perform **zero** membership or role checks! Any authenticated user on the platform can revoke any group's invitation or approve/reject any group's join requests.
  2. **Hardcoded `caller_role="auditor"` pattern in `memberships/router.py`:** `get_member`, `update_member`, `get_financial_summary`, `suspend`, `reinstate`, `remove`, and `replace` fetch the member as `"auditor"` first just to extract `group_id` before calling `require_member`.
  3. **Stubbed `get_financial_summary` (`memberships/service.py:215-232`):** Hardcodes `"0.00"` for `total_contributions`, `total_penalties`, `outstanding_balance`, and `0` for `missed_payments_count` without querying `contribution_obligations`.
  4. **Incomplete `remove_member` & `replace_member`:** `remove_member` directly removes without B11 `member_remove` approval or checking outstanding obligations (`settle_arrears: acknowledge`); `replace_member` does not verify the member has not received a payout, does not handle future/unpaid obligations when `transfer_arrears` is true/false, and does not update scheduled rounds' `recipient_membership_id`.
  5. **`approve_join_request` bugs:** Hardcodes `display_name = f"Member {next_no}"` instead of looking up `User.display_name`, skips `rounds_total` (`MEMBER_LIMIT_REACHED`) check, and writes no audit log.
  6. **Missing join-request creation & rejection comment:** `JoinRequestCreate` exists in `schemas.py` with no endpoint to submit a join request; `reject_join_request` accepts no comment body (`D05 §3.4`).
  7. **Audit & Idempotency gaps:** `join_by_invitation`, `revoke_invitation`, `approve_join_request`, `reject_join_request` write no audit logs; `[idem]` endpoints do not enforce `Idempotency-Key`.

#### B05 — Payout Order and Draws (`backend/app/modules/groups/`)
- **Implemented:** `GET/PUT /groups/{id}/payout-order`, `POST/GET /groups/{id}/draw` (`secrets.SystemRandom`, SHA-256 hash).
- **Bugs & Gaps:**
  1. **Runtime crash on `GET /groups/{id}/payout-order` (`groups/router.py:197`):** `_require_group_reader` returns `None`, which is passed as `caller_membership` to `get_payout_order`, crashing with `AttributeError: 'NoneType' object has no attribute 'role'`.
  2. **Non-deferrable unique constraint:** In `202610250000_initial_schema.py`, `uq_memberships_payout_position` is not `DEFERRABLE INITIALLY DEFERRED`, so swapping two members' positions in `set_payout_order` will fail on real PostgreSQL.
  3. **Phone masking inconsistency:** `get_payout_order` partially masks phones (`+251***44`) for regular members, whereas `D03 B04`/`D07 §3` and `memberships/service.py` hide phone numbers completely (`None`) for `member` role.
  4. **Missing router tests** and missing `Idempotency-Key` enforcement.

#### B06 — Rounds and Obligations (`backend/app/modules/rounds/`)
- **Implemented:** `GET /groups/{id}/rounds`, `GET /groups/{id}/schedule`, `POST /groups/{id}/open-due-rounds`, `GET/PATCH /rounds/{id}`, `POST /rounds/{id}/open`, `POST /rounds/{id}/close`, `GET /rounds/{id}/obligations`, `GET /obligations/{id}`, plus DB `fn_payment_state`.
- **Critical Runtime Bug & Gaps:**
  1. **Every endpoint in `rounds/router.py` crashes at runtime:** Lines 38 and 47 call `require_member(group_id=..., user=..., session=..., allowed_roles=[...])`, which raises `TypeError` because `app/core/auth.py:require_member` takes only `(group_id, user, session)` and returns `MemberContext` (not `Membership`).
  2. **Uses `datetime.now(tz)` instead of injectable `Clock` (`rounds/service.py:41`):** Breaks deterministic time control in tests (`D03 §1`).
  3. **`close_round` missing checks:** Does not check `payout.status == 'completed'` or `require_reconciliation_on_close` (`B09`/`B10` not yet built), and `override=True` bypasses B11 `round_close_override` approval directly.
  4. **Incomplete `rules_snapshot`:** `_do_open_round` omits `payout_deduction_type`, `payout_deduction_value`, and `require_reconciliation_on_close` (required by `B09` and `B06` close).
  5. **Router signature/response deviations:** `open-due-rounds` is exposed as a group endpoint instead of an internal/worker job (`B12`); `GET /rounds/{id}/obligations` returns `list[ObligationResponse]` rather than paginated if needed, and no router tests exist.

#### B18 — Dashboard (`backend/app/modules/dashboard/`)
- **Implemented:** `GET /groups/{id}/dashboard` (basic officer & member shapes) and `GET /me/overview`.
- **Critical Runtime Bugs & Gaps:**
  1. **`GET /groups/{id}/dashboard` crashes at runtime:** Calls `require_member(..., allowed_roles=[...])` (`TypeError`), AND `DashboardService.get_group_dashboard` reads `caller_membership.id`, whereas `MemberContext` has `.membership_id` (`AttributeError`).
  2. **`mypy` bug in `dashboard/service.py:129-144`:** Reusing variable name `act_res` causes `mypy` to infer `int` on `AuditLog` rows.
  3. **Missing Phase 3/8 fields:** Officer view lacks `total_collected`, `total_paid_out`, `ledger_balance`, `next_three_deadlines`, `pending_approvals_count`; Member view lacks `recent_receipts`; `/me/overview` hardcodes `unread_count = 0`.

#### B19 — Audit Log Reads (`backend/app/modules/audit/`)
- **Implemented:** `GET /groups/{id}/audit-logs` (O, A only, keyset pagination, filters) and `GET /audit-logs/{id}`.
- **Security Gap:** `GET /audit-logs/{id}` skips role/ownership checks when `log.group_id is None`, letting any authenticated user read user-level audit entries belonging to other users.

---

### 4.2 Unimplemented Backend Modules (`0%` Built)

| Phase (`D10`) | Module | Dependencies | Key Deliverables Missing |
| --- | --- | --- | --- |
| **4** | **B15** Documents & Files | B01, B04 | `documents` & `document_links` tables, Supabase Storage private bucket client, magic-byte validation (`python-magic`), EXIF-stripping image re-encode, SHA-256, 60s signed URLs, locked-document check, orphan cleanup job, `POST /me/avatar` |
| **4** | **B10a** Ledger Writes & Opening Balance | B03 | `ledger_counters` & `ledger_entries` tables (append-only triggers + SHA-256 hash chain), `LedgerService.post(...)`, `GET /ledger`, `GET /cashbook`, `POST /ledger/opening-balance` |
| **4** | **B07** Payments & Receipts | B06, B10a, B15 | `payments`, `receipts`, `receipt_counters` tables + verified-payment trigger, submit/record-for-member/edit/withdraw/link-evidence/verify (row-locked obligation, principal/penalty split, gapless receipt, separation of duties)/reject/reverse, receipt view & PDF |
| **5** | **B11** Approvals | B04 | `approval_requests` & `approval_decisions` tables (DB self-approval trigger), validator/executor registry, `202` async creation with payload hash, `GET /approvals`, `decide`, `cancel`, expiry job, wiring into B04/B06/B07/B08/B09/B10b/B14/B21 |
| **5** | **B08** Penalties | B06, B07, B11 | `penalties` table, `apply_penalties` daily job (fixed/%/recurring `w<n>`/cap), `GET /penalties`, `POST /penalties/{id}/waive` via B11 |
| **5** | **B09** Payouts | B06, B07, B10a, B11 | `payouts` table (partial unique index per round), preview, prepare (`payout_approve`), complete (10-min re-auth `AUTH_REAUTH_REQUIRED`, `payout` + `fee` ledger entries), cancel |
| **6** | **B10b** Expenses, Reconciliations, Adjustments | B03, B10a, B11 | `expenses`, `reconciliations`, `reconciliation_lines` tables, expense submit/cancel/post (`expense_post`), counted-vs-ledger reconciliation & resolve (`reconciliation_accept` / `ledger_adjustment`), adjustments & single-use reversals |
| **6** | **B16** Reports & Exports | B06–B10b, B13, B14 | `report_jobs` table, 8 report endpoints (`collection`, `outstanding`, `payouts`, `cashbook`, `punctuality`, `round/{no}`, `settlement`, `members/{id}/statement`), sync streaming (≤2,000 rows) + async `report_jobs`, Noto Sans Ethiopic Amharic PDF + `openpyxl` XLSX |
| **7** | **B13** Announcements & Meetings | B04 | `announcements`, `announcement_comments`, `meetings`, `meeting_attendance`, `meeting_decisions` tables, announcements/comments/hiding, meetings/RSVP/attendance/minutes (`version` lock)/decisions |
| **7** | **B14** Polls, Votes, Rule Changes | B03, B04, B13 | `polls`, `poll_options`, `votes`, `rule_changes` tables, poll/proposal creation, `PUT /polls/{id}/vote`, `close_polls` job, quorum/threshold evaluation, `rule_change_apply` + `group_settings_history` |
| **8** | **B12** Notifications & Worker | All event sources | `notifications` & `notification_deliveries` tables, **Procrastinate worker (`app/worker.py`)** with all 13 scheduled jobs, FCM push + `SmsGateway` interface, retry backoff (5 attempts), `GET /notifications`, `read`/`read-all` |
| **8** | **B17** Search | B04–B15 | `pg_trgm` GIN indexes, `GET /groups/{id}/search` (2–64 chars, max 20/type, role-scoped, Amharic + Latin) |
| **9** | **B20** Offline Sync | B07, B12, B13, B14 | `GET /sync/since` (tombstones, role-scoped) & `POST /sync/changes` (up to 20 items, `op_id` idempotency, 14-day `STALE` rejection) |
| **9** | **B21** Group Closure & Settlement | B06–B16 | `GET /groups/{id}/closure-check`, `POST /groups/{id}/close` (`group_close` approval + settlement report), `POST /groups/{id}/archive` |
| **9** | **B22** Platform Admin | B02, B03 | `/admin/*` endpoints (users list/disable/enable, groups list/suspend, stats, feature flags, app config) enforcing `is_platform_admin` + `aal2` MFA, zero financial/contact leakage |

---

## 5. Database Schema Audit (`D06`)

- **Implemented Tables (18 / 44):** `users`, `device_tokens`, `notification_preferences`, `idempotency_keys`, `group_counters`, `equb_groups`, `group_settings`, `group_settings_history`, `approval_policies`, `memberships`, `invitations`, `join_requests`, `draws`, `contribution_rounds`, `contribution_obligations`, `audit_logs`, `feature_flags`, `app_config`.
- **Missing Tables (26 / 44):** `payments`, `receipts`, `receipt_counters`, `penalties`, `payouts`, `expenses`, `ledger_counters`, `ledger_entries`, `reconciliations`, `reconciliation_lines`, `approval_requests`, `approval_decisions`, `announcements`, `announcement_comments`, `meetings`, `meeting_attendance`, `meeting_decisions`, `polls`, `poll_options`, `votes`, `rule_changes`, `notifications`, `notification_deliveries`, `documents`, `document_links`, `report_jobs`.
- **Schema Integrity & Security Gaps in Existing Migrations:**
  1. **No Row-Level Security (RLS):** Neither migration enables RLS (`ALTER TABLE ... ENABLE ROW LEVEL SECURITY`) or creates `app_backend` / `app_migrator` roles (`D06 §1`, `D07 §11`).
  2. **`uq_memberships_payout_position` not deferrable:** Must be `DEFERRABLE INITIALLY DEFERRED` to allow reordering positions.
  3. **Missing partial unique index on `join_requests`:** Needs `UNIQUE (group_id, user_id) WHERE status = 'pending'`.
  4. **Missing `interval_days` constraint on `equb_groups`:** Needs `CHECK ((frequency = 'custom_days' AND interval_days BETWEEN 1 AND 365) OR (frequency <> 'custom_days' AND interval_days IS NULL))`.
  5. **`users.email` type:** Stored as `Text` instead of `citext` (even though `citext` extension is enabled).
  6. **No GIN search indexes** (`pg_trgm`) yet on `memberships.display_name`.

---

## 6. Web, Mobile, Shared Packages, and Testing Gaps

- **Web (`frontend/frontend/`):** Contains only `create-vite` JavaScript boilerplate (`App.jsx`, `App.css`, `vite.config.js`). Needs conversion/restructure to TypeScript 5 strict, Tailwind CSS + design tokens, Radix UI, React Router, TanStack Query, React Hook Form + Zod, generated OpenAPI client (`openapi-typescript`/`openapi-fetch`), `@supabase/supabase-js`, `i18next` (`en`/`am`), Sentry, Vitest + MSW + `axe-core`, and Playwright (`D04`, `D08`).
- **Mobile (`mobile/`):** Contains only `flutter create` boilerplate (`lib/main.dart`). Needs `very_good_analysis` (or strict analyzer), `flutter_riverpod`, `go_router`, Dio `ApiClient` with 7-interceptor chain, `supabase_flutter`, Drift + SQLCipher (`ADR-007`), `flutter_secure_storage`, `firebase_messaging`, `local_auth`, ARB localization + bundled `Inter` and `Noto Sans Ethiopic` fonts, Ethiopian calendar converter, `core/widgets/`, all feature screens, and widget/golden/integration tests (`D05`, `D08`).
- **Shared Contracts (`packages/`):** `openapi.json` snapshot, `test-vectors/` (`calendar.json`, `money.json`, `payment-state.json`, `penalty.json`, `payout.json`), `design-tokens/tokens.json` + generators, and `i18n/en.json` + `am.json` + completeness CI check do not exist yet.
- **Testing Gaps (`D08`):** Zero PostgreSQL integration tests, zero `hypothesis` property tests on financial modules, zero concurrency tests (`asyncio.gather`), zero generated permission-matrix or cross-group 404 isolation tests, zero data integrity SQL invariant checks, and zero client/E2E tests.
