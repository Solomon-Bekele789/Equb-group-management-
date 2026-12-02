# ADR-005: Mobile Offline Read Cache Plus Whitelisted Write Queue

- **Status:** Decided (2026-10-24)
- **Context:** Mobile users in Ethiopia may experience intermittent connectivity while viewing schedules or recording payment confirmations/votes.
- **Decision:** Cache read views in encrypted local SQLite (Drift) and allow offline queuing for only four idempotent actions (`payment_submit`, `vote_cast`, `meeting_rsvp`, `notifications_read`) replayed via `POST /sync/changes`. Financial approvals, verifications, and payouts always require live connectivity.
- **Consequences:** High reliability without a complex general-purpose conflict-resolution sync engine.
