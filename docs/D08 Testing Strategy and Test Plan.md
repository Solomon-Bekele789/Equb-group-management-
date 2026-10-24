# D08 Testing Strategy and Test Plan

Oct 24, 2026 · @solomon

This plan defines the testing strategy for the entire system: backend, web, and mobile. It is the authoritative source for test types, coverage targets, tooling, data strategy, CI integration, and acceptance criteria. D01 §12 contains the minimum rules that apply to every change; this document expands them into a complete strategy. Security test scenarios referenced by D07 §13 are in §6.

## 1. Testing principles

1. **Test pyramid.** Most tests are fast, isolated unit tests. Fewer integration tests exercise real database and HTTP interactions. A small number of end-to-end tests verify critical user flows. Invert the pyramid only when the cost of a missed integration bug justifies it (financial flows).
2. **Shift left.** Write or update tests before or alongside the implementation, never after the feature is merged. Regression tests are written before the fix and must fail against the broken code.
3. **Every feature ships with tests.** No pull request is merged without the tests required by the module's coverage target (§3). A CI gate enforces this; coverage decreases fail the build.
4. **CI is the gatekeeper.** All tests listed in §5 must pass before merge. Flaky tests are quarantined and fixed within 48 hours or deleted. A test that is skipped or weakened to pass a build is treated as a bug.
5. **Tests document behavior.** Test names describe the business rule they verify. A reader should understand the system's behavior by reading test names alone.
6. **Deterministic by default.** Tests control time (freezegun, fake clocks), randomness (seeded generators), and external services (mocks, fakes, testcontainers). Network calls to third parties are never made in unit or integration tests.
7. **Financial modules are held to a higher standard.** Modules that touch money (B07 Payments, B08 Penalties, B09 Payouts, B10 Ledger) require 90% coverage, property-based tests, and concurrency tests. There is no exception process for shipping these modules below target.

## 2. Test types and tools

### 2.1 Backend unit tests

| Item | Detail |
| --- | --- |
| Tools | pytest, pytest-asyncio, factory-boy, hypothesis, freezegun, decimal (stdlib) |
| Location | `services/api/app/modules/<name>/tests/test_<layer>.py` |
| Scope | Service functions, domain logic, money utilities, status derivations, penalty calculations, payout deductions, quorum and threshold math, idempotency store, pagination cursors, audit record construction |
| Isolation | No database, no HTTP. Dependencies are fakes or mocks injected through the service constructor or FastAPI dependency overrides. Time is frozen with freezegun or the injectable clock. |
| Speed target | The full backend unit suite finishes in under 60 seconds on CI. |

Every service function that contains a conditional, a calculation, or a state transition has at least one test per branch. Money utilities have vector-based tests covering rounding, splitting, and edge values (0.01, maximum 99999999999999.99, negative rejection).

### 2.2 Backend integration tests

| Item | Detail |
| --- | --- |
| Tools | pytest, pytest-asyncio, httpx (AsyncClient or TestClient), testcontainers-python (PostgreSQL 17), alembic |
| Location | `services/api/tests/integration/test_<module>.py` |
| Scope | Every endpoint defined in D03, tested for: success (happy path), validation error (bad input), permission denied (one test per disallowed role from the D07 §3 matrix), not found (wrong id, cross-group id), conflict (version mismatch, invalid state transition), and idempotency replay where marked **[idem]** |
| Database | A real PostgreSQL container started once per test session. Migrations applied once; each test class runs in a transaction that is rolled back, or truncates and re-seeds between tests when transaction isolation is insufficient (for example, trigger and constraint tests that need committed rows). |
| Auth | A helper issues test JWTs with configurable `sub`, `aud`, `iss`, `exp`, and `amr` claims. No real Supabase Auth is called. |

The integration suite is the primary guard against permission regressions. A generated test file (`tests/integration/test_permission_matrix.py`) iterates over every endpoint and every role combination from D07 §3 and asserts the expected HTTP status. This file is regenerated whenever D07 §3 changes.

### 2.3 Backend property-based tests

| Item | Detail |
| --- | --- |
| Tools | hypothesis |
| Location | `services/api/tests/property/test_<module>.py` |
| Required for | B07 (payments), B08 (penalties), B09 (payouts), B10 (ledger) |

Strategies and properties:

| Property | Module | Strategy |
| --- | --- | --- |
| Verified amount never exceeds base + penalty | B07 | Random sequences of partial payments with amounts drawn from `decimals(min_value=0.01, max_value=base+penalty, places=2)` |
| Ledger balance equals sum of in minus out | B10 | Random sequences of contribution, penalty, payout, fee, expense, adjustment, and reversal entries |
| A reversed entry produces a net-zero pair | B10 | Any single entry reversed once |
| Penalty sum never exceeds cap | B08 | Random obligation with cap, random weeks of recurring penalties |
| Fixed penalty equals rule value; percentage penalty equals `round(base * rate / 100, 2)` | B08 | Random base amounts and rates |
| Payout net equals gross minus deduction; deduction matches snapshot rules | B09 | Random gross amounts and deduction settings (none, fixed, percentage) |
| Receipt numbers are contiguous with no gaps | B07 | Random interleaving of verify calls (sequential execution) |
| Obligation paid state is correct for every combination of verified amount, dates, and cancellation | B07/B06 | Random verified amounts, due dates, grace dates, and today offsets |
| Reconciliation difference equals counted minus ledger | B10 | Random method amounts |
| Quorum met iff votes/eligible >= percent; approved iff yes/(yes+no) > threshold | B14 | Random vote counts |

