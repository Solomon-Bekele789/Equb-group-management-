# Equb (`Gekub`) — Community Rotating Savings & Credit (Equb) Platform

**Equb (`Gekub`)** is a bilingual (English & Amharic), dual-calendar (Ethiopian & Gregorian) financial record-keeping and group governance platform for Ethiopian **Equb** rotating savings groups.

> **Record-keeping scope:** Gekub records contributions, receipts, penalties, payouts, expenses, reconciliations, and community governance decisions. Money movement happens externally (cash or bank transfer with evidence attachments); no payment-processor money movement is built in.

---

## Current Project Status

| Layer | Implementation Status | Local Verification | Notes / Remaining Work |
| :--- | :--- | :--- | :--- |
| **Backend API (`backend/`, `B01`–`B22`)** | All `21` modules & Alembic Phase 1–9 migrations implemented (`132` OpenAPI paths) | `ruff format --check` (`172` files), `ruff check` (`0` errors), `mypy app` (`131` files), `pytest -m "not integration"` (`263 passed`) | Live PostgreSQL integration/RLS tests (`tests/integration/`), real SMS gateway integration (`ADR-006`), and load runs (`k6_baseline.js`) await live Postgres/staging. |
| **Background Worker (`backend/app/worker.py`)** | All `13` scheduled/async Procrastinate jobs implemented | Covered by worker unit tests in `pytest -m "not integration"` | Push & SMS default to stub gateways when live provider keys are not configured. |
| **Shared Contracts (`packages/`)** | OpenAPI snapshot, shared vectors, design tokens (CSS + Dart), EN/AM i18n (`126` keys) | `export_openapi.py --check`, `check_i18n.py`, and shared-vector suites pass | ERD generation (`docs/erd/`) pending Phase 10 DB export. |
| **Web Client (`frontend/`, Phases 1–9)** | All `13` React page modules + `/admin/*` + Playwright specs (`8` flows) | `tsc --noEmit`, `oxlint` (`0` errors), `vitest run` (`11 passed` with MSW + `axe-core`), `vite build` (`206.39 kB` gzip JS), `playwright test --list` (`8` tests) | Headless Chromium E2E execution awaits Chromium install & live staging stack. |
| **Mobile Client (`mobile/`, Flutter/Dart)** | App screens, `38` GoRouter routes, `ApiClient`, EN/AM localization & sync queue logic written | Not executed locally (Flutter/Dart SDK not installed on this workstation) | Requires Flutter SDK run (`flutter pub get`, `analyze`, `test`), replacing in-memory `AppDatabase` cache/queue with on-disk Drift/SQLCipher tables, and adding `mobile/assets/fonts/` TTF files. |
| **Ops & Production (`D10` Phases 10–12)** | Dockerfiles, `docker-compose.yml`, GitHub Actions (`ci`, `deploy-staging`, `release`, `backup`), runbooks | Query budget contract test passing | Staging pilot (2+ rounds), OWASP ASVS L2 / ZAP scan, backup restore drill, remaining runbooks (`deploy-hotfix`, `rollback-migration`, `rotate-secrets`), and production rollout open. |

See [docs/Local Implementation Roadmap.md](docs/Local%20Implementation%20Roadmap.md) and [docs/D10 Phased Implementation Roadmap.md](docs/D10%20Phased%20Implementation%20Roadmap.md) for the itemized tracker.

---

## System Architecture

```mermaid
flowchart LR
  Web["Web SPA (React 19 + Vite 8 + Tailwind v4)"] --> API["FastAPI Backend (Python 3.13, /api/v1)"]
  Mobile["Mobile App (Flutter + Riverpod + GoRouter)"] --> API
  Mobile <--> Offline["Offline Cache & 4-Action Sync Queue"]
  API --> DB["PostgreSQL 17 (Supabase / SQLAlchemy Async)"]
  Worker["Procrastinate Worker (13 Jobs)"] --> DB
  API --> Auth["Supabase Auth (RS256/ES256 JWKS) & Storage"]
  Worker --> Gateways["FCM Push & HTTP SMS Gateways"]
```

---

## Key Features Implemented

