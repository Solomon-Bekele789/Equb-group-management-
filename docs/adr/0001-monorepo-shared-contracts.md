# ADR-001: Monorepo with Shared Contracts, Tokens, and i18n

- **Status:** Decided (2026-10-24)
- **Context:** The FastAPI backend, React web client, and Flutter mobile client share API contracts, design tokens, calendar/money test vectors, and English/Amharic translations.
- **Decision:** Use one monorepo (`backend/`, `frontend/`, `mobile/`, `packages/`) with generated OpenAPI contracts, design tokens, and i18n bundles. Per `Q-014`, retain existing top-level directory names `backend/`, `frontend/`, `mobile/`.
- **Consequences:** All three apps stay synchronized via `make gen` and CI contract checks without cross-repo version drift.
