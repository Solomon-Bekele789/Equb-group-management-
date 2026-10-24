# D05 Mobile (Flutter) Client Development Plan

Oct 24, 2026 · @solomon

The Flutter mobile app gives members and officers access to their Equb groups on Android and iOS. It calls the same FastAPI backend as the web app (D03) and never implements financial calculations, status derivations, or balance computations. This document defines every screen, navigation path, state management pattern, offline architecture, and platform-specific rule. The offline architecture in §7 is the authoritative reference for D03 B20.

## 1. Conventions

Rules from D01 §9.3 and D02 §6 apply without exception.

| Topic | Rule |
| --- | --- |
| Language | Dart, null safety, no `dynamic`, strict analyzer rules (`very_good_analysis` or equivalent) |
| State management | flutter_riverpod (Riverpod 2.x with code generation where stable) |
| Navigation | go_router with `ShellRoute` for the bottom navigation shell; deep links for notifications |
| HTTP | Dio through one `ApiClient` singleton; no raw HTTP calls in features |
| Models | Immutable with `freezed` and `json_serializable` (or `dart_mappable`); generated serialization; never hand-write `fromJson`/`toJson` |
| Structure | Feature-first folders under `lib/features/<module>/` with `data/`, `domain/`, `presentation/` |
| Business logic | None in widgets. Widgets read providers, dispatch actions, and display server-computed values |
| Formatting | `dart format`, analyzer zero warnings, import sorting |
| Naming | Same module names as backend and web (D01 §9.4): `contributions`, `payouts`, `ledger`, etc. |
| Testing | Widget tests for every screen state, integration tests for critical flows (§10 of D08) |
| Assets | Fonts (Inter, Noto Sans Ethiopic) bundled as assets; design tokens from `packages/design-tokens/` |

File and folder structure:

```text
apps/mobile/
  lib/
    app/                      # App widget, router, theme, providers
    core/
      api/                    # ApiClient, interceptors, error mapping
      auth/                   # AuthService, token storage, biometric
      cache/                  # Drift database, cache manager
      sync/                   # SyncService, write queue, connectivity
      widgets/                # Shared widgets (§6)
      l10n/                   # Generated ARB localization
      theme/                  # ThemeData from design tokens
      utils/                  # Money formatting, date conversion, constants
    features/
      auth/                   # Login, register, password reset, setup
      dashboard/
      groups/
      members/
      payout_order/
      rounds/
      contributions/
      payments/
      penalties/
      payouts/
      ledger/
      approvals/
      reports/
      announcements/
      meetings/
      polls/
      notifications/
      search/
      documents/
      profile/
  test/                       # Unit and widget tests
  integration_test/           # Integration tests
  assets/
    fonts/
    i18n/                     # Generated from packages/i18n
```

## 2. Navigation map

The app uses a `ShellRoute` for the main scaffold (bottom navigation bar) and nested routes for feature screens. Authentication routes live outside the shell.

| Path | Screen | D03 module | Role | Phase |
| --- | --- | --- | --- | --- |
| `/login` | LoginScreen | B02 | public | 1 |
| `/register` | RegisterScreen | B02 | public | 1 |
| `/forgot-password` | ForgotPasswordScreen | B02 | public | 1 |
| `/reset-password` | ResetPasswordScreen | B02 | public | 1 |
| `/setup-password` | SetupPasswordScreen | B02 | public | 1 |
| `/biometric-setup` | BiometricSetupScreen | B02 | authenticated | 1 |
| `/` | DashboardScreen | B18 | authenticated | 3 |
| `/groups` | GroupSwitcherScreen | B03 | authenticated | 2 |
| `/groups/create` | GroupCreateScreen | B03 | authenticated | 2 |
| `/groups/:gid` | GroupDetailScreen | B03 | member | 2 |
| `/groups/:gid/settings` | GroupSettingsScreen | B03 | O | 2 |
| `/groups/:gid/members` | MemberListScreen | B04 | member | 2 |
| `/groups/:gid/members/:mid` | MemberDetailScreen | B04 | member | 2 |
| `/groups/:gid/members/invite` | InviteScreen | B04 | O, S | 2 |
| `/groups/:gid/join-requests` | JoinRequestListScreen | B04 | O, S | 2 |
| `/groups/:gid/payout-order` | PayoutOrderScreen | B05 | member | 3 |
| `/groups/:gid/draw` | DrawResultScreen | B05 | member | 3 |
| `/groups/:gid/schedule` | ScheduleScreen | B06 | member | 3 |
| `/groups/:gid/rounds` | RoundListScreen | B06 | member | 3 |
| `/groups/:gid/rounds/:rid` | RoundDetailScreen | B06 | member | 3 |
| `/groups/:gid/rounds/:rid/obligations` | ObligationListScreen | B06 | member | 3 |
| `/groups/:gid/obligations/:oid` | ObligationDetailScreen | B06 | member | 3 |
| `/groups/:gid/obligations/:oid/pay` | SubmitPaymentScreen | B07 | M (own) | 4 |
| `/groups/:gid/payments` | PaymentListScreen | B07 | O, T, S, A | 4 |
| `/groups/:gid/payments/:pid` | PaymentDetailScreen | B07 | member | 4 |
| `/groups/:gid/payments/:pid/verify` | VerifyPaymentScreen | B07 | O, T | 4 |
| `/groups/:gid/receipts/:rid` | ReceiptScreen | B07 | member | 4 |
| `/groups/:gid/documents` | DocumentListScreen | B15 | member | 4 |
| `/groups/:gid/documents/:did` | DocumentDetailScreen | B15 | member | 4 |
| `/groups/:gid/penalties` | PenaltyListScreen | B08 | member | 5 |
| `/groups/:gid/payouts` | PayoutListScreen | B09 | member | 5 |
| `/groups/:gid/payouts/:pid` | PayoutDetailScreen | B09 | member | 5 |
| `/groups/:gid/ledger` | CashbookScreen | B10 | member | 6 |
| `/groups/:gid/expenses` | ExpenseListScreen | B10 | O, T, S, A | 6 |
| `/groups/:gid/reconciliations` | ReconciliationListScreen | B10 | O, T | 6 |
| `/approvals` | ApprovalInboxScreen | B11 | O, T, S | 5 |
| `/approvals/:aid` | ApprovalDetailScreen | B11 | eligible decider | 5 |
| `/groups/:gid/reports` | ReportMenuScreen | B16 | member | 6 |
| `/groups/:gid/reports/statement` | MemberStatementScreen | B16 | member | 6 |
| `/groups/:gid/announcements` | AnnouncementListScreen | B13 | member | 7 |
| `/groups/:gid/announcements/:aid` | AnnouncementDetailScreen | B13 | member | 7 |
| `/groups/:gid/meetings` | MeetingListScreen | B13 | member | 7 |
| `/groups/:gid/meetings/:mid` | MeetingDetailScreen | B13 | member | 7 |
| `/groups/:gid/polls` | PollListScreen | B14 | member | 7 |
| `/groups/:gid/polls/:pid` | PollDetailScreen | B14 | member | 7 |
| `/groups/:gid/polls/:pid/vote` | VoteScreen | B14 | active member | 7 |
| `/notifications` | NotificationListScreen | B12 | authenticated | 8 |
| `/groups/:gid/search` | SearchScreen | B17 | member | 8 |
| `/profile` | ProfileScreen | B02 | authenticated | 1 |
| `/profile/devices` | DeviceListScreen | B02 | authenticated | 1 |
| `/profile/notification-preferences` | NotificationPreferencesScreen | B02 | authenticated | 8 |
| `/join/:code` | JoinPreviewScreen | B04 | authenticated | 2 |
| `/invite/:code` | InviteDeepLinkScreen | B04 | authenticated | 2 |

