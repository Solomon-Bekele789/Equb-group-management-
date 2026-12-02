# Open Questions

Questions that need resolution before or during the listed phase. When resolved, move the entry to the **Resolved** section at the bottom with the decision and date.

## Phase 0 — Discovery and Rules

These questions come from the Master Project Plan §14.2. They must be answered through interviews with real Equb organizers before Phase 1 begins.

**Q-001: Payout amount and fees.** Is the payout amount always the full pool, or can the organizer take a fee or the group retain a reserve? This determines the `payout_deduction_type` and `payout_deduction_value` defaults in D06 §4 and the deduction logic in D03 B09.

**Q-002: Partial payments.** Are partial payments allowed, and how are they treated for lateness? The `allow_partial_payments` setting exists (D06 §4) but the default behavior and common group preferences need confirmation.

**Q-003: Penalty calculation.** How are penalties calculated and who approves waiving them? D03 B08 supports fixed and percentage with caps, but real-world norms need validation.

**Q-004: Post-payout non-payment.** What happens if a member who already received a payout stops contributing? Is this handled by the penalty system, suspension, removal, or a combination? Affects D03 B04 (removal rules) and B08 (penalty escalation).

**Q-005: Shared and multiple shares.** Can two people share one Equb share, or can one person hold multiple shares? The current model assumes one membership per user per group (D06 §4). Multi-share would require significant schema changes.

**Q-006: Payout approval authority.** Who is allowed to approve payouts: owner, treasurer, or both? The default approval policy (D06 §4) allows both, but some groups may have stricter rules.

**Q-007: Project nature.** Is the app a portfolio/learning project, a free tool for specific groups, or a commercial product? This affects legal review, hosting budget, support requirements, and whether a terms of service is needed.

**Q-008: Notification channel priority.** Which notification channels matter most to the target users: push, SMS, or both? Affects the SMS gateway decision (ADR-006) and the default notification preferences.

## Phase 1 — Foundation

**Q-009: SMS gateway selection (ADR-006).** Interface decided in `docs/adr/0006-sms-gateway-interface.md`; live Ethiopian-reachable vendor selection deferred to Phase 10 integration.

**Q-011: Mobile cache encryption (ADR-007).** Resolved — see **Resolved** below.

**Q-012: Container host (ADR-008).** Resolved — see **Resolved** below.

**Q-013: Supabase region (ADR-010).** Deferred to staging/production provisioning (see `docs/adr/0010-supabase-region.md`).

**Q-015: Error codes for generic HTTP errors.** D03 §2 has no code for 405 (wrong method) or other generic 4xx errors raised by the framework. Conservative choice: keep the HTTP status and use `VALIDATION_ERROR` (marked `TODO(plan)` in `app/core/errors.py`).

**Q-017: Token issuer and audience.** D02 §7 says the API checks `iss` and `aud` but not their values. Assumed the Supabase defaults: issuer `<SUPABASE_URL>/auth/v1` and audience `authenticated`. Confirm against a real token from your Supabase project.

**Q-LEGAL: Ethiopian data protection.** Confirm applicable data protection obligations, cross-border storage rules, and any financial-services regulation that applies to recording (not processing) payments. Required before the pilot (D07 §10, D02 §14).

---

## Resolved

- **Q-010 (ADR-009):** Use an in-house deterministic Ethiopian ↔ Gregorian converter verified against `packages/contracts/test-vectors/calendar.json` (2026-12-01, `docs/adr/0009-ethiopian-calendar-converter.md`).
- **Q-011 (ADR-007):** Use Drift + SQLCipher with key in `flutter_secure_storage` (2026-12-01, `docs/adr/0007-mobile-cache-encryption.md`).
- **Q-012 (ADR-008):** Use Fly.io (`equb-api`, `equb-worker`) per `D09 §2.1` (2026-12-01, `docs/adr/0008-container-host-flyio.md`).
- **Q-014:** Keep existing top-level folders `backend/`, `frontend/`, `mobile/`, flattened `frontend/frontend/` into `frontend/`, and deleted unused `backend/src/backend/main.py` (2026-12-01).
- **Q-016:** Added `AUTH_REAUTH_REQUIRED` (HTTP 403, `errors.auth.reauthRequired`) to `app/core/errors.py` per `D07 §7` (2026-12-01).