Each property test runs at least 200 examples in CI (configurable with `settings(max_examples=200)`). Failures are saved in the hypothesis database and replayed on every run.

### 2.4 Concurrency tests

| Item | Detail |
| --- | --- |
| Tools | pytest-asyncio with `asyncio.gather`, or `concurrent.futures.ThreadPoolExecutor` for true parallel database connections |
| Location | `services/api/tests/concurrency/` |

Scenarios:

| Scenario | Expected |
| --- | --- |
| Two officers verify the same payment simultaneously | Exactly one succeeds; the other gets `PAYMENT_ALREADY_VERIFIED` or a serialization error that retries and then gets the same |
| Two treasurers prepare a payout for the same round | Exactly one succeeds; the other gets `PAYOUT_ALREADY_EXISTS` |
| Same idempotency key sent twice in parallel | Both return the same response; exactly one row is created |
| Two payments with the same reference submitted concurrently | One succeeds; the other gets `DUPLICATE_PAYMENT_REFERENCE` |
| Concurrent receipt number generation | Numbers are contiguous with no gaps or duplicates |
| Concurrent ledger postings | Entry numbers are contiguous; hash chain is valid |
| Concurrent approval decisions reaching the required count | Executor runs exactly once |

Each test runs the concurrent operations at least 10 times to surface timing-dependent failures.

### 2.5 Security tests

| Item | Detail |
| --- | --- |
| Tools | pytest (integration), OWASP ZAP (baseline scan), custom scripts |
| Location | `services/api/tests/security/` |

Detailed scenarios are in §6. The security test suite covers:

- Permission matrix enforcement (§2.2, generated from D07 §3).
- Cross-group isolation: every group-scoped endpoint is called with a valid token for a user who belongs to group A but requests a resource from group B; the expected result is `404 NOT_FOUND`, never `403`.
- Token validation: expired token → 401; wrong audience → 401; malformed token → 401; missing token → 401; disabled user → 401.
- Self-approval: the database trigger and service both block the requester from approving their own request; the verifier from verifying their own payment.
- File upload: content-type spoofing (JavaScript file with `.jpg` extension) → `FILE_TYPE_NOT_ALLOWED`; oversize file → `FILE_TOO_LARGE`; cross-group document access → 404.
- Rate limiting: exceed the configured limit on auth and invitation endpoints → 429 with `Retry-After`.
- Invitation codes: only exact match; timing is constant regardless of whether the code exists.
- Input limits: oversized body → 413; unknown fields → 422; SQL injection strings in search → no error, no leakage.
- OWASP ZAP baseline scan against the staging API after every deployment to staging (§5, `deploy-staging.yml`).

### 2.6 Web component tests

| Item | Detail |
| --- | --- |
| Tools | vitest, @testing-library/react, msw (Mock Service Worker), axe-core |
| Location | `apps/web/src/features/<module>/__tests__/` |

Each component test renders the component in isolation with MSW intercepting API calls and verifies:

- Correct rendering of all five states (loading, empty, error, forbidden, success) as required by D01 §7.
- Form validation fires on blur and submit, matching the API schema rules.
- Role-based UI: elements gated by `RoleGuard` or permission checks are absent for unauthorized roles and present for authorized roles.
- Accessibility: axe-core assertions on every rendered component; no violations at impact level "serious" or "critical."
- Localization: components render with both `en` and `am` locales and produce no missing-key warnings.
- Financial displays use `MoneyText` and never raw number formatting.
- Destructive actions show `ConfirmDialog`.

### 2.7 Web end-to-end tests

| Item | Detail |
| --- | --- |
| Tools | Playwright |
| Location | `apps/web/e2e/` |
| Environment | Staging with a dedicated test tenant, seeded before each suite |

Critical flows (each is one test file):

1. **Full Equb cycle:** sign up → create group → configure settings → register 5 members → set fixed rotation → activate → open round → member submits payment → officer verifies → penalty applies after grace → officer prepares payout → approver approves → treasurer completes → reconcile → close round → repeat for a second round → closure check → close group → archive.
2. **Random draw flow:** create group with `random_draw` → execute draw → verify positions assigned → activate.
3. **Approval flow:** treasurer prepares payout → owner approves → verify amounts and ledger entries.
4. **Rejection and reversal:** submit payment → reject with reason → submit again → verify → request reversal → approve reversal → ledger entries correct.
5. **Meeting and poll flow:** create meeting → RSVP → record attendance → post announcement → create proposal → members vote → poll closes → result correct → rule change applied.
6. **Multi-group:** user belongs to two groups with different roles → verify correct permissions in each.
7. **Language switch:** switch to Amharic → verify all visible text is translated → switch back → verify English.
8. **Platform admin:** sign in with MFA → list users → disable a user → verify that user is locked out → list groups → suspend a group.

