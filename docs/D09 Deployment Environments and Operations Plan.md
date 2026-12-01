# D09 Deployment, Environments, and Operations Plan

Oct 24, 2026 · @solomon

This document defines every environment, the CI/CD pipelines, the secret and configuration inventory, backup and recovery procedures, monitoring, and maintenance processes. Other documents reference specific sections: D02 §5 points to §5, D02 §13 to §6, D06 §12 to §7, D07 §11 to §4. If an operational procedure is not described here, it does not exist yet and must be written before it is needed.

## 1. Environment overview

| Environment | Purpose | Who accesses | Data | Deployment trigger | URL pattern |
| --- | --- | --- | --- | --- | --- |
| Local | Development and debugging | Individual developer | Seed data (demo group, 5 members, 3 rounds, mixed states per D06 §10) | Manual (`make api-dev`, `make web-dev`, `make mobile-run`) | `localhost:8000` (API), `localhost:5173` (web) |
| Staging | Integration testing, QA, security scanning, client review | All developers, QA, stakeholders with credentials | Anonymized copy of production refreshed weekly, plus seed data | Automatic on merge to `main` | `api-staging.equb.app`, `staging.equb.app` |
| Production | Live service for real users | End users, on-call operators | Real data | Manual trigger on version tag (`vX.Y.Z`) | `api.equb.app`, `app.equb.app` |

Rules that apply to every environment:

- Each environment has its own Supabase project, Firebase project, and secret set (§4).
- `.env` files are never committed. Each service directory contains a `.env.example` with placeholder values and comments.
- No developer has standing access to the production database. Emergency access requires a second operator and is audited.

## 2. Infrastructure architecture

### 2.1 API and worker

Docker containers on Fly.io (D02 §14, ADR-008). Two separate Fly.io applications in the same organization:

| Application | Image | Entrypoint | Scaling | Health check |
| --- | --- | --- | --- | --- |
| `equb-api` | `equb-api:latest` | `gunicorn -k uvicorn.workers.UvicornWorker app.main:app` | 1 instance staging, 2 instances production (min), auto-scale to 4 based on CPU and request concurrency | `GET /health` every 10 s, 3 failures to restart |
| `equb-worker` | `equb-worker:latest` | `python -m app.worker` | 1 instance per environment | `GET /ready` internal endpoint; Fly checks process liveness |

Region: the Fly.io region with the lowest measured latency from Addis Ababa. Measure during Phase 1 setup (D02 ADR-010). Current best candidate: `jnb` (Johannesburg) or `bom` (Mumbai); confirm with `fly ping` from an Ethiopian IP. Both applications run in the same region as the database.

### 2.2 Web hosting

React SPA on Vercel (primary) or Cloudflare Pages (fallback). Configuration:

- Framework preset: Vite.
- Build command: `pnpm build`.
- Output directory: `apps/web/dist`.
- Preview deployments: every pull request gets a unique URL (`equb-web-<hash>.vercel.app`).
- Production deployment: on merge to `main` for staging, on version tag for production.
- CDN: Vercel Edge Network; cache static assets with immutable hashes.
- Environment variables injected at build time: `VITE_API_BASE_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, `VITE_SENTRY_DSN`, `VITE_ENVIRONMENT`.

### 2.3 Database

Supabase PostgreSQL 17 (D02 §2). One project per environment.

| Topic | Rule |
| --- | --- |
| Connection pooler | Transaction mode for the API (`DATABASE_URL` points to the pooler on port 6543); session mode for migrations (`DATABASE_URL_DIRECT` on port 5432) |
| Extensions | `pgcrypto`, `pg_trgm`, `citext` enabled in every project (D06 §1) |
| Roles | `app_backend` for application queries (granted SELECT, INSERT, UPDATE, DELETE on application tables; no DDL). `app_migrator` for Alembic migrations (granted DDL). No application code uses the Postgres superuser (D07 §11) |
| Row-level security | Enabled on every table with no policies for `anon` or `authenticated`; `app_backend` is exempt through explicit grants (D06 §1) |
| Point-in-time recovery | Enabled on production (Supabase Pro plan or higher) |

### 2.4 File storage

Supabase Storage. Private buckets only (D07 §6). Path pattern: `groups/{group_id}/{kind}/{uuid}.{ext}`. Upload and download go through the API; the service-role key never leaves the backend.

### 2.5 Push notifications

Firebase Cloud Messaging (D02 §2). One Firebase project per environment. The FCM server key lives only on the API and worker hosts. Mobile apps register device tokens through the API (`POST /me/devices`).

### 2.6 SMS gateway

Provider interface with one Ethiopian-reachable gateway, selected in Phase 0 (D02 ADR-006). The interface (`SmsGateway`) has `send(phone, text) -> delivery_id` and `status(delivery_id) -> status`. A stub implementation logs to the console for local and staging. The production implementation is configured by `SMS_GATEWAY_URL` and `SMS_GATEWAY_API_KEY`.

### 2.7 Error tracking

Sentry (D02 §2). Three Sentry projects: `equb-api`, `equb-web`, `equb-mobile`. Each environment uses its own DSN. Release tracking: API and web tag releases with the Git tag; mobile tags with the version code. Source maps uploaded for web; debug symbols for mobile.

## 3. Container configuration

### 3.1 API Dockerfile

```dockerfile
# services/api/Dockerfile
FROM python:3.13-slim AS base
RUN groupadd -r equb && useradd -r -g equb equb
WORKDIR /app

