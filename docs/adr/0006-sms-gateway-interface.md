# ADR-006: SMS Gateway Provider Interface

- **Status:** Proposed (interface decided; live vendor pending Stage 7 / Phase 10 integration)
- **Context:** Equb reminders and overdue notices optionally support SMS to Ethiopian numbers (`+2519...` / `+2517...`).
- **Decision:** Abstract SMS delivery behind a `SmsGateway` interface (`send(phone, text) -> delivery_id`, `status(delivery_id) -> status`) with a console/log stub for local & staging and HTTP adapter configured via `SMS_GATEWAY_URL` and `SMS_GATEWAY_API_KEY` for production. Select and test the live Ethiopian-reachable gateway before Phase 10 exit.
- **Consequences:** Backend `B12` notifications and worker can be built and tested deterministically without blocking on vendor onboarding.
