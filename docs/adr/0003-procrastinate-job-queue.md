# ADR-003: Procrastinate Job Queue over Redis-Based Queues

- **Status:** Decided (2026-10-24)
- **Context:** Background tasks (opening rounds, applying penalties, sending reminders, closing polls, generating large reports) need durability and periodic scheduling without extra infrastructure cost.
- **Decision:** Use Procrastinate backed by the existing PostgreSQL database in a separate worker process (`app.worker`).
- **Consequences:** No Redis instance to provision or monitor; job state participates in transactional backups.