FROM base AS deps
COPY pyproject.toml uv.lock ./
RUN pip install uv && uv sync --frozen --no-dev

FROM base AS runtime
COPY --from=deps /app/.venv /app/.venv
COPY app/ app/
COPY migrations/ migrations/
COPY alembic.ini .
ENV PATH="/app/.venv/bin:$PATH"
USER equb
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s CMD curl -f http://localhost:8000/health || exit 1
CMD ["gunicorn", "-k", "uvicorn.workers.UvicornWorker", "-b", "0.0.0.0:8000", "-w", "2", "app.main:app"]
```

### 3.2 Worker Dockerfile

Same base image and dependency stage. Different entrypoint:

```dockerfile
CMD ["python", "-m", "app.worker"]
```

### 3.3 Docker Compose (local)

```yaml
# docker-compose.yml
services:
  supabase:
    # Supabase CLI manages this; `make db-up` wraps `supabase start`
  api:
    build: services/api
    env_file: services/api/.env
    ports: ["8000:8000"]
    depends_on: [supabase]
  worker:
    build:
      context: services/api
      dockerfile: Dockerfile.worker
    env_file: services/api/.env
    depends_on: [supabase]
```

### 3.4 Image scanning

Trivy runs in CI on every Docker image build (D07 §13). Critical and high vulnerabilities fail the build. Medium vulnerabilities are reported but do not block. Scan results are uploaded as CI artifacts.

## 4. Environment isolation

Referenced by D07 §11 as "D09 §4".

| Resource | Local | Staging | Production |
| --- | --- | --- | --- |
| Supabase project | Supabase CLI (`supabase start`) | Dedicated Supabase project (`equb-staging`) | Dedicated Supabase project (`equb-production`) |
| Firebase project | `equb-local` (or emulator) | `equb-staging` | `equb-production` |
| Sentry DSNs | Optional (can be empty) | Staging DSNs | Production DSNs |
| SMS gateway | Stub (logs to console) | Stub or sandbox mode | Live gateway |
| Fly.io apps | Not used (local Docker) | `equb-api-staging`, `equb-worker-staging` | `equb-api`, `equb-worker` |
| Secrets | `.env` files from `.env.example` | GitHub Actions secrets (staging set) | GitHub Actions secrets (production set) |

Rules:

1. **Never share keys across environments.** A staging Supabase service-role key must not work against the production database, and vice versa.
2. **No production data in local or staging** except through the anonymized weekly refresh (§1). The refresh script replaces names with generated names, clears phone numbers and emails, and resets passwords to a known test value.
3. **Database roles** are provisioned per environment: `app_backend` and `app_migrator` with separate passwords. No application code uses the Postgres superuser or the `service_role` Supabase role for database queries.
4. **Developers never connect to production** from their machines. Emergency access is through a bastion or the Supabase dashboard, requires a second operator present, and is audited.

## 5. Environment variables

Referenced by D02 §5 as "D09 §5". The table below is the complete inventory. Each variable appears in a `.env.example` file in the relevant service directory with a placeholder value and a comment.

### 5.1 Backend (API and worker)

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `ENVIRONMENT` | yes | — | `local`, `staging`, or `production` |
| `DATABASE_URL` | yes | — | PostgreSQL connection string via Supabase pooler (transaction mode, port 6543) |
| `DATABASE_URL_DIRECT` | yes | — | Direct PostgreSQL connection (session mode, port 5432) for migrations |
| `SUPABASE_URL` | yes | — | Supabase project URL (`https://<ref>.supabase.co`) |
| `SUPABASE_ANON_KEY` | yes | — | Supabase anonymous key (used only for token verification metadata) |
| `SUPABASE_SERVICE_ROLE_KEY` | yes | — | Service-role key for Storage and admin Auth API calls; server only |
| `SUPABASE_JWKS_URL` | yes | — | JWKS endpoint for JWT verification (`{SUPABASE_URL}/auth/v1/.well-known/jwks.json`) |
| `SECRET_KEY` | yes | — | Application signing key (idempotency hashes, internal tokens); at least 64 random characters |
| `ALLOWED_ORIGINS` | yes | — | Comma-separated CORS origins (`http://localhost:5173` for local, `https://staging.equb.app` for staging) |
| `API_BASE_URL` | yes | — | Public URL of the API (`http://localhost:8000` / `https://api-staging.equb.app` / `https://api.equb.app`) |
| `SENTRY_DSN_API` | no | — | Sentry DSN for the API; empty disables Sentry |
| `FCM_SERVER_KEY` | no | — | Firebase Cloud Messaging server key; empty disables push |
| `SMS_GATEWAY_URL` | no | — | SMS gateway base URL; empty uses the stub |
| `SMS_GATEWAY_API_KEY` | no | — | SMS gateway API key |
| `LOG_LEVEL` | no | `INFO` | Python logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |
| `RATE_LIMIT_DEFAULT` | no | `60` | Requests per minute per user (default endpoints) |
| `RATE_LIMIT_AUTH` | no | `10` | Requests per minute per user (auth-adjacent, upload, invitation join) |
| `FILE_MAX_SIZE_MB` | no | `10` | Maximum upload size in megabytes |
| `REPORT_WORKER_CONCURRENCY` | no | `2` | Number of concurrent report generation tasks in the worker |
| `MIN_MOBILE_VERSION` | no | `1.0.0` | Minimum mobile app version; older versions see a forced-update screen |
| `MAINTENANCE_MESSAGE` | no | — | When non-empty, the API returns 503 with this message; `GET /app-config` includes it |
| `BACKUP_STORAGE_BUCKET` | prod only | — | Cloud storage bucket for nightly `pg_dump` backups |
| `BACKUP_ENCRYPTION_KEY` | prod only | — | Symmetric key for backup encryption; stored separately from database credentials |

