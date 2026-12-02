# ADR-009: In-House Ethiopian Calendar Converter Verified Against Shared Vectors

- **Status:** Decided (2026-12-01)
- **Context:** `D01 §8` requires exact Ethiopian ↔ Gregorian date conversion (including Pagume 5/6 leap-year rule `year % 4 == 3`) across Python, TypeScript, and Dart matching `packages/contracts/test-vectors/calendar.json`.
- **Decision:** Use a deterministic in-house converter in each runtime (`backend/app/core/calendar.py` already passes all 5 shared vectors) rather than third-party packages with inconsistent Pagume or leap-year rules.
- **Consequences:** Zero external dependency risk; all three clients are guaranteed identical behavior against the shared vector suite.
