# D07 Security and Access Control Plan

Oct 24, 2026 · @solomon

The system handles real people’s money records, so security rules are strict: identity is delegated to Supabase Auth, authorization is decided only by the backend from database state, and financial history cannot be altered. Target standard: OWASP ASVS level 2 for the API and web app, OWASP MASVS level 1 for the mobile app.

## 1. Principles

1. The backend is the only trusted component. Clients, tokens, and request bodies are untrusted input.
2. Deny by default: every endpoint declares authentication and a permission rule; a missing declaration fails a CI test.
3. Least privilege: database role, service-role key, and admin access are limited to what each component needs.
4. Defense in depth: API checks, database constraints and triggers, row-level security, private storage, audit logs.
5. Financial records are append-only and every change is attributable to a person.
6. Collect the minimum personal data and keep it for the minimum time (D06 §13).

## 2. Authentication

| Topic | Rule |
| --- | --- |
| Identity provider | Supabase Auth: email and password, with optional phone verification by one-time code |
| Password policy | Minimum 10 characters, checked against common-password lists; no composition rules; rate-limited sign-in; leaked-password protection enabled |
| Email and phone | Email confirmation required before first sign-in; phone verification optional and marks `phone_verified` |
| Multi-factor | Optional TOTP for all users; required (assurance level 2) for platform admins and recommended for owners and treasurers |
| Access token | Short-lived (1 hour). Verified by the API on every request through the project JWKS: signature, `iss`, `aud`, `exp`, `sub` |
| Refresh | Refresh tokens rotate on use; reuse detection enabled in Supabase; refresh happens inside the Supabase SDK only |
| Password reset | Email link with short expiry; all other sessions are revoked after a reset |
| Account states | `disabled_at` blocks API access immediately (checked on every request); disabling also revokes sessions through the Supabase admin API |
| SMS provider for phone verification | Selected in Phase 0 (D02 ADR-006); delivery to Ethiopian numbers must be verified before the feature is switched on |

## 3. Role-based access control

Roles are per group (`memberships.role`). The platform administrator is a separate flag (`users.is_platform_admin`). A user who is not an active member of a group has no access to that group’s data. Suspended members have read-only access and cannot submit payments, vote, comment, or RSVP.

**Matrix** (Y = allowed, own = own records only, req = may request but needs approval, – = denied). Approvals are decided by the roles configured in `approval_policies` (default owner and treasurer); the requester can never approve.

| Action | O | T | S | M | A |
| --- | --- | --- | --- | --- | --- |
| View group, rules, schedule, payout order | Y | Y | Y | Y | Y |
| Edit group and settings in draft | Y | – | – | – | – |
| Activate, suspend, resume, archive group | Y | – | – | – | – |
| Manage approval policies | Y | – | – | – | – |
| Register members, invitations, join-request decisions | Y | – | Y | – | – |
| Change roles, suspend, reinstate | Y | – | – | – | – |
| Remove or replace member | req | – | – | – | – |
| View member list (names, status, role) | Y | Y | Y | Y | Y |
| View member phone numbers | Y | Y | Y | – | Y |
| Set payout order, run draw | Y | – | – | – | – |
| Open or close rounds | Y | Y | – | – | – |
| View obligations and payment states (status and amount) | Y | Y | Y | Y | Y |
| Submit payment confirmation | own | own | own | own | – |
| Record payment for another member | Y | Y | – | – | – |
| Verify or reject payments | Y | Y | – | – | – |
| Request payment reversal | req | req | – | – | – |
| View payment references and evidence | Y | Y | Y | own | Y |
| Prepare, complete, cancel payouts | Y | Y | – | – | – |
| Decide approvals | per policy | per policy | per policy | – | – |
| View ledger entries and expenses | Y | Y | Y | – | Y |
| View cashbook totals and group balance | Y | Y | Y | Y | Y |
| Request adjustments and expenses | req | req | – | – | – |
| Create and resolve reconciliations | Y | Y | – | – | – |
| View reconciliations | Y | Y | Y | – | Y |
| View penalties | Y | Y | Y | own | Y |
| Request penalty waiver | req | req | – | – | – |
| Post announcements, hide comments | Y | – | Y | – | – |
| Comment on announcements | Y | Y | Y | Y | – |
| Create and edit meetings, attendance, minutes | Y | – | Y | – | – |
| RSVP to meetings | Y | Y | Y | Y | – |
| Create proposals | Y | Y | Y | – | – |
| Create polls | Y | – | Y | – | – |
| Vote | Y | Y | Y | Y | – |
| Apply rule changes | req | – | – | – | – |
| Upload documents | per B15 | per B15 | per B15 | own evidence | – |
| Group-wide reports and exports | Y | Y | Y | – | Y |
| Own statement and member-level collection status | Y | Y | Y | Y | Y |
| Audit logs | Y | – | – | – | Y |
| Closure check, close, archive | req | – | – | – | – |

Platform administrators (`P`) can only call `/admin/*` endpoints, require multi-factor, and never see ledger, payment, or member contact data (B22).