### 5.2 Web app (build-time)

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `VITE_API_BASE_URL` | yes | — | API URL for the web app |
| `VITE_SUPABASE_URL` | yes | — | Supabase project URL (for Auth SDK) |
| `VITE_SUPABASE_ANON_KEY` | yes | — | Supabase anonymous key (for Auth SDK) |
| `VITE_SENTRY_DSN` | no | — | Sentry DSN for the web app |
| `VITE_ENVIRONMENT` | no | `local` | Environment name for Sentry release tagging |

### 5.3 Mobile app

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `API_BASE_URL` | yes | — | Set per build flavor (local, staging, production) in `lib/config/environment.dart` |
| `SUPABASE_URL` | yes | — | Supabase project URL |
| `SUPABASE_ANON_KEY` | yes | — | Supabase anonymous key |
| `SENTRY_DSN` | no | — | Sentry DSN for the mobile app |

Mobile variables are compiled into the binary per flavor; they are not runtime environment variables. Flavors are defined in `android/app/build.gradle` and the iOS scheme configuration.

## 6. CI/CD pipelines

Referenced by D02 §13.

### 6.1 `ci.yml` — pull request checks

Trigger: every pull request to `main` and every push to a feature branch.

```yaml
jobs:
  backend:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:17
        env: { POSTGRES_PASSWORD: test, POSTGRES_DB: equb_test }
        ports: ["5432:5432"]
        options: --health-cmd pg_isready --health-interval 5s --health-timeout 3s --health-retries 5
    steps:
      - checkout
      - setup Python 3.13 + uv
      - uv sync
      - ruff check + ruff format --check
      - mypy --strict
      - pytest (unit + integration against the Postgres service)
      - OpenAPI diff: generate openapi.json, diff against packages/contracts/openapi.json, fail on breaking changes
      - pip-audit

  web:
    runs-on: ubuntu-latest
    steps:
      - checkout
      - setup Node LTS + pnpm
      - pnpm install --frozen-lockfile
      - eslint + prettier --check
      - tsc --noEmit
      - vitest run
      - pnpm build (apps/web)
      - pnpm audit
      - i18n completeness check (script verifies en.json and am.json have identical key sets)

  mobile:
    runs-on: ubuntu-latest
    steps:
      - checkout
      - setup Flutter (via fvm)
      - flutter pub get
      - dart analyze --fatal-infos
      - flutter test
      - flutter build apk --debug (smoke build)
      - dart pub outdated (advisory check)

  security:
    runs-on: ubuntu-latest
    steps:
      - checkout
      - secret scanning (trufflehog or gitleaks)
      - build Docker images
      - trivy image scan (fail on CRITICAL/HIGH)

  contracts:
    runs-on: ubuntu-latest
    steps:
      - checkout
      - verify calendar test vectors present and loadable
      - verify i18n key completeness across all three apps
```

