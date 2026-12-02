# ADR-002: Backend-Only Database Access with Deny-All RLS

- **Status:** Decided (2026-10-24)
- **Context:** Financial records (obligations, payments, ledger, payouts) require strict transactional integrity and server-side RBAC.
- **Decision:** Web and mobile clients never query Supabase PostgreSQL tables directly. All business data goes through FastAPI using the dedicated `app_backend` Postgres role, while Row-Level Security (RLS) is enabled on every table with zero policies for `anon` and `authenticated`.
- **Consequences:** Even if an anon key leaks, direct client table access is blocked; authorization logic lives once in FastAPI.