### Group Lifecycle, Governance & Access Control
- **5 Strict Roles:** `owner`, `treasurer`, `secretary`, `member`, `auditor` enforced on every group endpoint with cross-group isolation (`404` for non-members) and redacted audit logs (`B19`).
- **Lifecycle State Machine:** `draft -> active -> suspended -> completed -> archived` (`archived` is read-only across services).
- **Round Schedules & Calendars:** Full **Ethiopian** (`13` months including *Pagume*) and **Gregorian** date conversion & schedule generation (`weekly`, `biweekly`, `monthly`, `custom_days`), plus IANA timezone-aware cutoffs (default `Africa/Addis_Ababa`).
- **Payout Order & Random Draw:** Fixed rotation management and cryptographic shuffle (`POST /groups/{id}/draw`) producing verifiable SHA-256 draw hashes before activation.
- **Communication & Governance (`B13`, `B14`):** Pinned announcements, moderated comments, meetings with RSVP/attendance/version-checked minutes/decisions, multi-option polls, and `rule_change` proposals with quorum/threshold evaluation and `group_settings_history` versioning (applied strictly to future scheduled rounds).
- **Platform Admin Console (`B22`):** Dedicated `/admin/*` API & UI routes enforcing `is_platform_admin` + `aal2` MFA, exposing operational counts, user/group suspension, feature flags, and app config without exposing financial records.

### Financial Integrity & Reporting
- **Idempotency Keys:** Mandatory `Idempotency-Key` enforcement on state-changing financial and governance mutations (`[idem]`), storing response snapshots safely.
- **Payments & Receipts (`B07`):** Member submissions and officer-recorded cash/bank payments, verified-immutability rules, separation of duties (submitter cannot verify own payment), principal-first allocation across contribution & penalties, and sequential receipt numbering (`receipt_counters`) with ReportLab PDF generation.
- **Hash-Chained Ledger (`B10a` & `B10b`):** Sequential `ledger_counters`, SHA-256 entry chaining (`verify-chain` endpoint & nightly verification job), opening balance, outflow overdraft checks (`INSUFFICIENT_FUNDS`), expenses, counted-cash reconciliations, adjustments, and single-use reversals.
- **Multi-Signature Approvals (`B11`):** Registry & atomic executor framework covering `payout_approve`, `payment_reverse`, `penalty_waive`, `member_remove`, `round_close_override`, `expense_post`, `ledger_adjustment`, `reconciliation_accept`, `rule_change_apply`, and `group_close` (self-approval blocked).
- **Penalties & Payouts (`B08`, `B09`):** Automated one-time or recurring weekly overdue penalties capped at `penalty_cap`, gross/net payout computation with arrears & fee deductions, and fresh `10`-minute `amr` password re-authentication (`AUTH_REAUTH_REQUIRED`) for payout completion.
- **Reports & Async Exports (`B16`):** Collection, Outstanding, Payout History, Cashbook, Punctuality, Round Detail, Final Settlement, and Member Statement reports exported as JSON, **PDF** (with Ethiopic font support), and **Excel (`.xlsx`)**, switching automatically to background `report_jobs` above `2,000` rows.

### Engagement, Offline Sync & Group Closure
- **Notifications (`B12`), Search (`B17`) & Dashboards (`B18`):** Deduplicated in-app/push/SMS delivery queue with backoff, per-category user preferences, role-scoped trigram/ILIKE search (`en` + Amharic), and live officer/member dashboards.
- **Offline Incremental Sync (`B20`):** Cursor + tombstone `GET /sync/since` and bounded batch `POST /sync/changes` (up to `20` items, `14`-day stale rejection).
- **Group Closure (`B21`):** Multi-gate closure readiness checklist (`closure-check`), approval-gated close producing a settlement report document, and final archiving.

---

## Repository Structure

