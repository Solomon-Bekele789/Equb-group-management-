# D01 Agent Rules and Development Standards

Oct 24, 2026 · @solomon

Every AI coding agent follows these rules on every task, in every phase. If a task prompt conflicts with a rule here, stop and ask instead of choosing silently. Document map and shared decisions live in D00.

## 1. Ground rules

- Read D00 §3 (reading order), this document, and every document the task touches before writing code.
- When documents disagree, trust them in this order: D06 (data), D03 (backend behavior), D07 (security), D04 and D05 (clients), D02 (architecture), D08 (testing), D09 (deployment), D01 (standards), D10 (roadmap), D00 (document map). The Master Project Plan is superseded by the D-series for all technical detail (see D00 §5). Record the conflict in `docs/open-questions.md` and stop work on the conflicting part.
- Never invent requirements. If the plan is silent, write the question in `docs/open-questions.md`, pick the most conservative behavior, and mark the code `TODO(plan)`.
- Build only what the current phase (D10) lists. No extra features, settings, or screens.
- Reuse before creating: search for an existing component, service, or utility first.
- Business logic exists once, in the backend (D03). Clients display server-calculated values and never recompute money, penalties, balances, or statuses.
- Never commit secrets, real member data, or production URLs.

## 2. Task workflow

1. Restate the task and list the plan sections it implements (module IDs such as B07, page IDs, table names).
2. List files you expect to change. Search for all usages of anything you will modify.
3. Write or update tests first for behavior changes (regression test first for bugs).
4. Implement the smallest change that satisfies the plan.
5. Run formatters, linters, type checks, and the relevant test suites locally.
6. Update OpenAPI output, migrations, ERD, i18n files, and docs affected by the change.
7. Complete the checklist in §15 and open a pull request (§14).

## 3. Brand and design tokens

Brand personality: trustworthy, calm, clear. App name is a placeholder: use the constant `APP_NAME` everywhere; never hardcode a name.

Tokens live in one source file, `packages/design-tokens/tokens.json`. A generator script produces CSS variables for web and a Dart `ThemeData` extension for mobile. Components never contain raw hex values.

| Token | Light | Dark | Use |
| --- | --- | --- | --- |
| color.primary | #0F6B4F | #4FC39A | Primary buttons, links, active navigation |
| color.onPrimary | #FFFFFF | #06251B | Text on primary |
| color.primaryContainer | #E3F3EC | #12382B | Tonal backgrounds, selected rows |
| color.accent | #E8A317 | #F2B84B | Highlights and badges; never as text on white |
| color.onAccent | #2A1D00 | #2A1D00 | Text on accent |
| color.bg | #F7F9FA | #101418 | Page background |
| color.surface | #FFFFFF | #181D22 | Cards, dialogs, tables |
| color.surfaceAlt | #EEF1F3 | #20262C | Table headers, inputs at rest |
| color.border | #D5DBE0 | #323A42 | Dividers, input borders |
| color.text | #1B1F23 | #E6EAED | Body text |
| color.textMuted | #5A6670 | #A3ADB6 | Secondary text |
| color.success | #2E7D32 | #6FCF73 | Paid, verified, completed |
| color.warning | #9A5B00 | #F2B84B | Late, needs attention |
| color.danger | #C62828 | #FF8A80 | Overdue, rejected, destructive actions |
| color.info | #1565C0 | #7FB2F0 | Informational notices |

Light-theme text colors meet WCAG 2.2 AA (4.5:1) on their stated backgrounds. Re-check contrast whenever a value changes. Dark theme ships with the first UI release; the user picks Light, Dark, or System.

Spacing scale: 4, 8, 12, 16, 24, 32, 48, 64. Radius: 6 (inputs, buttons), 12 (cards, dialogs), 999 (pills). Elevation: 0, 1, 2 only. Motion: 150 ms for small changes, 250 ms for panels, ease-out; honor the system reduced-motion setting.

### 3.1 Status badges (one mapping for web and mobile)

| Color | Statuses (enum values from D06) |
| --- | --- |
| success | active, paid, verified, approved, completed, passed, present |
| warning | partial, late, pending (approval), unresolved, excused |
| danger | overdue, rejected, suspended, failed, removed |
| neutral | draft, scheduled, submitted, closed, archived, cancelled, left, absent |
| info | open, held |