Playwright tests run in headless Chromium. Screenshots on failure are saved as CI artifacts. Tests are tagged (`@smoke`, `@financial`, `@communication`) so the smoke subset can run on every PR and the full suite on staging deploys.

### 2.8 Mobile widget tests

| Item | Detail |
| --- | --- |
| Tools | flutter_test |
| Location | `apps/mobile/test/features/<module>/` |

Same scope as web component tests (§2.6) adapted to Flutter widgets:

- All five states rendered correctly.
- Form validation matches API schemas.
- Offline indicator shown when connectivity is lost.
- Role-based widget visibility.
- Both locales render without overflow or missing keys.
- Financial values displayed through the `MoneyText` widget.
- Destructive actions show confirmation dialogs.

### 2.9 Mobile integration tests

| Item | Detail |
| --- | --- |
| Tools | integration_test (Flutter) |
| Location | `apps/mobile/integration_test/` |
| Environment | Emulator or device connected to the staging API |

Flows:

1. **Login and group switch:** sign in → see groups → switch between groups → verify dashboard data changes.
2. **Submit payment:** select obligation → enter amount and method → attach evidence photo → submit → verify status changes to `submitted`.
3. **View schedule:** open schedule tab → verify rounds, dates, recipients displayed → switch calendar to Ethiopian → verify dates converted.
4. **Offline read:** enable airplane mode → navigate cached screens → verify "as of" label → disable airplane mode → verify data refreshes.
5. **Offline write queue:** enable airplane mode → submit payment → cast vote → disable airplane mode → verify sync completes → verify idempotency (sync again produces no duplicates).
6. **Push notification:** receive a test push → tap → verify deep link opens the correct screen.

### 2.10 Mobile golden tests

| Item | Detail |
| --- | --- |
| Tools | flutter_test golden file comparison |
| Location | `apps/mobile/test/goldens/` |

Key screens captured in both English and Amharic, light and dark themes:

- Dashboard
- Obligation list (with mixed payment states showing status badges)
- Payment submission form
- Payout schedule
- Receipt view
- Meeting detail
- Poll voting

Golden files are committed to the repository. A mismatch fails the test and requires explicit regeneration with a reviewer confirming the visual change is intentional.

### 2.11 Localization tests

| Item | Detail |
| --- | --- |
| Tools | Custom CI script, vitest, flutter_test |
| Location | CI script in `.github/scripts/check-i18n.py`; client-level tests in their respective test folders |

Checks:

1. `en.json` and `am.json` have identical key sets (CI script). A missing key in either file fails the build.
2. ICU message format syntax is valid in both files (CI script with a parser).
3. Web: render every route with locale `am` and assert no `missing_key` warnings in the console (vitest, MSW).
4. Mobile: render every screen with locale `am` and assert no overflow and no missing-key fallbacks (widget tests).
5. PDF export: generate a sample report in Amharic and verify the output file contains Ethiopic Unicode code points in the U+1200–U+137F range (backend integration test).
6. Ethiopian calendar: both clients load the shared test vectors from `packages/contracts/test-vectors/calendar.json` (D01 §8) and verify conversions in both directions. Vectors include Pagume dates and leap-year boundaries.
7. Currency formatting: `ETB 1,250.00` in English, `ብር 1,250.00` in Amharic (unit tests on both clients).
8. Numerals are Western (0–9) in both languages (regex assertion on rendered output).

### 2.12 Data integrity tests

| Item | Detail |
| --- | --- |
| Tools | pytest (backend), SQL assertions |
| Location | `services/api/tests/integrity/` |

These tests run against a database with realistic seed data and verify invariants that must always hold:

| Invariant | SQL or assertion |
| --- | --- |
| Ledger balance = SUM(in) - SUM(out) per group and method | Query and compare |
| `obligations.verified_amount` = SUM of verified payments for that obligation | Join and compare for every obligation |
| No round has more than one non-cancelled payout | `SELECT round_id, count(*) FROM payouts WHERE status <> 'cancelled' GROUP BY round_id HAVING count(*) > 1` returns 0 rows |
| Closed rounds have no obligations in `open` state with `verified_amount < base_amount + penalty_amount`, unless `close_override` is true | Query |
| Ledger hash chain is intact | Recompute `entry_hash` for every entry sequentially and compare with stored value |
| Receipt numbers are contiguous per group | `SELECT group_id FROM receipts GROUP BY group_id HAVING max(cast(split_part(receipt_no, '-R', 2) as int)) <> count(*)` returns 0 rows |
| Every `ledger_entries` row has a corresponding audit record | Left join audit_logs on entity_type='ledger_entry' and entity_id; no unmatched entries |
| Payout `net_amount = gross_amount - deduction_amount` | Check constraint exists; also verified in test |