Role abbreviations: O owner, T treasurer, S secretary, M member, A auditor. "member" means any active member of the group. "authenticated" means any signed-in user. "public" means no token required.

Guards: `GoRouterRedirect` checks `AuthService.isAuthenticated` for non-public routes. Group-scoped routes load the membership and check role; a missing or inactive membership redirects to a `ForbiddenScreen`. The API enforces permissions regardless (D07 §4).

## 3. Module-by-module screen specifications

### 3.1 Auth (B02) — Phase 1

**LoginScreen.** Email and password fields with validation (email format, password not empty). "Forgot password?" link. Login button dispatches `AuthNotifier.login()`. Error banner for `AUTH_INVALID_TOKEN`, `AUTH_ACCOUNT_DISABLED`. On success, redirect to `/` or the deep link that triggered the auth guard. Supports "Sign in with biometrics" button when biometric is enrolled.

**RegisterScreen.** Fields: display name (2–80), email, phone (E.164 with Ethiopian prefix hint), password (minimum 10, strength indicator), confirm password. Submit calls Supabase Auth `signUp`. On success, shows "Check your email" confirmation screen.

**ForgotPasswordScreen.** Email field. Submit calls Supabase Auth `resetPasswordForEmail`. Always shows success message regardless of whether the email exists (anti-enumeration, D07 §5).

**ResetPasswordScreen.** Deep link with token. New password and confirm. Calls Supabase Auth `updateUser`. Redirects to login on success.

**SetupPasswordScreen.** Same as reset but for first-time setup from an invitation link.

**BiometricSetupScreen.** Shown after first successful login. Uses `local_auth` to check availability. On opt-in, stores a flag in secure storage. Can be skipped.

**ProfileScreen.** Displays and edits display name, phone, language (EN/AM), calendar (Gregorian/Ethiopian). Avatar upload through B15. `GET /me`, `PATCH /me`. Sign-out button clears tokens, cache, and navigates to `/login`. "Delete account" with confirmation dialog (blocked for sole owner, `RULE_VIOLATION`). Data export (`GET /me/export`).

**DeviceListScreen.** Lists registered push tokens. Swipe to delete (`DELETE /me/devices/{token}`).

### 3.2 Dashboard (B18) — Phase 3

**DashboardScreen.** The home tab. Two layouts based on role:

*Officer view* (O, T, S): stat cards for total members, expected vs collected (current round), group balance, pending approvals count. Next three deadlines as a timeline. Next payout (recipient name, date, status badge). Outstanding obligations count. Recent activity list (last 10 events). Tap any card to navigate to the relevant screen.

*Member view* (M, A): stat cards for own next due date and amount, own outstanding balance, own payout turn (position and estimated date). Next payout recipient. Recent receipts. Tap to navigate.

Data: `GET /groups/{gid}/dashboard` (if a group is selected) or `GET /me/overview` (cross-group). Providers: `dashboardProvider(groupId)`, `overviewProvider`.

If the user has multiple groups, the dashboard shows the overview first. Tapping a group card enters that group's dashboard.

States: loading (shimmer skeletons matching card layout), empty (new user with no groups → "Create or join a group" CTA), error (retry button), forbidden (not shown; users always see their own dashboard).

### 3.3 Groups (B03) — Phase 2

**GroupSwitcherScreen.** List of the user's groups from `GET /me/groups`. Each card shows group name, role badge, status badge, member count, next due date. Tap to select and navigate to `/groups/:gid`. FAB to create a new group.

**GroupCreateScreen.** Form: name (3–80), description (≤500), contribution amount (MoneyInput), currency (default ETB), frequency (dropdown: weekly, biweekly, monthly, custom_days), interval_days (shown only for custom_days, 1–365), rounds_total (2–500), start_date (DateField), payout_method (radio: fixed_rotation, random_draw), timezone (default Africa/Addis_Ababa). Submits `POST /groups`. On success, navigates to the new group detail.

**GroupDetailScreen.** Header with group name, status badge, and contribution amount. Tabs or scrollable sections: Overview (key stats, lifecycle actions for O: activate, suspend, resume, archive with ConfirmDialog), Schedule (upcoming rounds), Members (count and link to member list). Settings link for O.

**GroupSettingsScreen.** Read-only for non-owners. Editable form for O in draft status. Fields from D06 §4 `group_settings`: penalty toggle and config, partial payments toggle, payout collection requirement, payout deduction type and value, reconciliation requirement, reminder days, voting requirement, quorum and threshold, join requests toggle, SMS toggle. Approval policies section. `PATCH /groups/:gid/settings`. After activation, most fields are read-only (changeable only through B14 rule changes).

### 3.4 Members (B04) — Phase 2

**MemberListScreen.** `GET /groups/:gid/members`. List tiles: avatar initials, display name, member number, role chip, status badge. Search field filters by name. Filter chips for status. Phone numbers visible only to O, T, S, A (provider omits them for M). Pull-to-refresh.

