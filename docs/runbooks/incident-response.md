# Incident Response Runbook (D09 §8)

## Severity & Escalation
- **SEV-1 (Data integrity / ledger chain mismatch / auth bypass):** Immediately enable `MAINTENANCE_MESSAGE` via `PATCH /api/v1/admin/app-config/maintenance_message` or Fly.io env, preserve logs/audit trail, and page the two named backup/database operators.
- **SEV-2 (API or Worker outage / Push or SMS degradation):** Inspect Fly.io logs (`equb-api`, `equb-worker`), Sentry errors, and `/ready` DB probe.
- **SEV-3 (Non-critical UI or export failure):** File issue with request ID (`X-Request-ID`) and failing `report_jobs` ID.

## Immediate Triage Commands
- Check API health: `curl -fsS https://api.equb.app/ready`
- Verify ledger hash chains for affected groups via `verify_ledger_chain` worker job.
- Enable read-only maintenance mode if ledger corruption or unauthorized access is suspected.