```text
Gekub/
├── backend/                  # FastAPI + SQLAlchemy 2 Async + Alembic + Procrastinate
│   ├── app/
│   │   ├── core/             # auth, config, clock, database, errors, idempotency, money, security
│   │   ├── models/           # SQLAlchemy ORM models
│   │   ├── modules/          # 21 domain modules (B02–B22)
│   │   ├── seed.py           # Idempotent reference/flag seed script
│   │   └── worker.py         # Procrastinate worker & 13 scheduled/async tasks
│   ├── migrations/           # Alembic migrations (Phase 1–3, Phase 4–5, Phase 6–9)
│   ├── tests/                # Unit, module, property (Hypothesis), concurrency, performance & integration tests
│   ├── Dockerfile            # API container image
│   └── Dockerfile.worker     # Worker container image
├── frontend/                 # React 19 + TypeScript + Vite 8 + Tailwind v4 SPA
│   ├── src/pages/            # 13 feature page modules + /admin console
│   ├── src/components/       # Accessible Radix + Tailwind UI primitives & AppShell
│   ├── src/lib/              # Calendar, Money, OpenAPI fetch client, i18n helpers
│   ├── src/test/             # Vitest + MSW + axe-core accessibility & flow suites
│   └── e2e/                  # Playwright E2E spec suite (8 critical flows)
├── mobile/                   # Flutter + Riverpod + GoRouter client (Dart ^3.5)
│   ├── lib/core/             # Theme, EN/AM localization, Ethiopian calendar, ApiClient, sync queue
│   ├── lib/features/         # Auth, dashboard, groups, rounds, payments, treasury, communication, etc.
│   └── test/                 # Calendar, offline sync queue & widget tests
├── packages/
│   ├── contracts/            # Canonical openapi.json snapshot + shared JSON test vectors
│   ├── design-tokens/        # Design token source + CSS/Dart generators
│   └── i18n/                 # Canonical en.json & am.json (126 keys) + parity checker & generators
├── docs/                     # Planning specs D00–D10, ADRs 0001–0010, roadmap & operational runbooks
├── .github/workflows/        # ci.yml, deploy-staging.yml, release.yml, backup.yml
├── docker-compose.yml        # Local PostgreSQL 17 + API + Worker stack
└── Makefile                  # Common dev, migration, seed, codegen, lint, and test targets
```

---

## Tech Stack

- **Backend:** Python `3.13+`, FastAPI `0.162`, Uvicorn, Pydantic v2, SQLAlchemy `2.1` (`asyncpg`), Alembic, Procrastinate (`psycopg`), PyJWT + `cryptography` (JWKS), ReportLab, `openpyxl`, Pillow, `structlog`, `slowapi`, `sentry-sdk`.
- **Database & Auth:** PostgreSQL `17` (`pg_trgm`, `citext`, RLS), Supabase Auth & Storage.
- **Web Frontend:** Node `v26` (or compatible LTS), React `19`, TypeScript, Vite `8`, Tailwind CSS v4, Radix UI, React Router `7`, TanStack Query `5`, React Hook Form + Zod `4`, `openapi-fetch`, `i18next`.
- **Mobile Frontend:** Flutter (`Dart ^3.5.0`), `flutter_riverpod`, `go_router`, `dio`, `supabase_flutter`, `drift` / `sqlcipher_flutter_libs`, `flutter_secure_storage`, `firebase_messaging`, `local_auth`, `flutter_image_compress`.

---

## Getting Started (Local Development)

### 1. Environment Configuration

Copy the backend environment template and supply your PostgreSQL and Supabase settings:

```bash
cp backend/.env.example backend/.env
```

Generate a 64+ character `SECRET_KEY`:

```bash
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

Required variables in `backend/.env` (see [backend/.env.example](backend/.env.example)):

- `ENVIRONMENT` (`local` | `staging` | `production`)
- `DATABASE_URL` (`postgresql+asyncpg://...`, pooler port) & `DATABASE_URL_DIRECT` (`postgresql+asyncpg://...`, direct port for Alembic)
- `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWKS_URL`
- `SECRET_KEY` (`>= 64` chars), `ALLOWED_ORIGINS`, `API_BASE_URL`

### 2. Run via Docker Compose (Postgres + API + Worker)

```bash
docker compose up --build
```

Once Postgres is healthy, apply migrations and seed baseline reference data:

```bash
make migrate
make seed
```

### 3. Run Native Services (`Makefile`)

