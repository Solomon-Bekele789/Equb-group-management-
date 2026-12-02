# Deployment Runbook (D09 §6)

## Prerequisites
- Environment secrets configured cleanly for target (`staging` vs `production`). Never mix keys across environments (`D09 §4`).
- Confirm all `.github/workflows/ci.yml` jobs pass on target commit.

## Standard Staging Deployment
1. Merge PR to `main` (triggers `.github/workflows/deploy-staging.yml`).
2. Pipeline builds Docker containers, runs Trivy image scan, applies `alembic upgrade head` against `STAGING_DATABASE_URL`, deploys `equb-api-staging` + `equb-worker-staging`, runs Playwright E2E, and runs OWASP ZAP baseline scan.
3. Verify `GET /health` and `GET /ready` return HTTP `200`.

## Production Tag Release
1. Tag release commit on `main`: `git tag vX.Y.Z && git push origin vX.Y.Z`.
2. Monitor rolling deploy in `.github/workflows/release.yml` (one Fly.io instance at a time).
3. Verify `/health`, `/ready`, `/app-config`, Sentry release markers, and worker queue heartbeat.
