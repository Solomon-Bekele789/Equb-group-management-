# ADR-008: Container Host for API and Worker (Fly.io)

- **Status:** Decided (2026-12-01)
- **Context:** `D09 §2.1` needs a container host supporting separate API (`equb-api`) and Procrastinate worker (`equb-worker`) processes with low latency to Supabase.
- **Decision:** Standardize on Fly.io (`equb-api` + `equb-worker` Docker containers) as defined in `D09 §2.1` and `§3`.
- **Consequences:** Standard Dockerfiles in `backend/` remain portable to Render, Railway, or VPS if hosting requirements ever change.