With [`uv`](https://docs.astral.sh/uv/) and PostgreSQL available:

```bash
# Backend dependencies, DB migrations & seed
make api-install
make migrate
make seed

# Start FastAPI server (http://localhost:8000) and Procrastinate worker
make api-dev
make worker-dev

# Start Web SPA (http://localhost:5173)
cd frontend && npm install
npm run dev
```

On Windows PowerShell without `make` / `uv`, you can run the backend virtualenv directly from `backend/`:

```powershell
Set-Location backend
.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

### 4. Regenerating Shared Contracts, Tokens & Localization

When backend schemas, design tokens, or `packages/i18n/{en,am}.json` change:

```bash
make gen
cd frontend && npm run gen:api
```

---

## Verification, Linting & Testing

### Backend (`backend/`)

```bash
# Formatting, lint, strict typechecking, i18n parity & OpenAPI drift checks
make lint

# Unit, property (Hypothesis), mock-concurrency, router & query-budget tests
.venv/Scripts/pytest.exe -m "not integration" -v   # Linux/macOS: uv run pytest -m "not integration" -v

# Full PostgreSQL integration suite (requires live PostgreSQL instance)
uv run pytest -m integration -v
```

### Web Client (`frontend/`)

```bash
cd frontend
npm run typecheck     # tsc --noEmit
npm run lint          # oxlint
npm test              # vitest run (MSW + axe-core accessibility tests)
npm run build         # tsc --noEmit && vite build
npm run e2e           # Playwright E2E suite (requires Chromium binary & running stack)
```

### Mobile Client (`mobile/`)

Requires a workstation with the Flutter SDK installed and font assets placed in `mobile/assets/fonts/`:

```bash
cd mobile
flutter pub get
flutter analyze
flutter test
```

---

## Documentation & Runbooks

| Document | Topic |
| :--- | :--- |
| [docs/D00 Document Map and Shared Decisions.md](docs/D00%20Document%20Map%20and%20Shared%20Decisions.md) | Document index & shared conventions |
| [docs/D01 Product Requirements and Design System.md](docs/D01%20Product%20Requirements%20and%20Design%20System.md) | Product spec, roles, design tokens |
| [docs/D02 Architecture and Module Spec.md](docs/D02%20Architecture%20and%20Module%20Spec.md) | Architecture, ADRs & job architecture |
| [docs/D03 Backend Development Plan.md](docs/D03%20Backend%20Development%20Plan.md) | Backend module specs `B01`–`B22` |
| [docs/D04 Web Client Development Plan.md](docs/D04%20Web%20Client%20Development%20Plan.md) | Web SPA requirements & pages |
| [docs/D05 Mobile Client Development Plan.md](docs/D05%20Mobile%20Client%20Development%20Plan.md) | Flutter architecture, routes & offline sync |
| [docs/D06 Database Design and Data Management Plan.md](docs/D06%20Database%20Design%20and%20Data%20Management%20Plan.md) | Schema, RLS, triggers & constraints |
| [docs/D07 Security and Access Control Plan.md](docs/D07%20Security%20and%20Access%20Control%20Plan.md) | Auth, separation of duties, re-auth, threat model |
| [docs/D08 Testing Strategy and Test Plan.md](docs/D08%20Testing%20Strategy%20and%20Test%20Plan.md) | Test pyramid, E2E flows, pilot criteria |
| [docs/D09 Deployment Environments and Operations Plan.md](docs/D09%20Deployment%20Environments%20and%20Operations%20Plan.md) | Staging/prod infra, CI/CD, backups |
| [docs/D10 Phased Implementation Roadmap.md](docs/D10%20Phased%20Implementation%20Roadmap.md) | 12-phase delivery roadmap & checklist |
| [docs/Project Assessment Report.md](docs/Project%20Assessment%20Report.md) | Initial codebase gap assessment |
| [docs/Local Implementation Roadmap.md](docs/Local%20Implementation%20Roadmap.md) | Staged local implementation tracker |
| [docs/runbooks/deployment.md](docs/runbooks/deployment.md) | Staging & release deployment procedure |
| [docs/runbooks/restore-drill.md](docs/runbooks/restore-drill.md) | Backup restore drill procedure |
| [docs/runbooks/incident-response.md](docs/runbooks/incident-response.md) | Incident response playbook |