The nightly jobs `verify_ledger_chain` and `verify_obligation_sums` (D03 B12) run these same checks in production and alert on failure.

### 2.13 Offline and sync tests

| Item | Detail |
| --- | --- |
| Tools | pytest (backend for sync endpoint), flutter integration_test (mobile) |
| Location | Backend: `services/api/tests/integration/test_sync.py`; Mobile: `apps/mobile/integration_test/sync_test.dart` |

Backend sync endpoint tests:

| Scenario | Expected |
| --- | --- |
| `POST /sync/changes` with a valid `payment_submit` item | Applied; payment created with status `submitted` |
| Same batch replayed (identical `op_id` values) | All items return `duplicate`; no new rows |
| Batch with one valid and one invalid item | Valid item applied; invalid item rejected; batch does not fail |
| Item older than 14 days | Rejected as `STALE` |
| `vote_cast` for a closed poll | Rejected with `POLL_CLOSED` |
| Unknown item type | Rejected |
| Item referencing an evidence document not yet uploaded | Rejected |
| `GET /sync/since` returns only rows the caller can read | Member does not see other members' payment references; officer sees all |
| Soft-deleted rows appear as tombstones | Verify `deleted_at` is included in the response |

Mobile sync tests verify the write queue drains correctly after reconnection and that stale or rejected items are shown to the user with a reason (D02 §12).

### 2.14 Performance tests

| Item | Detail |
| --- | --- |
| Tools | locust or k6 (backend), Lighthouse CI (web), Flutter DevTools (mobile) |
| Location | `tests/performance/` |

Targets (from D01 §10):

| Metric | Target | Measurement |
| --- | --- | --- |
| API read endpoints p95 latency | < 300 ms | k6 with 50 concurrent users against a database seeded with 20 groups, 100 members, 1,000 obligations, 5,000 ledger entries |
| API write endpoints p95 latency | < 500 ms | Same load profile |
| No N+1 queries | 0 violations | pytest fixture that patches the database engine to count queries per request; assert count is at most the documented maximum for each endpoint (recorded in a `query_budgets.json` file) |
| Web initial JS bundle | < 250 KB gzipped | Vite build output; CI assertion |
| Web LCP | < 2.5 s on simulated 4G | Lighthouse CI with throttling |
| Mobile cold start | < 3 s on mid-range Android | Measured on a CI emulator (Pixel 4a profile); Flutter DevTools timeline |

Performance tests run on staging deploys. Regressions beyond 20% of the target trigger a warning; beyond the target itself, the build fails.

### 2.15 Backup and recovery tests

Quarterly restore drill as defined in D06 §12:

1. Take the latest encrypted `pg_dump` from the backup storage.
2. Restore into a clean Supabase project (or local Postgres).
3. Run the data integrity checks from §2.12.
4. Verify row counts match the source within the RPO window.
5. Verify the ledger hash chain is intact.
6. Verify file storage backup contains expected document counts.
7. Record the result, duration, and any issues in `docs/runbooks/restore-drill.md`.

The drill is scheduled as a calendar event and tracked as a task. Failure to complete a drill on schedule is treated as a high-priority issue.

## 3. Coverage targets

| Module ID | Module | Line coverage | Property tests | Concurrency tests |
| --- | --- | --- | --- | --- |
| B01 | Platform core | 80% | – | Idempotency replay |
| B02 | Auth and users | 80% | – | – |
| B03 | Groups and settings | 80% | – | – |
| B04 | Memberships | 80% | – | – |
| B05 | Payout order and draws | 80% | Draw uniformity (statistical) | – |
| B06 | Rounds and obligations | 85% | Payment state derivation | Job idempotency |
| B07 | Payments and receipts | **90%** | **Required** (§2.3) | **Required** (§2.4) |
| B08 | Penalties | **90%** | **Required** (§2.3) | Job idempotency |
| B09 | Payouts | **90%** | **Required** (§2.3) | **Required** (§2.4) |
| B10 | Ledger | **90%** | **Required** (§2.3) | **Required** (§2.4) |
| B11 | Approvals | 85% | – | **Required** (§2.4) |
| B12 | Notifications and jobs | 80% | – | – |
| B13 | Announcements and meetings | 80% | – | – |
| B14 | Polls, votes, rule changes | 85% | Quorum/threshold (§2.3) | – |
| B15 | Documents and files | 80% | – | – |
| B16 | Reports and exports | 80% | – | – |
| B17 | Search | 80% | – | – |
| B18 | Dashboard aggregates | 80% | – | – |
| B19 | Audit log reads | 80% | – | – |
| B20 | Sync for offline | 85% | – | Replay idempotency |
| B21 | Group closure | 85% | – | – |
| B22 | Platform admin | 80% | – | – |