Badge label text always comes from translation keys `status.<enum>.<value>`.

## 4. Typography

- Latin text: Inter. Ethiopic (Amharic) text: Noto Sans Ethiopic. Font stack: `Inter, 'Noto Sans Ethiopic', system-ui, sans-serif`. Bundle both fonts with the apps (web via self-hosted files, mobile as assets) so Amharic renders offline.
- Scale (size/line height, px): display 32/40, h1 28/36, h2 22/30, h3 18/26, body 16/24, small 14/20, caption 12/16. Increase line height by 10% when the active language is Amharic.
- Money and numeric table columns use tabular figures, right-aligned.
- Numerals are always Western digits (0–9) in both languages. Ethiopic numerals are not used.

## 5. Reusable components

Same names on both platforms (`ui/` on web, `core/widgets/` on mobile). Build these before feature screens; features compose them and do not restyle them.

| Component | Rules |
| --- | --- |
| AppButton | Variants: primary, secondary, tertiary, danger. Loading state disables and shows a spinner. |
| AppTextField, AppSelect, AppCheckbox, AppSwitch | Label above, helper text, error text below, required marker, disabled state. |
| MoneyInput | Decimal keyboard, max 2 decimals, sends a decimal string such as `1250.00`. |
| MoneyText | Formats with the group currency and active locale. Negative values use a minus sign and danger color only for debits. |
| DateField, DateTimeField | Calendar-aware (§8). Value in, value out is an ISO string; display follows the user calendar preference. |
| StatusBadge | Uses the mapping in §3.1. |
| DataTable (web) / ListTile and Card lists (mobile) | Sort, filter, keyset pagination, empty and error states, row actions gated by role. |
| StatCard | Label, value, optional delta; used on dashboards. |
| PageHeader | Title, breadcrumb or back, primary action slot. |
| EmptyState, ErrorState, LoadingSkeleton, ForbiddenState | Required on every data view (§7). |
| ConfirmDialog | Required for destructive and financial actions; names the object and the consequence. |
| FileUploadField | Type and size checks before upload, progress, retry, preview. |
| RoleGuard | Hides or disables UI by role. Never the only protection; the API enforces permissions. |
| Toast / Snackbar | Success and recoverable errors only. Blocking errors use inline messages. |
| LanguageSwitcher, CalendarSwitcher | Persist to the user profile. |

## 6. Layout and responsive design

- Web breakpoints: sm 640, md 768, lg 1024, xl 1280. Layout is mobile-first.
- Web shell: top bar (group switcher, search, notifications, profile), left sidebar from lg up, drawer below lg. Content max width 1280 px. Page header at the top of every page.
- Forms: one column, max width 640 px, primary action bottom-right (web) or full-width bottom (mobile). Group related fields with a section title.
- Tables become stacked cards below md. Never rely on horizontal scrolling for key data.
- Touch targets: at least 44 px (web) and 48 dp (mobile). Visible focus ring on web (2 px color.primary, offset 2 px).
- Mobile: bottom navigation with at most 5 items, safe-area padding, tablet layouts use a two-pane master-detail from 600 dp width.

## 7. UX standards

- Every data view implements five states: loading (skeleton), empty (explains and offers the next action), error (message plus retry), forbidden (explains which role is needed), and success.
- Forms validate on blur and on submit, using the same rules as the API (D03). Server validation errors are mapped back to fields by `details[].field`.
- Buttons that trigger requests are disabled while pending. Mutations send an `Idempotency-Key` (§10).
- Destructive or financial actions always confirm. Payout approval, verification, adjustment, and group closure show a summary of amounts before confirming.
- After a mutation, update or invalidate the affected queries. Never leave stale totals on screen.
- Show who and when for financial records (actor name, timestamp in the user calendar).
- Never use color as the only signal. Pair color with an icon or text.
- Error text is friendly and specific, comes from `message_key`, and never shows stack traces or raw server messages.

## 8. Localization and calendar