All jobs run in parallel. The pull request requires all jobs to pass before merge.

### 6.2 `deploy-staging.yml` — merge to main

Trigger: push to `main` (after squash merge).

Steps:

1. Run all `ci.yml` checks (reuse workflow).
2. Build Docker images for API and worker, tag with commit SHA.
3. Push images to the Fly.io registry.
4. `fly deploy` API and worker to staging.
5. Run Alembic migrations against staging database (`alembic upgrade head`).
6. Trigger Vercel deployment for staging web.
7. Wait for deployments to be healthy (health check poll).
8. Run Playwright E2E tests against staging (`apps/web/tests/e2e/`).
9. Run OWASP ZAP baseline scan against the staging API.
10. Post results to the pull request or Slack notification channel.

### 6.3 `release.yml` — version tag

Trigger: push of a tag matching `v*.*.*`.

Steps:

1. Verify the tag is on `main` and all staging checks passed for this commit.
2. Build production Docker images, tag with the version.
3. `fly deploy` API and worker to production (rolling deployment, one instance at a time).
4. Run Alembic migrations against production database.
5. Trigger Vercel production deployment.
6. Build Android release APK and AAB (signed with upload keystore).
7. Build iOS archive (signed with distribution certificate).
8. Upload AAB to Google Play internal testing track.
9. Upload archive to TestFlight.
10. Create GitHub release with changelog from conventional commits.
11. Upload Sentry release with source maps and debug symbols.
12. Notify (Slack or email): version, changelog summary, deployment status.

### 6.4 Pipeline secrets

Stored in GitHub Actions repository secrets. Access limited to repository administrators.

| Secret | Used by |
| --- | --- |
| `FLY_API_TOKEN` | `deploy-staging.yml`, `release.yml` |
| `STAGING_DATABASE_URL` | `deploy-staging.yml` (migrations) |
| `PRODUCTION_DATABASE_URL` | `release.yml` (migrations) |
| `VERCEL_TOKEN` | Web deployments |
| `SENTRY_AUTH_TOKEN` | Release and source map uploads |
| `PLAY_STORE_SERVICE_ACCOUNT_JSON` | Android release upload |
| `APPLE_CONNECT_API_KEY` | iOS TestFlight upload |
| `ANDROID_KEYSTORE_BASE64` | Android signing |
| `ANDROID_KEYSTORE_PASSWORD` | Android signing |
| `ANDROID_KEY_ALIAS` | Android signing |
| `ANDROID_KEY_PASSWORD` | Android signing |