Client coverage:

| App | Metric | Target |
| --- | --- | --- |
| Web | Component test coverage (vitest) | 70% of components in `features/` |
| Web | E2E flow coverage | All 8 critical flows in §2.7 |
| Mobile | Widget test coverage (flutter_test) | 70% of widgets in `features/` |
| Mobile | Integration test coverage | All 6 flows in §2.9 |
| Mobile | Golden test coverage | All screens listed in §2.10 |

Coverage is measured in CI and reported as a PR comment. A decrease in coverage from the base branch fails the check. New files without tests are flagged.

## 4. Test data strategy

### 4.1 Factory definitions

One `factory-boy` factory per D06 table, located in `services/api/tests/factories/`. Each factory produces a valid, minimal row with sensible defaults. Factories reference each other for foreign keys (for example, `PaymentFactory` creates an `ObligationFactory` which creates a `RoundFactory` and `MembershipFactory`).

Key factories and their defaults:

| Factory | Key defaults |
| --- | --- |
| UserFactory | `display_name` from faker, `language='en'`, `calendar='gregorian'` |
| GroupFactory | `status='active'`, `currency='ETB'`, `contribution_amount=Decimal('1000.00')`, `rounds_total=12`, `frequency='monthly'` |
| GroupSettingsFactory | `penalty_enabled=False`, `allow_partial_payments=True`, `payout_requires_full_collection=True` |
| MembershipFactory | `role='member'`, `status='active'`, `payout_position` auto-assigned |
| RoundFactory | `status='open'`, dates computed from the group |
| ObligationFactory | `base_amount` from the group, `penalty_amount=0`, `verified_amount=0`, `status='open'` |
| PaymentFactory | `amount` equals the obligation's outstanding amount, `method='cash'`, `status='submitted'` |
| LedgerEntryFactory | Computes `entry_no`, `prev_hash`, and `entry_hash` correctly |
| ApprovalRequestFactory | `status='pending'`, `required_count=1`, `expires_at` 7 days out |

Factories never hit the database directly; they produce model instances or dictionaries. Integration tests that need committed rows use a `seed` helper that calls factories and flushes to the test database.

### 4.2 Development seed data

Matches D06 §10. The seed script (`make seed`) creates:

- **Demo group "Mahber Equb"**: 12 rounds, monthly, ETB 1,000, fixed rotation, active status.
- **5 members**, one per role: owner (Abebe), treasurer (Tigist), secretary (Dawit), member (Hana), auditor (Samuel).
- **Round 1**: closed, all paid, payout completed.
- **Round 2**: closed, one late payment (penalty applied), payout completed.
- **Round 3**: open, three payments verified, one submitted (pending verification), one unpaid (overdue past grace), one pending payout approval.
- **Rounds 4–12**: scheduled.
- **Communication**: one announcement with two comments, one meeting (held) with minutes, one open poll.
- **Documents**: two payment evidence files (placeholder images), one meeting minutes PDF.
- **Notifications**: unread for the member with the overdue obligation.

The seed is idempotent: running it twice produces no duplicates. It is used for local development and for the integration test baseline.

### 4.3 Shared test vectors

Located in `packages/contracts/test-vectors/`:

| File | Contents |
| --- | --- |
| `calendar.json` | Ethiopian ↔ Gregorian conversion pairs including Pagume, leap years, and the specific vectors from D01 §8 |
| `money.json` | Rounding vectors: input decimal string → expected quantized string (half-up to 2 places); split allocation vectors (total, count → individual amounts summing to total) |
| `payment-state.json` | Combinations of `verified_amount`, `base_amount`, `penalty_amount`, `due_on`, `grace_ends_on`, `today`, `cancelled` → expected `payment_state` |
| `penalty.json` | Combinations of `penalty_type`, `penalty_value`, `base_amount`, `penalty_cap`, `weeks_past_grace`, `recurring` → expected penalty amounts per period |
| `payout.json` | Combinations of `gross`, `deduction_type`, `deduction_value` → expected `deduction_amount` and `net_amount` |

All three apps (backend, web, mobile) load and run the same vectors. This ensures financial logic is consistent even though only the backend computes values authoritatively.

### 4.4 Named fixture scenarios

Used by integration and E2E tests:

| Fixture | Description |
| --- | --- |
| `happy_path` | Group with all rounds completed, all paid, all reconciled, closed and archived |
| `mid_cycle` | Group at round 6 of 12, current round open, mix of payment states |
| `problem_group` | Overdue obligations, applied penalties, one waived penalty, unresolved reconciliation, a pending adjustment approval, a reversed payment |
| `draft_group` | Group in draft with 5 members, no rounds yet, ready for activation tests |
| `suspended_group` | Active group that has been suspended, for testing suspended-member read-only access |
| `empty_group` | Draft group with only the owner, for testing invitation and join flows |

## 5. CI pipeline test matrix

### 5.1 `ci.yml` — every pull request

