# D02 Technology Stack and Technical Architecture Plan

Oct 24, 2026 · @solomon

The system is one FastAPI backend serving a React web app and a Flutter mobile app, with Supabase providing PostgreSQL, identity, and file storage. This document fixes the tools, versions, structure, and technical decisions every phase relies on.

## 1. Core decisions

| Decision | Choice | Reason |
| --- | --- | --- |
| Business logic location | FastAPI only | One set of financial rules for both clients |
| Database access | Backend only, through a dedicated Postgres role | Clients never query tables; RLS stays on as a second barrier |
| Identity | Supabase Auth; FastAPI validates tokens | Less to build and maintain |
| Schema ownership | Alembic migrations in the repo | Reviewable, repeatable; no dashboard edits |
| Repository | One monorepo | Shared contracts, tokens, i18n, test vectors |
| API style | REST, JSON, OpenAPI 3.1 generated from code | Typed clients for both apps |
| Background work | Postgres-backed job queue (Procrastinate) in a separate worker process | No Redis to run; jobs survive restarts |
| Files | Backend-proxied upload to private Supabase Storage | Authorization and validation in one place |
| Mobile offline | Read cache plus a small write queue for whitelisted actions | Matches the feature scope without a sync engine |
| Payments | Recorded only, never processed | Scope and regulatory limits |
| Money | `NUMERIC(14,2)`, strings in JSON | No floating-point errors |

## 2. Technology stack and versions

Versions are major-version targets. In Phase 1, confirm the latest stable release of each item on its official release page, pin exact versions in lockfiles, and record them in `docs/versions.md`. Do not upgrade major versions during a phase without an ADR.

| Area | Technology | Target | Notes |
| --- | --- | --- | --- |
| Language (backend) | Python | 3.13 | Package manager: `uv` |
| API framework | FastAPI + Uvicorn (behind Gunicorn) | latest 0.x stable | Async endpoints |
| Validation | Pydantic | 2.x | Settings via `pydantic-settings` |
| ORM and migrations | SQLAlchemy (async) + Alembic | 2.x / latest | Driver: `asyncpg` |
| Job queue | Procrastinate | latest stable | Periodic tasks for reminders, penalties |
| Database | PostgreSQL on Supabase | 17 | Extensions: `pgcrypto`, `pg_trgm`, `citext` |
| Identity and storage | Supabase Auth and Storage | hosted | JWT verified with the project JWKS |
| Language (web) | TypeScript | 5.x strict | Node.js LTS (24 or 22) with `pnpm` |
| Web framework | React + Vite | React 19 | SPA; no server rendering needed |
| Mobile | Flutter + Dart | latest stable | Android and iOS; pin with `fvm` |
| Push | Firebase Cloud Messaging | hosted | Covers Android and iOS (APNs via FCM) |
| SMS | Provider interface with one Ethiopian-reachable gateway | chosen in Phase 0 | Optional per group |
| Error tracking | Sentry | hosted | All three apps |
| CI/CD | GitHub Actions | hosted |  |
| Containers | Docker | latest | API, worker, local services |

Compatibility targets: web on the last two versions of Chrome, Edge, Firefox, and Safari; Android minSdk 24 (Android 7.0); iOS 15 or later (confirm against Flutter’s current minimum). Right-to-left support is not required (Amharic is left-to-right).

## 3. System architecture

```text
+-------------------+      +--------------------+
|  React web app    |      |  Flutter mobile    |
|  (Vercel/Netlify) |      |  (Android, iOS)    |
+---------+---------+      +----------+---------+
          | HTTPS, JWT               | HTTPS, JWT
          v                          v
     +--------------------------------------+        +-----------------+
     |        FastAPI  /api/v1              |------->| Supabase Auth   |
     |  routers > services > repositories   | JWKS   +-----------------+
     +----+------------------+--------------+
          |                  |      \
          | SQL (asyncpg)    |       \ Storage API (service role)
          v                  v        v
   +-------------+     +-----------+  +-------------------+
   | PostgreSQL  |<----| Worker    |  | Supabase Storage  |
   | (Supabase)  |     | (queue)   |  | private buckets   |
   +-------------+     +-----+-----+  +-------------------+
                             |
                +------------+-------------+
                v                          v
          FCM push                    SMS gateway
```

| From | To | Protocol | Rules |
| --- | --- | --- | --- |
| Web and mobile | Supabase Auth | HTTPS (SDK) | Sign-up, sign-in, refresh, password reset only |
| Web and mobile | FastAPI | HTTPS, JSON | All business operations; `Authorization: Bearer <access token>` |
| FastAPI | PostgreSQL | TLS, pooled connections | Role `app_backend`; transaction per request |
| FastAPI | Supabase Storage | HTTPS | Service-role key, server only |
| Worker | PostgreSQL | Same database | Reads job queue; runs scheduled tasks |
| Worker | FCM and SMS gateway | HTTPS | Retries with backoff, delivery logged |