Rotation: follow the schedule in §9. After rotating a secret, update the GitHub Actions secret immediately and trigger a staging deployment to verify.

## 7. Backup and recovery

Referenced by D06 §12 as "D09 §7".

### 7.1 Database backups

| Method | RPO | Retention | Details |
| --- | --- | --- | --- |
| Supabase point-in-time recovery | 15 minutes | Supabase-managed (typically 7 days of WAL) | Enabled on production; allows restore to any point in the retention window |
| Nightly `pg_dump` | 24 hours (worst case) | 30 daily + 12 monthly | Encrypted with `BACKUP_ENCRYPTION_KEY` using `gpg --symmetric`; uploaded to a cloud storage bucket in a separate account and region from the database |

The nightly backup runs as a scheduled GitHub Actions workflow (`backup.yml`) at 02:00 UTC:

1. Connect to the production database using `DATABASE_URL_DIRECT`.
2. Run `pg_dump --format=custom --compress=9`.
3. Encrypt: `gpg --symmetric --cipher-algo AES256 --batch --passphrase-file`.
4. Upload to `BACKUP_STORAGE_BUCKET` with path `db/YYYY-MM-DD.dump.gpg`.
5. Delete daily backups older than 30 days; keep the first dump of each month for 12 months.
6. Verify the upload by reading back the file size and comparing checksums.
7. On failure: alert immediately through Sentry and the notification channel.

The backup encryption key is stored in a separate secret manager from the database credentials. Two named operators have access.

### 7.2 Storage backups

A nightly job copies all objects in the production Supabase Storage buckets to a backup bucket in a separate project:

1. List all objects using the Supabase Storage API.
2. Copy new or modified objects (compare `last_modified`).
3. Retention: 30 days. Objects deleted from production are kept in the backup for 30 days before removal.

### 7.3 Restore procedure

**Target RTO: 4 hours.**

1. **Provision a clean Supabase project** (or use the designated recovery project). Enable extensions: `pgcrypto`, `pg_trgm`, `citext`.
2. **Download and decrypt the backup:** `gpg --decrypt YYYY-MM-DD.dump.gpg > restore.dump`.
3. **Restore the database:** `pg_restore --clean --if-exists --no-owner -d $RECOVERY_DATABASE_URL restore.dump`.
4. **Create application roles:** run the role provisioning script to create `app_backend` and `app_migrator` with new passwords.
5. **Run integrity checks:**
   - Ledger hash chain verification: `SELECT verify_ledger_chain()` or the equivalent application check.
   - Obligation sums: confirm `verified_amount` equals the sum of verified payments for every obligation.
   - Row counts: compare table row counts with the pre-backup snapshot.
   - Report any mismatches.
6. **Restore storage:** copy objects from the backup bucket to the recovery project's storage.
7. **Update environment variables:** point the API and worker to the recovery project's database and storage.
8. **Deploy and verify:** start the API, run `GET /health` and `GET /ready`, perform a manual smoke test (load a group, view the ledger, verify a dashboard).
9. **Switch DNS** (if restoring in place) or update clients to the new API URL.
10. **Record the result** in `docs/runbooks/restore-drill.md`: date, time taken, issues encountered, resolution.

### 7.4 Restore drills

Quarterly. The drill follows the full restore procedure (§7.3) into a clean project that is destroyed after verification.

Drill checklist:

- [ ] Backup file downloaded and decrypted successfully
- [ ] Database restored without errors
- [ ] Ledger chain intact
- [ ] Obligation sums match
- [ ] Row counts match pre-backup snapshot (within tolerance for concurrent writes)
- [ ] Application starts and serves requests
- [ ] Storage files accessible
- [ ] Total time recorded
- [ ] Issues and fixes documented

## 8. Monitoring and alerting

### 8.1 Error tracking

Sentry for all three applications. Configuration:

- **API:** `sentry-sdk[fastapi]` with tracing enabled; sample rate 1.0 for errors, 0.1 for transactions in production.
- **Web:** `@sentry/react` with React Router integration; same sample rates.
- **Mobile:** `sentry_flutter` with navigation observer; same sample rates.
- Release tagging: every deployment tags the Sentry release with the Git tag or commit SHA.