## 4. Group-level isolation (how the API enforces it)

- A single dependency `require_member(group_id)` loads the caller’s membership with status and role. All group-scoped routers use it; resource routes (for example `/payments/{id}`) first load the resource, read its `group_id`, then call the same check.
- Repositories accept `group_id` as a required argument and always filter by it. Queries by id alone are forbidden for group-owned tables (a lint rule and code review check).
- A resource in another group returns `404 NOT_FOUND`.
- Role checks use `require_role(group_id, roles)`; matrix cells above map to these calls one to one. A test generated from the matrix calls every endpoint with every role and compares the result with the expected outcome.
- Own-data rules (`own`) compare the resource’s membership to the caller’s membership in that group, never a client-supplied member id.
- Roles are read from the database on each request. Role changes take effect immediately.

## 5. API protection

| Control | Rule |
| --- | --- |
| Transport | HTTPS only with HSTS; TLS 1.2 or later |
| CORS | Allow-list of the web origins per environment; no wildcard; mobile apps do not need CORS |
| Security headers | `Content-Security-Policy` on the web app (self, Supabase and API origins), `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`, `X-Frame-Options: DENY` |
| Input validation | Pydantic models with explicit types and length limits; unknown fields rejected; request body limit 1 MB (10 MB on upload routes) |
| Output | Response models whitelist fields; no ORM objects returned; internal errors return a generic message with a request id |
| SQL | SQLAlchemy parameters only; no string-built SQL |
| Rate limiting | Per user and per IP: 60 requests per minute default, 10 per minute on uploads, invitation joins, and auth-adjacent routes; 429 with `Retry-After`; additional edge limits at the host or CDN |
| Idempotency | Required on financial and approval mutations (D03) |
| Enumeration | Uniform errors for invalid or expired invitation codes; no differentiated messages for unknown versus forbidden resources |
| CSRF | Not applicable to bearer-token APIs; the web app never stores tokens in cookies read by the API |
| Logging | Never log tokens, passwords, one-time codes, invitation codes, or full payment references |

## 6. Secure file storage

- Private buckets; no public URLs. Only the backend holds the service-role key.
- Upload checks: size (10 MB), allowed types by magic bytes (JPEG, PNG, WebP, PDF), sanitized metadata, SHA-256 stored, random object names.
- Images are re-encoded on the server before storage to strip metadata such as location data; PDFs are stored as received after type validation, and an antivirus scan hook runs if a scanner is available.
- Downloads: signed URL valid 60 seconds after a permission check; URLs are not logged.
- Documents linked to verified payments, completed payouts, and posted expenses cannot be deleted.
- Nightly storage backup (D09 §7).

## 7. Session management

| Client | Rule |
| --- | --- |
| Web | Supabase session kept by the SDK; strict CSP and no third-party scripts reduce token theft risk; sign-out clears the session and cached data; inactivity prompt after 30 minutes on financial screens (re-enter password before approvals and payouts) |
| Mobile | Tokens stored in the platform secure store (Keychain, Keystore); optional app lock with biometrics; cache encrypted (D02 ADR-007) and wiped on sign-out; screenshots blocked on screens that show payment evidence if the platform allows |
| Both | Sensitive actions (approve payout, complete payout, adjust ledger, close group, change roles) require a fresh authentication within the last 10 minutes; `the API reads the newest authentication timestamp in the token’s amr claim (set by sign-in or by the Supabase re-authentication call, not by a token refresh) and returns 403 AUTH_REAUTH_REQUIRED when it is older` |
| Sign-out everywhere | Available in profile; password change and reset revoke other sessions |
| Device tokens | Deleted on sign-out and when push providers report them invalid |

## 8. Financial transaction integrity

1. Every money-changing operation runs in one database transaction with the row locks listed in D03 (obligation row on verification, `ledger_counters` row for posting, round row for payout preparation).
2. Idempotency keys make retries safe; unique indexes catch what keys miss (duplicate references, second payout per round, second reversal).
3. `NUMERIC(14,2)` everywhere; one money utility handles rounding.
4. The ledger is append-only (triggers) and hash-chained; a nightly job verifies the chain and alerts on any break.
5. Obligation totals are cross-checked nightly against verified payments.
6. Separation of duties: submitter, verifier, preparer, and approver cannot be the same person for the same item; the payer’s own user cannot verify their own payment.
7. Approval payloads are immutable and hash-checked before execution; execution re-validates current state.
8. Corrections are reversals or adjustments with a reason and approval. Nobody edits or deletes ledger, payment, payout, or approval history.
9. Closed rounds and archived groups reject changes except the documented arrears and reversal paths.
10. Amounts and statuses are always computed on the server; clients cannot supply allocations, balances, or totals.

## 9. Audit logging