**MemberDetailScreen.** Header: name, role, status, member number, payout position. Financial summary section (`GET /members/:mid/financial-summary`): contribution history, missed payments, outstanding balance, payout turn. Role-gated actions: suspend (O), reinstate (O), remove (O, with ConfirmDialog showing consequence). For own membership: edit name, phone.

**InviteScreen.** Form: role on join (dropdown), max uses (1–500), expiry (date picker, max 30 days). Generates invitation via `POST /groups/:gid/invitations`. Shows a shareable link or code that can be copied or shared via the platform share sheet.

**JoinRequestListScreen.** `GET /groups/:gid/join-requests`. Cards with requester name, message, date. Approve and reject buttons. Reject requires a comment (minimum 5 characters via bottom sheet).

**JoinPreviewScreen.** Deep link from `/join/:code`. Shows group name, member count, status via `GET /invitations/:code`. "Join" button calls `POST /invitations/:code/join`.

### 3.5 Payout order and draws (B05) — Phase 3

**PayoutOrderScreen.** Numbered list of members in payout order. For O in draft status: drag-to-reorder with `ReorderableListView`, save button (`PUT /groups/:gid/payout-order`). For random_draw groups: "Run draw" button (`POST /groups/:gid/draw`), with ConfirmDialog explaining the draw is irreversible. After activation: read-only.

**DrawResultScreen.** `GET /groups/:gid/draw`. Shows the ordered result with the SHA-256 hash for verification. Timestamp and who executed.

### 3.6 Rounds and obligations (B06) — Phase 3

**ScheduleScreen.** `GET /groups/:gid/schedule`. Timeline view: each round as a card with round number, recipient name, opens_on, due_on, status badge, payout status. Current round highlighted. Scrolls to the current or next round on open.

**RoundListScreen.** `GET /groups/:gid/rounds`. Data table (card list on mobile): round number, status, opens_on, due_on, collection total vs expected, payout status. Filter chips for round_status. Tap to detail.

**RoundDetailScreen.** Header: round number, status, dates, recipient. Summary cards: obligations count, total expected, total collected, payout status. Link to obligation list. Actions for O, T: open early (scheduled round), close (with precondition checks).

**ObligationListScreen.** `GET /rounds/:rid/obligations`. Cards per member: name, base amount, penalty amount (if any), verified amount, payment state badge. Filter by payment state. Members see all obligations' state and amounts (transparency per D03 B06).

**ObligationDetailScreen.** Full details for one obligation: member name, amounts breakdown, payment state, due dates, payments list. "Pay now" button for own obligation (navigates to SubmitPaymentScreen).

### 3.7 Payments and receipts (B07) — Phase 4

**SubmitPaymentScreen.** For a member paying their own obligation. Form: amount (MoneyInput, pre-filled with outstanding; if partial payments disabled, locked to exact amount), method (radio: cash, bank_transfer, mobile_money), paid_on (DateField, not in the future, not before start_date), reference (required for bank_transfer and mobile_money, 3–64 chars), note (≤500 chars). Evidence upload: camera button or gallery picker, up to 5 images/PDFs, compressed before upload (§10). `Idempotency-Key` header. `POST /obligations/:oid/payments`. On success: confirmation screen with receipt info or "awaiting verification" message. Queued offline (§7.2).

**PaymentListScreen.** For officers: `GET /groups/:gid/payments`. Filter by status, round, member, method, date range. Cards: member name, amount, method icon, status badge, date. Tap to detail. Badge count for `submitted` (pending verification).

**PaymentDetailScreen.** Full payment details: amount, method, reference (shown only to O, T, S, A; own for M), paid_on, status, submitter, verifier. Evidence thumbnails with tap to view (signed URL). Actions: verify (O, T, not submitter, not payer), reject (with reason), reverse (with approval).

**VerifyPaymentScreen.** Displayed to O, T. Shows payment details, evidence images (full-screen zoomable), member's obligation status. "Verify" button with ConfirmDialog showing the amount and the allocation (principal vs penalty). "Reject" button with reason field (minimum 5 characters). `POST /payments/:pid/verify` or `/reject` with `Idempotency-Key`.

**ReceiptScreen.** `GET /payments/:pid/receipt`. Displays receipt number, group, member, amount, method, date, verifier. "Download PDF" button (`GET /receipts/:rid/pdf`, opens in system PDF viewer or in-app WebView). Share button.

### 3.8 Documents (B15) — Phase 4

**DocumentListScreen.** `GET /groups/:gid/documents`. Grouped by kind. Each item shows file name, type icon, size, uploaded date, uploader. Tap to detail.

**DocumentDetailScreen.** Metadata display. "View" button for images (in-app viewer) and PDFs (system viewer via signed URL from `GET /documents/:did/url`). Delete button (uploader or O, blocked if linked to verified financial record).

Upload is integrated into payment, payout, and expense screens rather than a standalone upload screen.

### 3.9 Penalties (B08) — Phase 5

**PenaltyListScreen.** `GET /groups/:gid/penalties` (O, T, S, A) or own via obligation detail (M). Cards: member name, obligation round, penalty amount, type (fixed/percentage), status badge (applied/waived), period. For O, T: "Request waiver" button navigates to a bottom sheet with reason field (≥10 chars), calls `POST /penalties/:pid/waive` which creates an approval request.

### 3.10 Payouts (B09) — Phase 5

**PayoutListScreen.** `GET /groups/:gid/payouts`. Cards: round number, recipient name, net amount, status badge, date. Members see recipient, status, amounts (transparency). Tap to detail.

**PayoutDetailScreen.** Header: round, recipient, gross, deduction, net. Status timeline: pending → approved → completed. Evidence (for O, T, S, A). For T, O: "Complete" button (when approved) opens a form: paid_on, method, reference, evidence upload. `POST /payouts/:pid/complete` with `Idempotency-Key`.

### 3.11 Ledger and cashbook (B10) — Phase 6

**CashbookScreen.** `GET /groups/:gid/cashbook?from=&to=`. Summary cards: opening balance, money in (by type), money out (by type), closing balance. Date range picker. For O, T, S, A: tap a category to see ledger entries. For M: totals and group balance only. Scrollable ledger entry list with infinite cursor pagination.

**ExpenseListScreen.** `GET /groups/:gid/expenses`. Cards: title, amount, category, status badge, date. For O, T: FAB to submit new expense (form: title, category, amount, date, payee, method, evidence). Approval flow via B11.

