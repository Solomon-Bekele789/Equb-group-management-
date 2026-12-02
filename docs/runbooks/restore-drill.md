# Database Backup & Restore Drill Runbook (D06 §12, D09 §7)

## Automated Schedule
- Supabase PITR enabled on production (15-minute RPO).
- Nightly encrypted `pg_dump --format=custom --compress=9` runs at `02:00 UTC` via `.github/workflows/backup.yml` (30 daily + 12 monthly encrypted dumps).

## Quarterly Restore Drill Procedure
1. Select the latest encrypted dump (`equb-YYYY-MM-DD.dump.gpg`) and SHA-256 checksum file.
2. Verify checksum: `sha256sum -c equb-YYYY-MM-DD.dump.gpg.sha256`.
3. Decrypt using offline passphrase into a clean scratch restore directory:
   `gpg --decrypt --batch --passphrase "$BACKUP_ENCRYPTION_KEY" -o restore.dump equb-YYYY-MM-DD.dump.gpg`
4. Restore into a dedicated clean PostgreSQL 17 database (`pg_restore --clean --if-exists -d "$DRILL_DATABASE_URL" restore.dump`).
5. Execute financial integrity checks:
   - Run `python -m app.worker` verification helpers `verify_ledger_chain` and `verify_obligation_sums`.
   - Confirm row counts match source metrics.
6. Record drill date, operators, RTO/RPO measured timings, and verification status below.