### 8.2 Uptime monitoring

An external monitor (UptimeRobot, Better Uptime, or Fly.io's built-in checks) pings these endpoints every 60 seconds:

| Endpoint | Expected | Alert after |
| --- | --- | --- |
| `GET /health` | 200 | 2 consecutive failures |
| `GET /ready` | 200 (database reachable, migrations applied) | 2 consecutive failures |
| Web app root | 200 | 2 consecutive failures |

Alerts go to the on-call channel (email and push notification).

### 8.3 Structured logging

All backend logs are structured JSON (D01 §10, using `structlog`). Every log entry includes:

- `timestamp` (ISO 8601 UTC)
- `level` (debug, info, warning, error)
- `request_id`
- `user_id` (when authenticated)
- `group_id` (when in a group-scoped request)
- `module` (Python module name)
- `message`

Never logged: tokens, passwords, one-time codes, invitation codes, full payment references, full phone numbers (D07 §5).

Log aggregation: Fly.io built-in log streaming to an external service. Recommended: Logtail (free tier covers pilot) or Datadog. Logs retained 30 days; error tracking retained 90 days (D06 §13).

### 8.4 Alerts

| Condition | Severity | Channel | Action |
| --- | --- | --- | --- |
| Ledger hash chain mismatch | Critical | Immediate: email + push to both operators | Investigate immediately; may indicate data corruption or tampering |
| Backup failure | Critical | Immediate | Retry; if second failure, investigate and fix within 4 hours |
| API 5xx rate > 1% for 5 minutes | High | Immediate | Check Sentry for new errors; consider rollback |
| API p95 latency > 500 ms for 10 minutes | Medium | Email | Investigate slow queries; check for N+1 regressions |
| Background job failed (after retries) | High | Immediate | Check worker logs; the job is idempotent and can be manually re-triggered |
| Repeated auth failures from one IP (> 50 in 5 min) | Medium | Email | Review for credential stuffing; consider temporary IP block |
| Obligation sum drift detected | High | Immediate | Run the reconciliation job; investigate cause |
| Disk usage > 80% | Medium | Email | Clean up old report files and orphaned uploads |
| Memory usage > 85% | Medium | Email | Check for memory leaks; consider scaling |

### 8.5 Dashboard

A monitoring dashboard (Grafana, Datadog, or a simple status page) shows:

- Request rate (requests per second)
- Error rate (4xx and 5xx per minute)
- Latency percentiles (p50, p95, p99)
- Active users (unique user IDs in the last 5 minutes)
- Background job queue depth and processing rate
- Database connection pool utilization
- Storage usage

## 9. Secret rotation

Schedule: every 90 days for routine rotation; immediately on any suspected exposure (D07 §11).

### 9.1 Secrets inventory

| Secret | Where stored | Rotation procedure |
| --- | --- | --- |
| Supabase service-role key | Fly.io secrets, GitHub Actions | Regenerate in Supabase dashboard → update Fly.io secrets → deploy → verify API health → no old key revocation needed (Supabase replaces immediately) |
| Database passwords (`app_backend`, `app_migrator`) | Fly.io secrets, GitHub Actions | Generate new password → `ALTER ROLE ... PASSWORD '...'` → update secrets → deploy → verify |
| `SECRET_KEY` (application) | Fly.io secrets | Generate new 64-character random string → update → deploy → existing idempotency keys and internal tokens expire naturally (48 hours) |
| FCM server key | Fly.io secrets | Regenerate in Firebase console → update → deploy |
| SMS gateway API key | Fly.io secrets | Regenerate in gateway dashboard → update → deploy |
| Sentry DSNs | Fly.io secrets, Vercel, mobile config | Rotate only if compromised; regenerate in Sentry → update all deployment targets → deploy |
| GitHub Actions secrets | GitHub repository settings | Update directly in the GitHub UI; trigger a staging deployment to verify |
| Backup encryption key | Separate secret manager | Generate new key → re-encrypt the most recent backup with the new key to verify → update the secret → old backups remain decryptable with the old key (keep it in a sealed envelope for the retention period) |
| Android keystore | GitHub Actions | Avoid rotation if possible; if compromised, generate new keystore, register with Google Play, update CI |

### 9.2 Rotation runbook

Detailed steps for each secret are in `docs/runbooks/rotate-secrets.md`. The runbook includes a post-rotation checklist:

- [ ] New secret generated and stored
- [ ] All deployment targets updated
- [ ] Deployment triggered and healthy
- [ ] Smoke test passed (API, web, mobile push, SMS if applicable)
- [ ] Old secret revoked or naturally expired
- [ ] Rotation date recorded in `docs/runbooks/rotation-log.md`

## 10. Maintenance procedures

### 10.1 Dependency updates

- **Monthly:** update all dependencies to latest compatible versions. Run full test suite. Review changelogs for breaking changes. Commit as a single `chore(deps): monthly update` pull request.
- **Security fixes:** within 7 days of publication (D07 §13). Run `pip-audit`, `pnpm audit`, and `dart pub outdated` weekly (automated CI job). Critical vulnerabilities trigger an immediate patch release.
- **Major version upgrades:** require an ADR (D02 §2). Test in staging for at least one week before production.

### 10.2 Database migrations

- All changes through Alembic (D02 §9). Never edit the production schema by hand.
- Migrations are tested in CI on a clean database and on a copy of the previous release's schema.
- Destructive changes follow expand-and-contract (D01 §13): add new columns first, switch code, remove old columns in a later migration.
- Never edit a merged migration file.
- Production migrations run as part of the release pipeline (§6.3 step 4), using the `app_migrator` role.
- Rollback: each migration has a tested downgrade for development. Production uses forward-only fixes (a new migration that reverses the change).

### 10.3 Supabase upgrades

- Monitor the Supabase changelog and release notes.
- Test any upgrade in staging first: apply the upgrade, run the full test suite, verify PITR and storage.
- Schedule production upgrades during low-traffic hours (late night in Ethiopian time, after 23:00 EAT / 20:00 UTC).

### 10.4 Mobile releases

| Stage | Duration | Audience | Criteria to proceed |
| --- | --- | --- | --- |
| Internal testing (Play Store internal track, TestFlight) | 2–3 days | Development team | No crashes, core flows work |
| Staged rollout 10% | 3 days | Random 10% of users | Crash rate < 0.5%, no critical bug reports |
| Staged rollout 50% | 2 days | Random 50% | Same criteria |
| Full rollout 100% | — | All users | — |

Forced update: when `MIN_MOBILE_VERSION` in `app_config` is higher than the installed version, the mobile app shows a blocking update screen. Use this only for critical security fixes or breaking API changes.

### 10.5 Maintenance mode

Set `MAINTENANCE_MESSAGE` in `app_config` (via B22 admin endpoint or direct database update). When non-empty:

- The API returns `503 Service Unavailable` with the message for all non-public endpoints.
- `GET /app-config` includes the message so clients can show it before making API calls.
- `GET /health` and `GET /ready` continue to return 200 (so monitors do not alert on planned maintenance).

Clear the message to exit maintenance mode.

## 11. Runbook index

The following runbooks are created in `docs/runbooks/` as each becomes relevant. Placeholder files are committed during Phase 1 setup with a "TODO" body.

| Runbook | First needed | References |
| --- | --- | --- |
| `rotate-secrets.md` | Phase 1 (setup) | §9, D07 §11 |
| `restore-drill.md` | Phase 1 (first drill before pilot) | §7.4, D06 §12 |
| `incident-response.md` | Phase 1 (template ready) | D07 §14 |
| `deploy-hotfix.md` | Phase 5 (first integration) | §6.3 |
| `rollback-migration.md` | Phase 2 (first migration) | §10.2 |
| `scale-api.md` | Phase 6 (load testing) | §2.1 |
| `supabase-upgrade.md` | When Supabase releases a major update | §10.3 |
| `anonymize-staging-data.md` | Phase 1 (staging refresh) | §4 |
| `rotation-log.md` | Phase 1 (first rotation) | §9.2 |
| `incidents/` | After any incident | D07 §14 |