**ReconciliationListScreen.** `GET /groups/:gid/reconciliations`. For O, T only. Cards: as_of date, ledger balance, counted total, difference, status badge. FAB to create new reconciliation: enter counted amounts per payment method, the service computes the difference.

### 3.12 Approvals (B11) — Phase 5

**ApprovalInboxScreen.** `GET /approvals` (cross-group). Filter by group. Cards: action type, subject description, requester name, group name, time remaining, required approvals count. Badge for pending count (shown on bottom nav). Tap to detail.

**ApprovalDetailScreen.** Shows: action type, requester, payload summary (e.g., payout amount and recipient for `payout_approve`, expense details for `expense_post`), decisions so far, required count. "Approve" and "Reject" buttons. Reject requires comment (≥5 chars). `POST /approvals/:aid/decide` with `Idempotency-Key`. ConfirmDialog before approve showing the financial impact.

### 3.13 Reports (B16) — Phase 6

**ReportMenuScreen.** List of available reports based on role. Members: own statement. Officers: collection, outstanding, payouts, cashbook, punctuality, round, settlement. Tap to view or request export.

**MemberStatementScreen.** `GET /members/:mid/statement?from=&to=`. Date range picker. List of financial events (payments, receipts, penalties, payouts) with running balance. "Export PDF" button (creates report job, notifies when ready). Only own statement for M; any member for O, T, S, A.

### 3.14 Announcements (B13) — Phase 7

**AnnouncementListScreen.** `GET /groups/:gid/announcements`. Cards: title, author, date, pinned badge. Newest first, pinned at top. For O, S: FAB to create (title 3–120, body ≤5000).

**AnnouncementDetailScreen.** Full body text with comments below. Comment input at bottom. O, S can hide comments. Suspended members cannot comment.

### 3.15 Meetings (B13) — Phase 7