- Languages: English (`en`) and Amharic (`am`). Both are complete before any feature merges. A string without both translations fails CI.
- No hardcoded user-visible text. Keys use `module.screen.element`, for example `contributions.verify.confirmTitle`. Use ICU message format for plurals and parameters.
- Single source: `packages/i18n/en.json` and `am.json`. A script generates web resources and Flutter ARB files. Never edit generated files.
- The server renders notification and report text in the recipient’s language using the same key system.
- Amharic copy is reviewed by a native speaker before each release.
- Dates in storage and in the API are Gregorian: dates as `YYYY-MM-DD`, timestamps as RFC 3339 UTC. Display converts using the user’s calendar preference (`gregorian` or `ethiopian`) and the group’s time zone (default `Africa/Addis_Ababa`, UTC+3, no daylight saving).
- Ethiopian calendar: 12 months of 30 days plus Pagume (5 days, 6 in a leap year). Leap years are those where `year % 4 == 3`. Implement one tested converter per client through Julian Day Number, or adopt a vetted package only if it passes the shared vectors below. Never convert on the server for display.
- Shared test vectors (`packages/contracts/test-vectors/calendar.json`): 1 Meskerem 2016 = 2023-09-12; 6 Pagume 2015 = 2023-09-11; 1 Meskerem 2018 = 2025-09-11; 1 Meskerem 2019 = 2026-09-11; 14 Tikimt 2019 = 2026-10-24. Every client test suite loads this file.
- Date pickers show the chosen calendar, validate Pagume days, and return ISO Gregorian values.
- Recurring schedules (monthly) follow the group’s `schedule_calendar` setting; the server generates the dates and stores them as Gregorian.
- Currency: group currency, default ETB, 2 decimals. English shows `ETB 1,250.00`; Amharic shows `ብር 1,250.00`.

## 9. Coding conventions and structure

### 9.1 Backend (Python)

- Layers: router → service → repository. Routers parse input and call services. Services hold business rules and transactions. Repositories hold queries. No business logic in routers or models.
- Pydantic schemas (request and response) are separate from SQLAlchemy models. Do not return ORM objects.
- Ruff (lint and format), mypy strict, full type hints, async everywhere, `snake_case`. No SQL built by string interpolation.
- One folder per module under `app/modules/<name>/` containing `router.py`, `schemas.py`, `service.py`, `repository.py`, `models.py`, `errors.py`, and `tests/`.
- Functions under 50 lines, files under 400 lines; split when exceeded.

### 9.2 Web (React)

- TypeScript strict, no `any`, ESLint and Prettier. Feature folders under `src/features/<module>/` with `api/`, `components/`, `pages/`, `hooks/`, `schemas/`.
- Server state: TanStack Query. Forms: React Hook Form with Zod schemas. Routing: React Router with route-level role guards. No global store for server data.
- API calls only through the generated typed client in `src/api/`. No raw `fetch` in features.

### 9.3 Mobile (Flutter)

- Dart analyzer with strict rules (`very_good_analysis` or equivalent), null safety, no `dynamic`. Feature-first folders under `lib/features/<module>/` with `data/`, `domain/`, `presentation/`.
- State: Riverpod. Navigation: go\_router. HTTP: Dio through one `ApiClient`. Models: immutable with generated serialization. No business logic in widgets.

### 9.4 Naming and structure

- Same module names across backend, web, and mobile (for example `contributions`, `payouts`, `ledger`).
- Database names: plural `snake_case` tables, singular column names, foreign keys `<table_singular>_id`.
- Never edit generated code. Regenerate it.

## 10. Cross-cutting technical rules

- Money: server stores `NUMERIC(14,2)`. JSON carries money as strings (`"1250.00"`). Clients never use floating point for money and never add or compare amounts except for display of values the server already provided.
- IDs: UUID strings. Timestamps: `timestamptz`, UTC.
- Idempotency: every `POST`, `PATCH`, or `DELETE` that changes financial or approval state sends `Idempotency-Key` (a fresh UUID per user action, reused on retry). The server returns the stored response for a repeated key.
- Errors: all errors use the shape `{code, message_key, message, details, request_id}` (D03 §2). Clients branch on `code`, never on message text.
- Pagination: keyset pagination with `limit` (default 25, max 100) and `cursor`; responses are `{items, next_cursor}`.
- Performance budgets: API p95 under 300 ms for reads and 500 ms for writes at pilot load; no N+1 queries (tests assert query counts on list endpoints); web initial JavaScript under 250 KB gzipped, LCP under 2.5 s on a 4G connection; mobile cold start under 3 s on a mid-range Android device.
- Logging: structured JSON, include `request_id`, user id, group id; never log tokens, passwords, full phone numbers, or payment references in plain text.