The web and mobile apps never talk to PostgreSQL or Storage directly.

## 4. Repository structure

```text
equb/
  apps/
    web/                 # React app
    mobile/              # Flutter app
  services/
    api/                 # FastAPI app, worker, migrations
      app/modules/<name>/  # router, schemas, service, repository, models, errors, tests
      app/core/            # config, db, security, errors, idempotency, audit, pagination
      migrations/
      tests/
  packages/
    contracts/           # openapi.json snapshot, test-vectors/, error codes
    design-tokens/       # tokens.json and generators
    i18n/                # en.json, am.json and generators
  infra/                 # Dockerfiles, deployment config, scripts
  docs/                  # plans D00-D10, adr/, open-questions.md, versions.md, runbooks/
  .github/workflows/
  Makefile
```

## 5. Development environment setup

Prerequisites: Git, Docker, `make`, Node.js LTS with `pnpm`, Python 3.13 with `uv`, Flutter (via `fvm`), Supabase CLI, Android Studio, and Xcode for iOS builds.

1. Clone the repository and copy `.env.example` files in `services/api`, `apps/web`, and `apps/mobile` to `.env` / `.env.local`.
2. `make db-up` starts local Supabase (Postgres, Auth, Storage) through the Supabase CLI.
3. `make api-install && make migrate && make seed` installs dependencies, applies Alembic migrations, and loads sample data (one demo group, five members, all roles).
4. `make api-dev` runs the API at `http://localhost:8000` with docs at `/docs`; `make worker-dev` runs the worker.
5. `make web-dev` runs the web app at `http://localhost:5173`; `make mobile-run` runs the Flutter app against the local API.
6. `make gen` regenerates the OpenAPI snapshot, typed clients, design tokens, and i18n resources. `make test` runs all suites; `make lint` runs all linters.

Required environment variables are listed by name in D09 §5. `.env` files are never committed.

## 6. Libraries and packages

| App | Libraries |
| --- | --- |
| Backend | fastapi, uvicorn, gunicorn, pydantic, pydantic-settings, sqlalchemy, asyncpg, alembic, pyjwt (with JWKS client), httpx, procrastinate, structlog, sentry-sdk, python-multipart, python-magic, reportlab or weasyprint, openpyxl, slowapi, orjson |
| Backend dev | pytest, pytest-asyncio, pytest-cov, httpx, testcontainers, factory-boy, hypothesis, schemathesis, ruff, mypy, pip-audit, freezegun |
| Web | react, react-router, @tanstack/react-query, react-hook-form, zod, openapi-typescript and openapi-fetch, @supabase/supabase-js (auth only), i18next and react-i18next, decimal.js (display parsing only), date handling through the shared calendar module, a headless UI kit (Radix UI) with Tailwind CSS driven by the design tokens, @sentry/react |
| Web dev | vitest, @testing-library/react, msw, playwright, eslint, prettier, axe-core |
| Mobile | flutter\_riverpod, go\_router, dio, supabase\_flutter (auth only), drift and sqlite3, flutter\_secure\_storage, firebase\_messaging, flutter\_local\_notifications, intl and generated ARB localization, image\_picker, image compression, file\_picker, app\_links, connectivity\_plus, sentry\_flutter, decimal |
| Mobile dev | flutter\_test, integration\_test, mocktail, golden tests, very\_good\_analysis |

Add a dependency only with a stated reason in the pull request (D01 §16). Prefer well-maintained packages with permissive licenses.

## 7. Authentication and authorization (summary; full plan in D07)

- Sign-in happens with Supabase Auth in the clients. Every API call carries the access token.
- FastAPI verifies the signature against the Supabase JWKS (cached), then checks `iss`, `aud`, `exp`, and `sub`. The `sub` maps to `users.id`.
- Roles are never trusted from the token. The API loads the membership (role and status) for the group in the path on each request.
- Only one claim is used from the token’s app metadata: `is_platform_admin`.
- Row-level security is enabled on every table with no policies for `anon` and `authenticated`, so direct client access is denied even if a key leaks.

## 8. API design standards