- Written in the same transaction as the change (D06 §11), append-only by trigger, includes actor, role at the time, entity, before and after values (redacted), IP address, user agent, and request id.
- Owners and auditors can read group logs (B19); platform-level actions are logged separately and visible only to platform administrators.
- Log retention equals financial record retention.
- Alerts: repeated authorization failures from one user or IP, role changes, group suspension by an admin, ledger chain failures.

## 10. Data protection and privacy

| Topic | Rule |
| --- | --- |
| Data collected | Name, phone, email, optional profile picture, payment records, group activity |
| At rest | Supabase encryption at rest; encrypted backups; encrypted mobile cache |
| In transit | TLS everywhere, including database connections |
| Visibility | Phone numbers limited by role (matrix); members see payment status of others but not references or evidence |
| User rights | Export own data (`GET /me/export`); account deletion anonymizes the profile (D06 §13) |
| Consent | Terms and privacy notice accepted at registration; SMS reminders require opt-in per user |
| Legal | Confirm applicable Ethiopian data protection obligations, cross-border storage, and any financial-services regulation before the pilot (D00 §7 open question Q-LEGAL) |

## 11. Infrastructure and secrets

- Separate Supabase projects and secrets per environment (D09 §4).
- The API connects to Postgres as role `app_backend` with only the grants it needs; migrations run as a separate migration role. No application code uses the Postgres superuser.
- Secrets only in the host’s secret store and GitHub Actions secrets; none in the repository, images, or client bundles. The service-role key exists only on API and worker hosts.
- Rotation: every 90 days and immediately after any suspected exposure; rotation steps are in `docs/runbooks/rotate-secrets.md`.
- Containers run as a non-root user with a minimal base image; images scanned in CI.
- Admin access to hosting, Supabase, and Firebase uses multi-factor and named accounts.

## 12. Threat model summary

| Threat | Example | Mitigation |
| --- | --- | --- |
| Broken access control (IDOR) | Member reads another group’s payment by id | Group check on every resource, 404 for foreign ids, matrix-driven tests |
| Privilege escalation | Member calls an officer endpoint | `require_role`, role loaded from the database, tests for all roles |
| Self-dealing | Treasurer verifies and approves own payment or payout | Separation of duties, approval trigger, audit |
| Duplicate or replayed payment actions | Double-click or retry creates two payouts | Idempotency keys, unique indexes, row locks |
| Ledger tampering | Admin edits an entry in the database | Triggers, hash chain, nightly verification, least-privilege roles, backups |
| Token theft | XSS on web steals session | CSP, no third-party scripts, short-lived tokens, re-authentication for sensitive actions |
| Malicious upload | Script disguised as an image | Magic-byte validation, re-encoding images, private storage, no inline serving |
| Invitation brute force | Guessing codes to join groups | Random 10-character codes, rate limits, expiry, join requests approved by officers |
| Credential stuffing | Reused passwords | Rate limits, leaked-password protection, optional MFA |
| Data leakage via logs or errors | Tokens in logs | Redaction, generic error messages |
| Denial of service | Request floods on expensive endpoints | Rate limits, pagination limits, report jobs queued, timeouts |
| Supply chain | Malicious dependency update | Lockfiles, dependency audit in CI, review of new packages, delayed major upgrades |
| Insider access to production data | Support staff browse member data | Admin API without financial data, audited access, minimum database access |
| Social engineering of officers | Fake receipt images | Verification requires officer review of reference and evidence; the app records but does not process payments |

## 13. Secure development process

- Pull-request checks: dependency audit (`pip-audit`, `pnpm audit`, Dart `pub outdated` with advisories), secret scanning, static analysis (Ruff security rules, Bandit, ESLint security plugin, CodeQL), container scan (Trivy).
- Reviews: protected modules require CODEOWNERS review (D01 §13).
- Tests: the matrix-driven permission test, cross-group isolation tests, and the security scenarios in D08 run on every pull request.
- Before the pilot: an internal security review against the ASVS checklist, an OWASP ZAP baseline scan of staging, and an external penetration test if budget allows.
- Dependencies updated monthly; security fixes within 7 days of publication.

## 14. Incident response

1. Detect: alerts from error tracking, uptime, audit alerts, user reports.
2. Contain: disable affected accounts, rotate secrets, switch the API to read-only mode through the maintenance flag, revoke sessions.
3. Assess: use audit logs and the ledger hash chain to establish what changed.
4. Recover: restore from backup if needed (D09 §7); reverse bad transactions through approved reversals.
5. Notify affected groups and, where required by law, authorities, within the legally required time.
6. Review: write a post-incident report in `docs/runbooks/incidents/` and add tests or controls that would have prevented it.

## 15. Security acceptance checklist (per phase)

- [ ] Every new endpoint has a permission declaration and appears in the matrix test.
- [ ] Cross-group access attempts are tested and return 404.
- [ ] New inputs have length and type limits.
- [ ] New financial mutations use idempotency, locks, and audit records.
- [ ] No sensitive data in logs, analytics, or error messages.
- [ ] New dependencies reviewed and scanned.
- [ ] New files and uploads follow §6.
- [ ] Threat model table updated if a new surface was added.