```
jobs:
  backend-lint:
    - ruff check + ruff format --check
    - mypy --strict

  backend-unit:
    - pytest services/api/app/ -m "not integration and not concurrency and not performance"
    - coverage report --fail-under=<module target>

  backend-integration:
    services: postgres:17
    - alembic upgrade head
    - pytest services/api/tests/integration/ services/api/tests/concurrency/ services/api/tests/security/
    - coverage report (combined with unit)

  backend-property:
    - pytest services/api/tests/property/ --hypothesis-seed=0

  openapi-diff:
    - generate openapi.json from code
    - diff against packages/contracts/openapi.json
    - fail if breaking changes detected (additive changes are warnings)

  i18n-check:
    - python .github/scripts/check-i18n.py packages/i18n/en.json packages/i18n/am.json
    - fail if key sets differ or syntax is invalid

  web-lint:
    - eslint + prettier --check
    - tsc --noEmit

  web-test:
    - vitest run --coverage
    - fail if coverage decreases

  web-build:
    - vite build
    - assert bundle size < 250 KB gzipped (main chunk)

  mobile-lint:
    - dart analyze --fatal-infos
    - dart format --set-exit-if-changed

  mobile-test:
    - flutter test --coverage
    - fail if coverage decreases

  mobile-build:
    - flutter build apk --debug (smoke check, not a release)

  migration-check:
    services: postgres:17
    - alembic upgrade head on an empty database
    - alembic downgrade -1 then upgrade again (reversibility check)
```

Backend lint and web lint run in parallel. Backend unit, backend integration, web test, and mobile test run in parallel after their respective lint jobs. OpenAPI diff and i18n check run after backend integration. Build jobs run last.

### 5.2 `deploy-staging.yml` — merge to main

All jobs from `ci.yml`, plus:

```
  e2e-web:
    - deploy to staging
    - playwright test --project=chromium (full suite)
    - upload failure screenshots as artifacts

  security-scan:
    - OWASP ZAP baseline scan against staging API
    - fail on high-severity findings

  performance:
    - k6 run tests/performance/api-load.js against staging
    - assert p95 latency targets (§2.14)
    - Lighthouse CI against staging web app
    - assert LCP < 2.5s
```

### 5.3 `release.yml` — version tags

All jobs from `deploy-staging.yml`, plus:

```
  mobile-release:
    - flutter build appbundle --release (Android)
    - flutter build ipa --release (iOS, macOS runner)
    - upload to internal testing tracks

  store-checks:
    - Android lint (release mode)
    - iOS archive validation

  deploy-production:
    needs: [all above]
    - deploy API and worker to production
    - deploy web to production CDN
    - run smoke test against production (health, ready, one authenticated read)
```

## 6. Security test scenarios

These scenarios are referenced by D07 §13 and map one-to-one to the threats in D07 §12.

### 6.1 Broken access control (IDOR)

| Test | Setup | Action | Expected |
| --- | --- | --- | --- |
| Cross-group payment read | User is member of group A; payment belongs to group B | `GET /payments/{payment_b_id}` | 404 NOT_FOUND |
| Cross-group round list | User is member of group A only | `GET /groups/{group_b_id}/rounds` | 404 NOT_FOUND (group check fails) |
| Cross-group member financial summary | User is member of group A | `GET /members/{member_in_b}/financial-summary` | 404 |
| Document access | Document in group B | `GET /documents/{doc_b_id}/url` | 404 |
| Audit log read | User in group A, not O or A | `GET /groups/{group_a_id}/audit-logs` | 403 |

Repeat for every group-scoped endpoint (generated test).

### 6.2 Privilege escalation

| Test | Setup | Action | Expected |
| --- | --- | --- | --- |
| Member verifies payment | User has role `member` | `POST /payments/{id}/verify` | 403 AUTH_FORBIDDEN |
| Member opens round | Role `member` | `POST /rounds/{id}/open` | 403 |
| Auditor submits payment | Role `auditor` | `POST /obligations/{id}/payments` | 403 |
| Secretary changes roles | Role `secretary` | `PATCH /members/{id}` with `role` field | 403 |
| Non-admin calls admin endpoint | `is_platform_admin=false` | `GET /admin/users` | 403 |

Generated from D07 §3 matrix: one test per (endpoint, denied-role) pair.

### 6.3 Self-dealing

| Test | Action | Expected |
| --- | --- | --- |
| Treasurer verifies own payment | User submitted payment, then calls verify | 409 SELF_APPROVAL_NOT_ALLOWED |
| Payer's user verifies their own membership's payment | Different membership, same user | 409 SELF_APPROVAL_NOT_ALLOWED |
| Requester approves own approval request | `POST /approvals/{id}/decide` with requester's token | 409 SELF_APPROVAL_NOT_ALLOWED |
| Database trigger | Direct INSERT into `approval_decisions` with `decider_user_id = requested_by` | Trigger raises exception |

### 6.4 Duplicate and replay attacks