## 11. Security rules

Full plan in D07. Non-negotiable for agents:

- Every endpoint declares authentication and a permission dependency. Group-scoped data is always filtered by `group_id` after the membership check.
- Validate all input with schemas. Never trust client-provided role, group, or amount values.
- Secrets only in environment variables or the secret manager. The service-role key never leaves the server.
- Uploaded files are validated by size and by content type (magic bytes), stored in private buckets, and served by short-lived signed URLs.
- Financial changes happen inside a database transaction with row locks where D03 says so, and always write an audit record.

## 12. Testing rules

Full plan in D08. Minimum for any change: unit tests for new logic, an API test per new endpoint (success, validation error, permission denied for each disallowed role, not found), UI tests for new states, and a regression test for each bug fixed. Financial modules (contributions, payouts, ledger, penalties, reconciliation) require 90% line coverage and property-based tests for calculations.

## 13. Modifying existing code safely

1. Search for every usage of the symbol, endpoint, table, or translation key you change.
2. Do not change a public API shape without updating the OpenAPI snapshot, both clients, and the tests in the same pull request. Breaking changes need an ADR and a new version path.
3. Database changes are additive first (expand), then switch code, then remove old columns in a later migration (contract). Never edit a merged migration.
4. Do not mix refactoring with behavior changes in one pull request.
5. Run the full test suite, not only the tests near your change.
6. Protected code needs an extra reviewer through CODEOWNERS: `ledger`, `payments`, `payouts`, `approvals`, money utilities, permission dependencies, auth, and migrations.
7. New behavior that changes existing group behavior ships behind a setting or flag with a safe default.
8. If a change breaks an unrelated test, fix the cause or revert your change; never delete or weaken the test.

## 14. Documentation and Git workflow

- Trunk-based development. Branches: `feat/<phase>-<module>-<slug>`, `fix/<module>-<slug>`, `chore/<slug>`. Short-lived, rebased on `main`.
- Conventional Commits (`feat(payments): verify payment with row lock`). One pull request per task, ideally under 400 changed lines.
- Pull request template: plan sections implemented, screenshots for UI (both languages, light and dark for new screens), tests added, migration and rollback notes, security considerations, checklist from §15.
- Required CI checks before merge: lint, type check, unit and integration tests, OpenAPI diff check, i18n completeness, migration check on a clean database, dependency audit.
- Squash merge. `main` is always deployable. No direct pushes.
- Documentation updates are part of the task: OpenAPI (generated), ERD (generated), ADR in `docs/adr/NNNN-title.md` for any architectural decision, `CHANGELOG.md` entry, and README updates when setup changes.
- Code comments explain why, not what. Public functions in services have docstrings stating rules and errors raised.

## 15. Definition of done (every task)

- [ ] Implements exactly the plan sections named in the task; no extras.
- [ ] Lint, format, and type checks pass.
- [ ] Tests added and passing; coverage targets met.
- [ ] Permissions enforced in the API and reflected in the UI.
- [ ] All five UI states handled (web and mobile where applicable).
- [ ] English and Amharic strings added; no hardcoded text.
- [ ] Dates and money use the shared components and formats.
- [ ] Audit record written for important changes.
- [ ] OpenAPI, ERD, migrations, and docs updated.
- [ ] No secrets, debug code, or commented-out code.
- [ ] Pull request description complete.

## 16. Forbidden actions

- Calculating or caching financial totals on the client.
- Deleting or updating ledger, audit, or approved financial records outside the documented reversal flow.
- Disabling security checks, lint rules, or tests to make a build pass.
- Calling Supabase tables directly from web or mobile clients.
- Adding dependencies without checking license, maintenance, and size, and recording the reason in the pull request.
- Editing applied migrations, generated files, or lockfiles by hand.
- Starting work outside the current phase of D10.