- Base path `/api/v1`. Resource nouns in plural kebab-case. Group-scoped collections live under `/groups/{group_id}/...`; single resources are addressed by id and still checked against the caller’s membership.
- Verbs: `GET` read, `POST` create or action, `PATCH` partial update, `DELETE` only for non-financial data. Actions use `POST /resource/{id}/<action>` (for example `/payments/{id}/verify`).
- Headers: `Authorization`, `Idempotency-Key` (required for the endpoints marked in D03), `Accept-Language` (`en` or `am`), `X-Request-ID` (generated if absent and returned).
- Pagination, errors, and money formats follow D01 §10. Filtering uses explicit query parameters (`status`, `from`, `to`, `member_id`); sorting uses `sort=field` or `sort=-field` from an allowed list.
- Concurrency: resources that users edit concurrently return `version` (integer). Updates send `If-Match` or a `version` field; a mismatch returns `409 CONFLICT`.
- Rate limits: 60 requests per minute per user by default, 10 per minute on auth-adjacent and upload endpoints, 429 with `Retry-After`.
- OpenAPI is generated from code. CI compares it with `packages/contracts/openapi.json`; breaking changes fail the build unless an ADR approves them. Typed clients are generated for web (TypeScript) and mobile (Dart).
- Deprecation: keep a deprecated endpoint for at least two mobile releases; return `Deprecation` and `Sunset` headers.

## 9. Database management

- PostgreSQL 17 through the Supabase pooler. Use session mode, or transaction mode with prepared statement caching disabled in asyncpg.
- All changes through Alembic. Migrations are forward-only in production, tested on a clean database and on a copy of the previous schema in CI. Destructive changes follow expand and contract (D01 §13).
- Local and CI databases use the same major Postgres version as production.
- Full schema, constraints, and retention rules are in D06.

## 10. Background jobs and notifications

- A separate worker process runs Procrastinate tasks: open rounds, mark obligations late and overdue, apply penalties, send reminders, close polls, send meeting reminders, generate large reports, clean temporary files, verify ledger integrity, and retry failed deliveries.
- Tasks are idempotent and safe to run twice. Each task logs start, end, and counts.
- Notification channels: in-app (stored), push (FCM), SMS (gateway interface). Templates are keyed and rendered in the recipient’s language.

## 11. File storage

- Private buckets only. Path pattern `groups/{group_id}/{kind}/{uuid}.{ext}`.
- Upload through the API (multipart, max 10 MB). Allowed types: JPEG, PNG, WebP, PDF. Mobile compresses photos to under 2 MB before upload.
- Downloads use signed URLs valid for 60 seconds, issued after a permission check.

## 12. Mobile offline architecture

- Reads: responses for the active group’s schedules, obligations, receipts, statements, announcements, meetings, and polls are cached in SQLite (Drift) with a `fetched_at` time. The UI shows cached data with an “as of” label when offline.
- Writes: only these actions can be queued offline: submit a payment confirmation (with evidence file), cast a vote, mark notifications read, and RSVP to a meeting. Each queued item holds an idempotency key and replays through `POST /sync/changes`.
- Never queued: verification, approvals, payouts, adjustments, settings, role changes.
- Conflicts return per-item results; the app shows failed items with a reason and lets the user retry or discard.
- Cache is encrypted at rest through SQLCipher or an equivalent option decided in Phase 1 (ADR), and cleared on sign-out.

## 13. Testing and CI/CD

- Test strategy is in D08. Pipelines: `ci.yml` on every pull request (lint, type check, unit, integration with a real Postgres service, OpenAPI diff, i18n check, build web, build Android debug); `deploy-staging.yml` on merge to `main`; `release.yml` on version tags for production and store builds.
- Environments and promotion are in D09.

## 14. Hosting, monitoring, backups, maintenance

- Supabase project region: the available region with the lowest measured latency from Addis Ababa. API and worker run in the same region as the database.
- API and worker: Docker images deployed to a container host (default Fly.io; alternatives Render, Railway, or a VPS with Caddy). Web: static hosting with a CDN (Vercel, Netlify, or Cloudflare Pages).
- Monitoring, backups, restore drills, patching, and key rotation are defined in D09.
- Personal data: confirm Ethiopian data protection obligations and cross-border storage requirements with legal advice before the pilot.

## 15. Decision log and open decisions

| ID | Decision or open item | Status |
| --- | --- | --- |
| ADR-001 | Monorepo with shared contracts, tokens, i18n | Decided |
| ADR-002 | Backend-only database access; RLS deny-all | Decided |
| ADR-003 | Procrastinate job queue instead of Redis-based queue | Decided |
| ADR-004 | Backend-proxied file upload | Decided |
| ADR-005 | Mobile offline: read cache plus whitelisted write queue | Decided |
| ADR-006 | SMS gateway selection | Open: decide in Phase 0 |
| ADR-007 | Mobile cache encryption approach | Open: decide in Phase 1 |
| ADR-008 | Container host for API and worker | Open: decide in Phase 1 |
| ADR-009 | Ethiopian calendar library vs in-house converter | Open: decide in Phase 1 against test vectors |
| ADR-010 | Supabase region | Open: measure in Phase 1 |
