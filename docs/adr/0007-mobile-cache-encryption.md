# ADR-007: Mobile Offline Cache Encryption via SQLCipher

- **Status:** Decided (2026-12-01)
- **Context:** `D05 §7.5` requires the local Drift SQLite cache on mobile to be encrypted at rest and wiped on sign-out.
- **Decision:** Use Drift backed by SQLCipher (`sqlcipher_flutter_libs` / encrypted `sqlite3`) with a 256-bit key generated on first launch and stored in platform secure storage (`flutter_secure_storage`: Keychain on iOS, EncryptedSharedPreferences/Keystore on Android).
- **Consequences:** Meets OWASP MASVS L1 data-at-rest protection; requires ProGuard rules on Android release builds.
