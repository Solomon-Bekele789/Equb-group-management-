# ADR-004: Backend-Proxied File Upload to Private Supabase Storage

- **Status:** Decided (2026-10-24)
- **Context:** Payment evidence, payout evidence, and meeting minutes contain sensitive financial/personal artifacts.
- **Decision:** Clients upload files via FastAPI multipart endpoints (`B15`), which validate size and magic bytes, strip image EXIF metadata, compute SHA-256, and upload using the server-only `SUPABASE_SERVICE_ROLE_KEY` to private buckets. Downloads use 60-second signed URLs issued after membership/role verification.
- **Consequences:** The service-role key never leaves the backend and unlinked/malicious uploads are blocked centrally.