| Test | Action | Expected |
| --- | --- | --- |
| Double payout prepare | Two concurrent `POST /rounds/{id}/payout` | One succeeds, one gets PAYOUT_ALREADY_EXISTS |
| Same idempotency key, same body | Replay the exact request | Same response, no new row |
| Same idempotency key, different body | Change the amount | 409 IDEMPOTENCY_CONFLICT |
| Payment with duplicate reference | Same method and reference in same group | 409 DUPLICATE_PAYMENT_REFERENCE |
| Double reversal of same entry | `POST /payments/{id}/reverse` twice | Second gets CONFLICT or equivalent |

### 6.5 Ledger tampering

| Test | Action | Expected |
| --- | --- | --- |
| UPDATE ledger_entries SET amount | Direct SQL UPDATE | Trigger raises exception |
| DELETE FROM ledger_entries | Direct SQL DELETE | Trigger raises exception |
| Hash chain verification after legitimate inserts | Insert 100 entries, run verify_ledger_chain | All pass |
| Hash chain with one tampered `entry_hash` | Manually update hash in test setup (bypass trigger via superuser) | verify_ledger_chain detects mismatch |

### 6.6 Token and session attacks

| Test | Action | Expected |
| --- | --- | --- |
| Expired token | Token with `exp` in the past | 401 AUTH_TOKEN_EXPIRED |
| Wrong audience | Token with `aud` not matching the project | 401 AUTH_INVALID_TOKEN |
| Bad signature | Token signed with wrong key | 401 AUTH_INVALID_TOKEN |
| Missing Authorization header | No header | 401 |
| Disabled user | Valid token but `disabled_at` is set | 401 AUTH_ACCOUNT_DISABLED |
| Sensitive action without recent auth | `amr` timestamp > 10 minutes ago | 403 AUTH_REAUTH_REQUIRED |

### 6.7 Malicious file upload

| Test | Action | Expected |
| --- | --- | --- |
| JavaScript file with `.jpg` extension | Upload, magic bytes are not JPEG | 415 FILE_TYPE_NOT_ALLOWED |
| PHP file with `.png` extension | Upload | 415 FILE_TYPE_NOT_ALLOWED |
| 15 MB file | Upload | 413 FILE_TOO_LARGE |
| Valid JPEG | Upload | 200 with document id |
| Cross-group document download | Request signed URL for document in another group | 404 |

### 6.8 Rate limiting and brute force

| Test | Action | Expected |
| --- | --- | --- |
| 11 invitation join attempts in 1 minute | Rapid `POST /invitations/{code}/join` with invalid codes | 429 after the 10th |
| 61 API requests in 1 minute | Rapid GET requests | 429 after the 60th |
| 11 upload requests in 1 minute | Rapid POST to upload endpoint | 429 after the 10th |

## 7. Test naming conventions

### 7.1 Backend (Python)

Pattern: `test_<module>_<action>_<scenario>_<expected_outcome>`

Examples:
- `test_payments_verify_partial_payment_updates_verified_amount`
- `test_payments_verify_already_verified_returns_conflict`
- `test_payments_verify_cross_group_returns_not_found`
- `test_penalties_apply_recurring_weekly_respects_cap`
- `test_ledger_post_concurrent_inserts_produce_contiguous_entry_numbers`
- `test_approvals_decide_self_approval_blocked_by_trigger`

Property tests: `test_prop_<module>_<invariant>`
- `test_prop_ledger_balance_equals_sum_of_entries`
- `test_prop_penalties_never_exceed_cap`

### 7.2 Web (TypeScript)

Pattern: `it('should <behavior> when <condition>')`

Examples:
- `it('should display loading skeleton when data is fetching')`
- `it('should show verify button only for treasurer and owner roles')`
- `it('should disable submit while the request is pending')`
- `it('should render amounts in ETB format with 2 decimals')`
- `it('should show confirmation dialog before approving payout')`

### 7.3 Mobile (Dart)

Pattern: `testWidgets('<behavior> when <condition>', ...)`

Examples:
- `testWidgets('shows offline indicator when connectivity is lost')`
- `testWidgets('displays payment status badge with correct color for overdue')`
- `testWidgets('queues payment submission when offline and syncs on reconnect')`
- `testWidgets('renders Ethiopian calendar dates when preference is set')`

## 8. Test environment management

### 8.1 Backend

- **Unit tests**: no external services. All dependencies mocked or faked. A `FakeClock` provides deterministic time.
- **Integration tests**: testcontainers starts a PostgreSQL 17 container once per session. Alembic migrations run once. Between test classes: `TRUNCATE` all tables in dependency order and re-seed with the baseline fixture. This approach is faster than recreating the database and still provides isolation.
- **Staging E2E**: a dedicated Supabase project (`equb-staging`) with its own database, auth, and storage. Seeded before each E2E suite run by a script that calls the API's seed endpoint (available only when `ENV=staging`).

### 8.2 Web