**MeetingListScreen.** `GET /groups/:gid/meetings`. Cards: title, scheduled date and time (displayed in user's calendar preference), location or online URL, status badge. Filter: upcoming, past. For O, S: FAB to create.

**MeetingDetailScreen.** Header: title, date, time, duration, location/link, status. Sections: agenda, RSVP buttons (yes/no/maybe via `PUT /meetings/:mid/rsvp`), attendance (for O, S after the meeting), minutes (read-only, added by O, S), decisions. Push reminders at 24h and 1h before (D03 B12).

### 3.16 Polls and voting (B14) — Phase 7

**PollListScreen.** `GET /groups/:gid/polls`. Cards: title, kind badge (proposal/poll), status badge, closes_at countdown, vote count / eligible count. Tap to detail.

**PollDetailScreen.** Title, description, dates, quorum and threshold info. Results section (if closed): bar chart of votes, passed/rejected/quorum_not_met badge. If the poll links to a rule change, show the proposed changes.

**VoteScreen.** For active members while the poll is open. Proposals: yes/no/abstain radio buttons. Polls: option radio buttons. "Submit vote" button (`PUT /polls/:pid/vote` with `Idempotency-Key`). Shows current vote if already cast, with change option. Queued offline (§7.2).

### 3.17 Notifications (B12) — Phase 8

**NotificationListScreen.** `GET /notifications` with cursor pagination. Cards: icon by category, title (from template in user's language), time ago, unread dot. Tap marks as read (`POST /notifications/:nid/read`) and deep links to the relevant screen (e.g., a `payment.verified` notification links to the payment detail). "Mark all read" button. Pull-to-refresh.

**NotificationPreferencesScreen.** `GET /me/notification-preferences`, `PATCH /me/notification-preferences`. Toggle switches per category per channel (push, SMS, in-app). Categories: reminders, overdue, payments, receipts, penalties, payouts, draws, rounds, meetings, announcements, polls, approvals, reconciliation, group changes.

### 3.18 Search (B17) — Phase 8

**SearchScreen.** `GET /groups/:gid/search?q=&types=&limit=`. Text input with debounce (300 ms). Type filter chips (members, payments, receipts, announcements, meetings, polls, documents). Results grouped by type, up to 20 per type. Tap to navigate to the relevant detail screen. Supports Amharic and Latin queries. Minimum 2 characters.

### 3.19 Group closure (B21) — Phase 9

Accessed from GroupDetailScreen for O. "Closure check" button calls `GET /groups/:gid/closure-check` and displays the checklist (all rounds closed, all payouts completed, no pending approvals, no unresolved reconciliation, no outstanding arrears, ledger balance zero). Each item shows pass/fail. "Close group" button enabled only when all pass (or with acknowledgment notes for residual items). Triggers approval flow. After completion: group marked `completed`, settlement report generated. "Archive" button on completed groups.

## 4. State management

### 4.1 Architecture

Every feature exposes its data through Riverpod providers. The standard pattern:

```text
Feature/
  data/
    feature_repository.dart      # ApiClient calls, returns model objects
    feature_cache_repository.dart # Drift DAO for offline reads (when applicable)
  domain/
    feature_model.dart           # Immutable freezed model
  presentation/
    feature_screen.dart
    feature_providers.dart       # AsyncNotifierProvider, StateProvider for filters
```

### 4.2 Provider patterns

**Read providers** use `AsyncNotifierProvider` or `FutureProvider.family` for data that depends on parameters (group ID, round ID). They return `AsyncValue<T>` which widgets handle with `.when(data:, loading:, error:)`.

**Mutation providers** expose methods on an `AsyncNotifier` subclass. The method calls the repository, then invalidates the affected read provider to refresh the data. Success shows a toast via `NotificationService`. Failure shows an error snackbar with a message from the `message_key` in the API error.

**Pagination** uses a custom `PaginatedNotifier<T>` that holds `items`, `nextCursor`, `isLoadingMore`, and `hasMore`. The list widget calls `loadMore()` on scroll-to-end.

**Offline-aware providers** (§7) check connectivity first. If offline, read from the Drift cache. If online, fetch from the API, update the cache, and return the fresh data. The `fetched_at` timestamp is stored and displayed as "as of" in the UI.

### 4.3 Cross-cutting providers

| Provider | Purpose |
| --- | --- |
| `authProvider` | Authentication state: token, user profile, isAuthenticated |
| `currentGroupProvider` | Currently selected group ID and membership |
| `connectivityProvider` | Stream of online/offline state from connectivity_plus |
| `syncStatusProvider` | Queued items count, last sync time, sync-in-progress flag |
| `unreadNotificationsProvider` | Badge count for bottom nav |
| `pendingApprovalsProvider` | Badge count for approvals tab |
| `themeProvider` | Light/Dark/System from user preference |
| `localeProvider` | EN/AM from user preference |
| `calendarProvider` | Gregorian/Ethiopian from user preference |

### 4.4 Optimistic updates

Not used for financial mutations (amounts must come from the server). Used only for: marking notifications read, RSVP to meetings, hiding announcement comments.

## 5. API integration

### 5.1 ApiClient

A singleton `ApiClient` wraps Dio with the base URL from environment configuration. All feature repositories receive it through Riverpod.

```text
ApiClient
  ├── dio: Dio (single instance)
  ├── baseUrl: from environment
  ├── get<T>(), post<T>(), patch<T>(), delete<T>()
  └── upload() for multipart
```

### 5.2 Interceptors (in order)

**AuthInterceptor.** Adds `Authorization: Bearer <access_token>` to every request (except public endpoints). On 401 response: attempts token refresh via Supabase SDK. If refresh succeeds, retries the original request with the new token. If refresh fails, clears auth state and redirects to `/login`.

**RequestIdInterceptor.** Generates a UUID `X-Request-ID` header if not present and attaches it to the request for tracing.

**IdempotencyInterceptor.** For POST, PATCH, and DELETE requests to endpoints marked `[idem]` in D03, generates a fresh `Idempotency-Key` UUID and attaches it. For offline-queued items, the `op_id` is used as the key instead.

**LanguageInterceptor.** Adds `Accept-Language` header with the user's current language preference (`en` or `am`).

**ConnectivityInterceptor.** Checks `connectivityProvider` before sending. If offline and the request is a read, throws a `OfflineException` that triggers the cache fallback in the repository. If offline and the request is a whitelisted write, queues it (§7.2). If offline and the request is a non-whitelisted write, shows an error: "This action requires an internet connection."

**ErrorInterceptor.** Maps API error responses to typed `ApiException` objects with `code`, `messageKey`, `message`, and `details`. The `messageKey` is used to look up the localized error message from i18n. If the `details` array contains field-level errors, they are mapped to form field names. Network errors (timeouts, DNS failure) are mapped to a generic offline message. Never displays raw server messages or stack traces.

**RetryInterceptor.** Retries on network errors and 429 (rate limited, respecting `Retry-After`). Maximum 3 retries with exponential backoff (1s, 2s, 4s). Does not retry on 4xx errors other than 429.

### 5.3 Error handling flow

```text
API error → ErrorInterceptor → ApiException(code, messageKey) → Provider catches →
  Widget shows localized message from i18n key "errors.<code>" or fallback from messageKey
```

Validation errors with `details` are mapped back to form fields by matching `details[].field` to the form field name.

## 6. Shared widgets

Built in `lib/core/widgets/` before feature screens. Same names as D01 §5. Features compose them and do not restyle them.

| Widget | Specification |
| --- | --- |
| `AppButton` | Variants: primary, secondary, tertiary, danger. `isLoading` state disables and shows `CircularProgressIndicator`. Minimum touch target 48 dp. |
| `AppTextField` | Label above, helper text, error text below (from form validation or API `details`), required marker, disabled state. Supports `TextInputType` for email, phone, number. |
| `AppSelect` | Dropdown backed by `DropdownButtonFormField`. Label, error, disabled. |
| `AppCheckbox`, `AppSwitch` | With label. Switch for settings toggles, checkbox for multi-select. |
| `MoneyInput` | Decimal keyboard (`TextInputType.numberWithOptions(decimal: true)`), max 2 decimal places, sends a string like `"1250.00"`. Formats with thousand separators on blur. |
| `MoneyText` | Displays amount with the group currency and active locale. English: `ETB 1,250.00`, Amharic: `ብር 1,250.00`. Negative values (debits) in danger color with minus sign. Tabular figures, right-aligned when in a list. Uses `NumberFormat` from `intl`. |
| `DateField` | Calendar-aware (§11). Tap opens a date picker that respects the user's calendar preference (Gregorian or Ethiopian). Value in and out is an ISO `YYYY-MM-DD` string. Display follows the preference. Validates Pagume days in Ethiopian mode. |
| `DateTimeField` | Same as DateField but includes time. Uses the group's time zone for display. |
| `StatusBadge` | Takes a status enum value. Maps to colors using D01 §3.1 mapping (success, warning, danger, neutral, info). Label text from `status.<enum>.<value>` i18n key. Pill shape (radius 999). |
| `StatCard` | Label, value (large text), optional delta with up/down arrow and color. Used on dashboards. Tappable with `onTap`. |
| `PageHeader` | Title text, optional back button (automatic from go_router), optional action slot (e.g., a button or menu). Used at the top of every screen. |
| `EmptyState` | Icon, title, description, optional action button (e.g., "Create your first group"). Used when a list has no items. |
| `ErrorState` | Icon, error message (localized), retry button. Used when a fetch fails. |
| `LoadingSkeleton` | Shimmer placeholders matching the expected layout (card shapes, text lines). Used during initial loads. Not a spinner. |
| `ForbiddenState` | Lock icon, message explaining which role is required. Used when the user's role does not permit access to the screen. |
| `ConfirmDialog` | `showDialog` with title, body naming the object and the consequence, cancel and confirm buttons. Confirm button is danger-colored for destructive actions. Required for financial and destructive actions (D01 §7). |
| `FileUploadField` | Tap to pick from camera or gallery (image_picker). Shows type and size validation errors before upload. Progress indicator during upload. Preview thumbnail after upload. Retry on failure. Max 5 files. |
| `RoleGuard` | Widget wrapper that hides or disables its child based on the current membership role. Never the only protection; the API enforces permissions (D07 §4). |
| `SnackbarMessage` | Success and recoverable error messages via `ScaffoldMessenger`. Blocking errors use inline `ErrorState`. |
| `LanguageSwitcher` | Toggle between EN and AM. Persists to user profile (`PATCH /me`). |
| `CalendarSwitcher` | Toggle between Gregorian and Ethiopian. Persists to user profile. |
| `OfflineBanner` | Persistent banner at top of screen when offline. Shows "You are offline. Some features are unavailable." and a sync status indicator. |
| `PullToRefresh` | `RefreshIndicator` wrapper. On pull, invalidates the current screen's provider. |
| `InfiniteScrollList` | `ListView.builder` with scroll listener that calls `loadMore()` on the paginated provider when near the bottom. Shows a loading indicator at the bottom while fetching. |

## 7. Offline architecture

This section is the authoritative reference for the mobile offline strategy. D03 B20 (Sync for offline) implements the server side; this section defines the client side.

### 7.1 Read cache

The app caches responses for the active group's data in a local SQLite database managed by Drift. Each cached resource type has a Drift table mirroring the key fields needed for display, plus a `fetched_at` timestamp and a `sync_cursor` for incremental sync.

| Resource | D03 endpoint | Cache table | Cached fields |
| --- | --- | --- | --- |
| Group details | `GET /groups/:gid` | `cached_groups` | id, name, status, currency, timezone, contribution_amount, frequency, rounds_total, start_date |
| Group settings | `GET /groups/:gid/settings` | `cached_group_settings` | group_id, all settings fields |
| Members | `GET /groups/:gid/members` | `cached_members` | id, group_id, display_name, member_no, role, status, payout_position |
| Schedule (rounds) | `GET /groups/:gid/schedule` | `cached_rounds` | id, group_id, round_no, status, opens_on, due_on, recipient_membership_id |
| Obligations (own) | `GET /rounds/:rid/obligations` | `cached_obligations` | id, group_id, round_id, membership_id, base_amount, penalty_amount, verified_amount, status, due_on, grace_ends_on |
| Payments (own) | `GET /groups/:gid/payments` (filtered) | `cached_payments` | id, group_id, obligation_id, amount, method, paid_on, status |
| Receipts (own) | via payment detail | `cached_receipts` | id, group_id, payment_id, receipt_no, issued_at |
| Statements (own) | `GET /members/:mid/statement` | `cached_statement_entries` | id, group_id, type, amount, occurred_on, running_balance |
| Announcements | `GET /groups/:gid/announcements` | `cached_announcements` | id, group_id, title, body, author_name, published_at, pinned |
| Meetings | `GET /groups/:gid/meetings` | `cached_meetings` | id, group_id, title, scheduled_at, location, status |
| Polls | `GET /groups/:gid/polls` | `cached_polls` | id, group_id, kind, title, status, closes_at |

When the device is **online**, providers fetch from the API, update the cache, and return the fresh data. When **offline**, providers read from the cache and the UI displays an "as of [fetched_at]" label. Stale data older than 24 hours shows a warning: "Data may be outdated."

The cache stores only the current group's data. When the user switches groups, the previous group's cache is retained but not refreshed until the user switches back.

### 7.2 Write queue

Only these four action types can be queued for offline execution:

| Action type | D03 endpoint | Payload |
| --- | --- | --- |
| `payment_submit` | `POST /obligations/:oid/payments` | obligation_id, amount, method, paid_on, reference, note, evidence_document_ids (files must already be uploaded) |
| `vote_cast` | `PUT /polls/:pid/vote` | poll_id, choice or option_id |
| `meeting_rsvp` | `PUT /meetings/:mid/rsvp` | meeting_id, rsvp (yes/no/maybe) |
| `notifications_read` | `POST /notifications/read-all` | (no payload) |

Each queued item is stored in a Drift table `sync_queue`:

| Column | Type | Purpose |
| --- | --- | --- |
| `id` | integer PK | Auto-increment |
| `op_id` | text unique | UUID generated at queue time; used as the `Idempotency-Key` on replay |
| `action_type` | text | One of the four types above |
| `payload` | text (JSON) | Serialized action payload |
| `group_id` | text | The group context |
| `created_at` | integer (epoch ms) | When the action was queued |
| `status` | text | `queued`, `sending`, `applied`, `duplicate`, `rejected` |
| `error_code` | text nullable | Error code from the server on rejection |
| `attempts` | integer | Number of send attempts |

When the user performs a whitelisted action while offline, the app: creates the queue entry with a generated `op_id`; shows a toast "Saved. Will sync when online."; updates the `syncStatusProvider` to show the pending count.

Evidence files for `payment_submit` must be uploaded while online before the payment can be queued. If the user takes a photo while offline, the photo is stored locally and the payment cannot be queued until the photo is uploaded after connectivity is restored.

### 7.3 Actions never queued offline

These actions always require a live connection and show "This action requires an internet connection" if attempted offline:

- Payment verification, rejection, and reversal (B07)
- Payout preparation, approval, completion, and cancellation (B09)
- Approval decisions (approve and reject) (B11)
- Ledger adjustments, opening balance, and expenses (B10)
- Reconciliation creation and resolution (B10)
- Penalty waiver requests (B08)
- Group lifecycle actions: activate, suspend, resume, close, archive (B03)
- Role changes, member suspension, removal, replacement (B04)
- Settings changes (B03)
- Rule change application (B14)
- Round opening and closing (B06)
- Payout order changes and draws (B05)
- Report generation and export (B16)
- Document upload and deletion (B15)
- Account deletion (B02)

### 7.4 Conflict resolution

When connectivity is restored, the `SyncService` replays queued items through `POST /sync/changes` (D03 B20). The server processes each item independently and returns per-item results:

| Server result | Client action |
| --- | --- |
| `applied` | Mark queue entry `applied`, remove from pending count, show success toast |
| `duplicate` | Mark queue entry `duplicate` (the `op_id` was already processed), remove from pending count, no toast |
| `rejected` | Mark queue entry `rejected` with the `error_code`, show a persistent notification: "Your [action] could not be processed: [localized error]." The item stays visible in a "Sync issues" section accessible from the profile screen |

Rejected items can be retried (re-queued with a new `op_id`) or discarded by the user. The UI presents the error reason and the original action details so the user can understand what happened.

The batch endpoint never fails as a whole. Network errors during sync are retried with backoff (§7.6).

### 7.5 Cache encryption

The Drift database is encrypted using SQLCipher (D02 ADR-007). The encryption key is generated on first launch, stored in the platform secure store (Keychain on iOS, EncryptedSharedPreferences backed by Keystore on Android), and used to open the database on each app start.

On sign-out, the cache and the encryption key are deleted:

1. Close the Drift database.
2. Delete the SQLite file from the app's documents directory.
3. Delete the encryption key from secure storage.
4. Clear the sync queue.
5. Navigate to `/login`.

On account switch (if supported), the same cleanup runs before the new session starts.

### 7.6 Sync triggers and strategy

**On app foreground.** When the app returns from background, check connectivity. If online, run incremental sync: `GET /sync/since?group_id=&cursor=` for the active group, then replay any queued writes.

**On connectivity restored.** The `connectivityProvider` stream emits when the device goes from offline to online. The `SyncService` waits 2 seconds (debounce to avoid rapid toggles), then runs a full sync cycle: replay writes first, then refresh reads.

**Periodic background sync.** On Android, use WorkManager with a 15-minute periodic task (minimum interval). On iOS, use Background Fetch. The task replays queued writes only (no cache refresh, to save bandwidth and battery). This ensures payments queued offline are submitted even if the user does not open the app.

**Manual sync.** A "Sync now" button on the profile screen triggers an immediate full sync cycle.

**Incremental sync.** Read cache refresh uses `GET /sync/since?group_id=&cursor=` where the cursor is an opaque token stored per group. The response includes created, updated, and deleted (tombstone) rows. The cache applies these changes incrementally rather than re-fetching full lists.

**Initial cache population.** When the user first selects a group (or after cache clear), the app fetches all cacheable resources for that group and stores them. Subsequent refreshes are incremental.

## 8. Push notifications

### 8.1 Setup

Firebase Cloud Messaging is initialized at app startup. The FCM token is registered with the backend: `POST /me/devices` with `{platform: "android"|"ios", token: "<fcm_token>", app_version: "<version>"}`. The token is refreshed on each app launch and when FCM reports a token change. On sign-out, the token is deregistered: `DELETE /me/devices/{token}`.

### 8.2 Notification channels (Android)

Android notification channels are created at startup. Each channel corresponds to a notification category and allows the user to control importance at the OS level:

| Channel ID | Name | Importance | Description |
| --- | --- | --- | --- |
| `reminders` | Contribution Reminders | High | Due date reminders |
| `overdue` | Overdue Notices | High | Payment overdue alerts |
| `payments` | Payment Updates | Default | Verification, rejection, receipt |
| `payouts` | Payout Updates | High | Payout announcements and completion |
| `meetings` | Meeting Reminders | Default | Meeting schedule and reminders |
| `announcements` | Announcements | Default | Group announcements |
| `polls` | Polls and Voting | Default | New polls and results |
| `approvals` | Approval Requests | High | Pending approval notifications |
| `general` | General | Low | Other notifications |

### 8.3 Deep linking

Each push notification carries a `data` payload with `type`, `group_id`, and `entity_id`. When the user taps the notification:

| Notification type | Deep link |
| --- | --- |
| `contribution.reminder`, `contribution.overdue` | `/groups/:gid/obligations/:oid` |
| `payment.submitted`, `payment.verified`, `payment.rejected` | `/groups/:gid/payments/:pid` |
| `receipt.issued` | `/groups/:gid/receipts/:rid` |
| `penalty.applied` | `/groups/:gid/penalties` |
| `payout.upcoming`, `payout.completed` | `/groups/:gid/payouts/:pid` |
| `round.opened`, `round.closed` | `/groups/:gid/rounds/:rid` |
| `draw.completed` | `/groups/:gid/draw` |
| `meeting.scheduled`, `meeting.reminder` | `/groups/:gid/meetings/:mid` |
| `announcement.posted` | `/groups/:gid/announcements/:aid` |
| `poll.opened`, `poll.result` | `/groups/:gid/polls/:pid` |
| `approval.requested`, `approval.decided` | `/approvals/:aid` |
| `member.join_request`, `member.approved` | `/groups/:gid/members` |
| `group.rules_changed` | `/groups/:gid/settings` |
| `reconciliation.difference` | `/groups/:gid/reconciliations` |

If the app is not running, the deep link is stored by go_router's initial location logic and navigated to after authentication.

### 8.4 Foreground vs background handling

**Foreground:** The notification is not displayed as a system notification (to avoid duplicating in-app state). Instead, a brief in-app banner slides down from the top with the notification title and a tap action. The `unreadNotificationsProvider` is incremented.

**Background and terminated:** The notification is displayed as a system notification using `flutter_local_notifications` with the appropriate channel. Tap opens the app and navigates to the deep link.

### 8.5 Badge management

The app icon badge count (iOS, supported Android launchers) is set to the unread notification count from `GET /notifications/unread-count`. Updated on each notification received and on each foreground sync.

## 9. Platform-specific concerns

### 9.1 Android

| Topic | Rule |
| --- | --- |
| Minimum SDK | 24 (Android 7.0), matching D02 §2 |
| Target SDK | Latest stable at build time |
| Permissions | `INTERNET`, `CAMERA` (evidence photos), `READ_EXTERNAL_STORAGE` / `READ_MEDIA_IMAGES` (gallery), `POST_NOTIFICATIONS` (Android 13+), `RECEIVE_BOOT_COMPLETED` (WorkManager), `VIBRATE` |
| File provider | `FileProvider` configured for sharing receipt PDFs and evidence photos |
| Notification channels | Created at startup (§8.2); users can customize per-channel importance in system settings |
| Adaptive icon | Provided in all required densities |
| ProGuard/R8 | Rules for Dio, Drift, SQLCipher, Firebase |
| Signing | Release keystore in CI secrets; debug keystore for development |
| App links | `/.well-known/assetlinks.json` configured for invitation deep links |

### 9.2 iOS

| Topic | Rule |
| --- | --- |
| Minimum version | iOS 15 (confirm against Flutter's current minimum per D02 §2) |
| Permissions | Camera (`NSCameraUsageDescription`), Photo Library (`NSPhotoLibraryUsageDescription`), Face ID (`NSFaceIDUsageDescription`), Background Fetch (`UIBackgroundModes: fetch`) |
| APNs | Via FCM; APNs auth key uploaded to Firebase project |
| Background fetch | Configured for periodic sync of queued writes (§7.6) |
| Universal links | `apple-app-site-association` configured for invitation deep links |
| App Transport Security | TLS required (default; no exceptions) |
| Keychain | Used for token storage and cache encryption key (§7.5) |

### 9.3 Biometric authentication

Optional app lock using `local_auth`:

1. After first login, `BiometricSetupScreen` checks `LocalAuthentication.canCheckBiometrics` and `isDeviceSupported`.
2. If available, offers enrollment. On accept, a flag `biometric_enabled` is stored in secure storage.
3. On subsequent app launches (cold start or return from background after 5 minutes), the biometric prompt is shown before the main screen. Fallback to device PIN/pattern/password.
4. If biometric fails 3 times, the user is redirected to the full login screen.
5. Biometric can be disabled in profile settings.

### 9.4 Screenshot protection

On screens that display payment evidence, payout evidence, and receipt PDFs, screenshots and screen recording are blocked:

- **Android:** `FLAG_SECURE` on the Activity window when these screens are active, removed when navigating away.
- **iOS:** Overlay a blank view when the app enters the screenshot/recording state (notification from `UIApplication.userDidTakeScreenshotNotification` cannot prevent the screenshot but can warn; the screen content protection uses `UITextField.isSecureTextEntry` trick on a covering view).

This follows D07 §7 ("screenshots blocked on screens that show payment evidence if the platform allows").

## 10. Performance

| Target | Value | How |
| --- | --- | --- |
| Cold start | Under 3 seconds on a mid-range Android device (D01 §10) | Lazy initialization of non-critical services; deferred provider creation; no synchronous blocking on cache reads at startup |
| Image compression | Under 2 MB per photo (D02 §11) | Compress with `flutter_image_compress` before upload; target 80% JPEG quality; resize to max 2048 px on the longest edge |
| List performance | Smooth 60 fps scrolling | `ListView.builder` for all lists (never `ListView` with all children); `const` constructors on list item widgets; avoid rebuilds with `select` on providers |
| Pagination | Keyset, 25 items default | `InfiniteScrollList` widget triggers `loadMore()` at 80% scroll; no full-list fetches |
| Network | Light payloads | JSON responses are server-paginated; images are loaded on demand with `CachedNetworkImage`; signed URLs fetched only when the user taps "View" |
| Memory | Under 150 MB typical usage | Dispose controllers and streams in widget `dispose()`; use `autoDispose` on Riverpod providers; limit image cache size |
| App size | Under 30 MB download (excluding platform overhead) | Tree-shake unused icons; compress assets; analyze with `--analyze-size` |

## 11. Localization

### 11.1 Source and generation

The single source of translation strings is `packages/i18n/en.json` and `am.json` (D01 §8). A generator script produces Flutter ARB files at `apps/mobile/lib/core/l10n/`. Never edit generated ARB files directly.

### 11.2 Key format

Keys follow `module.screen.element`, for example `contributions.verify.confirmTitle`. ICU message format for plurals (`{count, plural, one {# payment} other {# payments}}`) and parameters (`{memberName}`).

### 11.3 Amharic rendering

- Noto Sans Ethiopic is bundled as an asset and declared in `pubspec.yaml` fonts.
- Font stack: Inter for Latin, Noto Sans Ethiopic for Ethiopic script. Flutter handles fallback automatically when both are registered.
- Line height is increased by 10% when the active language is Amharic (D01 §4). This is applied via a custom `TextTheme` that adjusts `height` based on the current locale.
- Numerals are always Western digits (0–9) in both languages; Ethiopic numerals are never used (D01 §4).

### 11.4 Ethiopian calendar

A calendar converter is implemented (or adopted from a vetted package per D02 ADR-009) and tested against the shared test vectors in `packages/contracts/test-vectors/calendar.json` (D01 §8):

| Ethiopian | Gregorian |
| --- | --- |
| 1 Meskerem 2016 | 2023-09-12 |
| 6 Pagume 2015 | 2023-09-11 |
| 1 Meskerem 2018 | 2025-09-11 |
| 1 Meskerem 2019 | 2026-09-11 |
| 14 Tikimt 2019 | 2026-10-24 |

The `DateField` widget uses this converter to display and accept dates in the user's preferred calendar. The date picker validates Pagume days (5 or 6 based on leap year: `year % 4 == 3`). All dates sent to the API are Gregorian ISO strings.

### 11.5 Currency formatting

`MoneyText` uses the group's currency (default ETB, 2 decimals). English: `ETB 1,250.00`. Amharic: `ብር 1,250.00`. `NumberFormat.currency()` from `intl` with the appropriate locale and symbol.

## 12. Client security

| Topic | Rule |
| --- | --- |
| Token storage | Access and refresh tokens in `flutter_secure_storage` (Keychain on iOS, EncryptedSharedPreferences on Android). Never in SharedPreferences, files, or logs |
| No financial calculations | The app displays server-computed amounts, balances, and statuses. It never adds, subtracts, or compares money values except to format them for display. The `MoneyText` widget receives a string and formats it |
| Re-authentication | Sensitive actions (approve payout, complete payout, adjust ledger, close group, change roles) check the token's `amr` claim for a recent authentication timestamp (within 10 minutes per D07 §7). If stale, the app shows a re-authentication bottom sheet (password entry) before proceeding. The API enforces this with `403 AUTH_REAUTH_REQUIRED` |
| Certificate pinning | Evaluated in Phase 1 (ADR). If enabled, pins the API and Supabase certificates. Disabled in debug builds to allow proxy inspection |
| No sensitive data in logs | Logger redacts tokens, passwords, phone numbers, and payment references. Debug logs are disabled in release builds |
| App integrity | Jailbreak and root detection considered (not enforced in v1; logged for monitoring) |
| Secure clipboard | Payment references and invitation codes copied to clipboard are cleared after 60 seconds on platforms that support it |
| Content protection | Screenshot blocking on evidence screens (§9.4) |
| Inactivity timeout | After 30 minutes of inactivity on financial screens, the app shows the biometric/password re-authentication prompt before resuming (D07 §7) |

## 13. Cross-reference checklist

- Every D03 endpoint that the mobile app uses appears in a screen specification above (§3). Endpoints used only by the web app (platform admin B22, full ledger detail for M, report generation for officers) are not in the mobile app and are documented as web-only in D04.
- Every action marked **[idem]** in D03 sends an `Idempotency-Key` through the `IdempotencyInterceptor` (§5.2).
- Every error `code` the app handles is listed in D03 §2 and mapped to an i18n key by the `ErrorInterceptor` (§5.2).
- Role-based UI visibility (RoleGuard) matches the permission matrix in D07 §3. The matrix is the authority; if this document differs, D07 wins.
- Offline-queued action types (§7.2) match the whitelisted types in D03 B20.
- Notification deep link types (§8.3) cover every event in D03 B12's event catalog.
- Design tokens, status badge mapping, component names, and i18n key format follow D01 §3, §3.1, §5, and §8 respectively.
- The Ethiopian calendar converter passes the test vectors in D01 §8.
- Push notification channels (§8.2) align with the notification categories in D03 B12 and the preference toggles in D03 B02.
