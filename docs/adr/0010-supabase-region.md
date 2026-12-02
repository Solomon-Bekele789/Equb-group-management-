# ADR-010: Supabase Region Selection

- **Status:** Proposed (latency measurement pending production Supabase provisioning)
- **Context:** `D02 §14` and `D09 §2.1` specify choosing the Supabase & Fly.io region with the lowest measured latency from Addis Ababa (candidates: `eu-central-1` / `me-south-1` / `ap-south-1` on Supabase paired with `jnb`/`bom`/`fra` on Fly.io).
- **Decision:** Keep local development environment-agnostic; benchmark candidate regions from an Ethiopian network prior to staging/production provisioning in Phase 11–12.
- **Consequences:** No code changes needed; only `SUPABASE_URL` and Fly.io `primary_region` are affected at deployment time.