- **Component tests**: vitest with jsdom. API calls intercepted by MSW handlers that return canned responses matching the OpenAPI spec. No network access.
- **E2E tests**: Playwright connects to the staging web app. A test user is created via the Supabase admin API before the suite and deleted after. Browser state is cleared between tests.

### 8.3 Mobile

- **Widget tests**: flutter_test with mocktail for mocking Riverpod providers and Dio responses. No network access.
- **Integration tests**: run on a CI emulator (Android) or simulator (iOS) against the staging API. A test account is provisioned before the suite.
- **Golden tests**: run locally and in CI. Golden files are committed. Mismatches are reviewed visually before regeneration.

### 8.4 Shared

- **Environment variables**: test configurations live in `.env.test` files (never committed; `.env.test.example` is committed). CI sets them from GitHub Actions secrets.
- **Time zones**: integration tests that involve time zones set the test clock to a specific moment and the group's time zone to `Africa/Addis_Ababa` (UTC+3, no DST) unless the test specifically exercises a different zone.
- **Randomness**: tests that involve random draws or hypothesis use a fixed seed for reproducibility. The seed is logged so failures can be replayed.

## 9. Regression testing protocol

1. When a bug is reported, write a test that reproduces the failure **before** writing the fix. The test must fail against the current code.
2. The test name includes the bug tracker reference if one exists (for example, `test_payments_verify_decimal_truncation_bug_42`).
3. Apply the fix and verify the test passes.
4. Run the full module test suite to confirm no regressions.
5. The test is permanent; it is never removed unless the feature it tests is removed.

For production incidents:

1. Write a test that reproduces the exact sequence of events from the audit log.
2. If the incident involved data corruption, add a data integrity check (§2.12) that would detect the same corruption.
3. Record the test in the post-incident report (`docs/runbooks/incidents/`).

## 10. User acceptance testing

### 10.1 Pilot plan

Before the production release, the system is tested with at least one real Equb group over at least two complete rounds (D01 master plan §10, Phase 6). The pilot uses the staging environment with production-equivalent configuration.

### 10.2 Pilot group requirements

- At least 5 real members using both the web app and the mobile app.
- The group uses the fixed rotation payout method (random draw tested separately with a second group if available).
- Members are in Ethiopia and use both English and Amharic.
- At least one member uses the Ethiopian calendar preference.
- At least one member tests the offline flow on the mobile app.

### 10.3 Acceptance checklist

| Step | Module | Verified by |
| --- | --- | --- |
| Create the group with name, rules, and settings | B03 | Owner |
| Invite members by code and link | B04 | Owner/Secretary |
| Members join using the mobile app | B04 | Members |
| Set fixed rotation payout order | B05 | Owner |
| Activate the group (all preconditions met) | B03 | Owner |
| Round opens automatically on the scheduled date | B06 | System (verified by owner) |
| Members receive contribution reminders (push and optional SMS) | B12 | Members |
| Members submit payment confirmations with evidence | B07 | Members |
| Treasurer verifies payments; one is rejected and resubmitted | B07 | Treasurer |
| A penalty is automatically applied after the grace period | B08 | System (verified by treasurer) |
| Treasurer requests a penalty waiver; owner approves | B08, B11 | Treasurer, Owner |
| Treasurer prepares the payout; system calculates amounts correctly | B09 | Treasurer |
| Owner approves the payout | B09, B11 | Owner |
| Treasurer completes the payout with evidence | B09 | Treasurer |
| Receipts are issued to all verified payers | B07 | Members |
| Treasurer reconciles the round | B10 | Treasurer |
| Round is closed | B06 | Treasurer |
| Second round repeats the cycle | B06–B09 | All |
| Secretary schedules a meeting; members RSVP | B13 | Secretary, Members |
| Meeting is held; attendance recorded; minutes saved | B13 | Secretary |
| Owner posts an announcement; members comment | B13 | Owner, Members |
| A proposal is created and voted on; quorum is met; rule change applies | B14 | Owner, Members |
| Owner generates a collection report and a member statement (PDF) | B16 | Owner |
| Member views their own statement in Amharic on mobile | B16, B02 | Member |
| Owner runs the closure check; all items pass | B21 | Owner |
| Group is closed and archived | B21 | Owner |
| Audit log shows all actions with correct actors and timestamps | B19 | Auditor |
| Platform admin can see the group in the admin list but no financial data | B22 | Platform admin |

### 10.4 Acceptance criteria

The pilot is considered successful when:

- Every row in the checklist above is completed without a workaround.
- No double payout, no ledger mismatch, and no cross-group data access occurred (verified by running the data integrity tests against the pilot database).
- Both English and Amharic rendered correctly in all clients and in exported PDFs.
- Ethiopian calendar dates converted correctly for the members who used that preference.
- Offline payment submission and vote casting worked and synced correctly.
- Push notifications were delivered for all expected events.
- No critical or high-severity bugs remain open.
- Feedback from pilot participants is collected and any UX issues are logged as tasks for Phase 7.
