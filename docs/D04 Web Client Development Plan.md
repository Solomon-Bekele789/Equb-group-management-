# D04 Web (React) Client Development Plan

Oct 24, 2026 · @solomon

This plan defines every page, route, component, form, and data flow in the React web application. It is the frontend equivalent of D03: where D03 specifies what the API does, this document specifies what the user sees and does. Screen designs reference the shared components in D01 §5, the responsive rules in D01 §6, and the UX standards in D01 §7. The technology choices follow D02 §6 (web stack). Permissions match D07 §3; when this document and the matrix disagree, D07 wins.

## 1. Conventions

### 1.1 Technology rules

- TypeScript strict mode, no `any`. ESLint and Prettier enforced in CI.
- Server state: TanStack Query. No global store for data that comes from the API.
- Forms: React Hook Form with Zod schemas. One schema per form, co-located with the form component.
- Routing: React Router with route-level role guards. Lazy-loaded route modules per feature.
- Styling: Tailwind CSS driven by design tokens (D01 §3). No raw hex values in components.
- API calls: only through the generated typed client in `src/api/`. No raw `fetch` or `axios` in feature code.
- Internationalization: react-i18next with ICU message format. Keys follow `module.screen.element` (D01 §8).

### 1.2 File structure

```
apps/web/src/
  api/              # Generated typed client, interceptors, error mapper
  app/              # App shell, router, providers, layouts
  components/       # Shared UI components (D01 §5 implementations)
  features/
    <module>/
      api/          # Query keys, query hooks, mutation hooks
      components/   # Module-specific components
      pages/        # Route-level page components
      schemas/      # Zod validation schemas
      hooks/        # Module-specific hooks
  hooks/            # App-wide hooks (useAuth, useGroup, useRole)
  utils/            # Money, date, calendar, formatting
  i18n/             # Configuration; translation files in packages/i18n/
```

### 1.3 Naming

- Page components: `<Entity><Action>Page` (for example `PaymentListPage`, `GroupCreatePage`).
- Query keys: arrays starting with the resource noun, then scope, then filters.
- Mutation hooks: `use<Action><Entity>` (for example `useVerifyPayment`).
- Zod schemas: `<entity><Action>Schema` (for example `groupCreateSchema`).

## 2. Route map

All routes are under the authenticated shell layout unless marked public. Group-scoped routes are nested under `/groups/:groupId`. The platform admin console is a separate SPA entry point at `/admin`.

| Path | Page component | Module | Roles | Phase |
| --- | --- | --- | --- | --- |
| `/login` | LoginPage | B02 | public | 1 |
| `/register` | RegisterPage | B02 | public | 1 |
| `/forgot-password` | ForgotPasswordPage | B02 | public | 1 |
| `/reset-password` | ResetPasswordPage | B02 | public | 1 |
| `/verify-phone` | PhoneVerificationPage | B02 | authenticated | 1 |
| `/profile` | ProfilePage | B02 | authenticated | 1 |
| `/profile/devices` | DevicesPage | B02 | authenticated | 1 |
| `/profile/notification-preferences` | NotificationPreferencesPage | B02 | authenticated | 8 |
| `/profile/export` | DataExportPage | B02 | authenticated | 1 |
| `/groups` | GroupListPage | B03 | authenticated | 2 |
| `/groups/create` | GroupCreatePage | B03 | authenticated | 2 |
| `/groups/:groupId` | GroupShell (layout) | B03 | member | 2 |
| `/groups/:groupId/dashboard` | DashboardPage | B18 | O,T,S,M,A | 3 |
| `/groups/:groupId/settings` | GroupSettingsPage | B03 | O (edit), all (read) | 2 |
| `/groups/:groupId/settings/approval-policies` | ApprovalPoliciesPage | B03 | O | 2 |
| `/groups/:groupId/members` | MemberListPage | B04 | O,T,S,M,A | 2 |
| `/groups/:groupId/members/:memberId` | MemberDetailPage | B04 | O,T,S,M,A | 2 |
| `/groups/:groupId/members/register` | MemberRegisterPage | B04 | O,S | 2 |
| `/groups/:groupId/invitations` | InvitationListPage | B04 | O,S | 2 |
| `/groups/:groupId/join-requests` | JoinRequestListPage | B04 | O,S | 2 |
| `/join/:code` | JoinPreviewPage | B04 | authenticated | 2 |
| `/groups/:groupId/payout-order` | PayoutOrderPage | B05 | O (edit), all (read) | 3 |
| `/groups/:groupId/draw` | DrawPage | B05 | O | 3 |
| `/groups/:groupId/rounds` | RoundListPage | B06 | O,T,S,M,A | 3 |
| `/groups/:groupId/rounds/:roundId` | RoundDetailPage | B06 | O,T,S,M,A | 3 |
| `/groups/:groupId/schedule` | SchedulePage | B06 | O,T,S,M,A | 3 |
| `/groups/:groupId/payments` | PaymentListPage | B07 | O,T,S,A (full), M (own) | 4 |
| `/groups/:groupId/payments/:paymentId` | PaymentDetailPage | B07 | O,T,S,A (full), M (own) | 4 |
| `/groups/:groupId/receipts/:receiptId` | ReceiptViewPage | B07 | O,T,S,M,A | 4 |
| `/groups/:groupId/documents` | DocumentListPage | B15 | O,T,S,M,A | 4 |
| `/groups/:groupId/penalties` | PenaltyListPage | B08 | O,T,S,A (all), M (own) | 5 |
| `/groups/:groupId/approvals` | ApprovalListPage | B11 | per policy | 5 |
| `/groups/:groupId/approvals/:requestId` | ApprovalDetailPage | B11 | per policy | 5 |
| `/groups/:groupId/payouts` | PayoutListPage | B09 | O,T,S,M,A | 5 |
| `/groups/:groupId/payouts/:payoutId` | PayoutDetailPage | B09 | O,T,S,M,A | 5 |
| `/groups/:groupId/ledger` | LedgerPage | B10 | O,T,S,A (full), M (totals) | 4 |
| `/groups/:groupId/cashbook` | CashbookPage | B10 | O,T,S,A (full), M (totals) | 4 |
| `/groups/:groupId/expenses` | ExpenseListPage | B10 | O,T,S,A | 6 |
| `/groups/:groupId/expenses/create` | ExpenseCreatePage | B10 | O,T | 6 |
| `/groups/:groupId/reconciliations` | ReconciliationListPage | B10 | O,T,S,A | 6 |
| `/groups/:groupId/reconciliations/create` | ReconciliationCreatePage | B10 | O,T | 6 |
| `/groups/:groupId/reconciliations/:id` | ReconciliationDetailPage | B10 | O,T,S,A | 6 |
| `/groups/:groupId/reports` | ReportIndexPage | B16 | O,T,S,A | 6 |
| `/groups/:groupId/reports/collection` | CollectionReportPage | B16 | O,T,S,A (full), M (status only) | 6 |
| `/groups/:groupId/reports/outstanding` | OutstandingReportPage | B16 | O,T,S,A | 6 |
| `/groups/:groupId/reports/payouts` | PayoutReportPage | B16 | O,T,S,A | 6 |
| `/groups/:groupId/reports/cashbook` | CashbookReportPage | B16 | O,T,S,A | 6 |
| `/groups/:groupId/reports/punctuality` | PunctualityReportPage | B16 | O,T,S,A | 6 |
| `/groups/:groupId/reports/round/:roundNo` | RoundReportPage | B16 | O,T,S,A | 6 |
| `/groups/:groupId/reports/settlement` | SettlementReportPage | B16 | O,T,S,A | 6 |
| `/groups/:groupId/members/:memberId/statement` | MemberStatementPage | B16 | O,T,S,A (any), M (own) | 6 |
| `/groups/:groupId/announcements` | AnnouncementListPage | B13 | O,T,S,M,A | 7 |
| `/groups/:groupId/announcements/create` | AnnouncementCreatePage | B13 | O,S | 7 |
| `/groups/:groupId/announcements/:id` | AnnouncementDetailPage | B13 | O,T,S,M,A | 7 |
| `/groups/:groupId/meetings` | MeetingListPage | B13 | O,T,S,M,A | 7 |
| `/groups/:groupId/meetings/create` | MeetingCreatePage | B13 | O,S | 7 |
| `/groups/:groupId/meetings/:meetingId` | MeetingDetailPage | B13 | O,T,S,M,A | 7 |
| `/groups/:groupId/polls` | PollListPage | B14 | O,T,S,M,A | 7 |
| `/groups/:groupId/polls/create` | PollCreatePage | B14 | O,S (polls), O,S,T (proposals) | 7 |
| `/groups/:groupId/polls/:pollId` | PollDetailPage | B14 | O,T,S,M,A | 7 |
| `/groups/:groupId/rule-changes` | RuleChangeListPage | B14 | O,T,S,M,A | 7 |
| `/groups/:groupId/rule-changes/create` | RuleChangeCreatePage | B14 | O | 7 |
| `/groups/:groupId/notifications` | NotificationListPage | B12 | all | 8 |
| `/groups/:groupId/search` | SearchPage | B17 | O,T,S,M,A | 8 |
| `/groups/:groupId/audit-logs` | AuditLogPage | B19 | O,A | 2 |
| `/groups/:groupId/closure` | ClosurePage | B21 | O | 9 |
| `/approvals` | GlobalApprovalListPage | B11 | authenticated | 5 |
| `/notifications` | GlobalNotificationListPage | B12 | authenticated | 8 |
| **Platform admin SPA** | | | | |
| `/admin/login` | AdminLoginPage | B22 | public | 9 |
| `/admin/dashboard` | AdminDashboardPage | B22 | P (MFA) | 9 |
| `/admin/users` | AdminUserListPage | B22 | P (MFA) | 9 |
| `/admin/users/:userId` | AdminUserDetailPage | B22 | P (MFA) | 9 |
| `/admin/groups` | AdminGroupListPage | B22 | P (MFA) | 9 |
| `/admin/feature-flags` | AdminFeatureFlagsPage | B22 | P (MFA) | 9 |
| `/admin/app-config` | AdminAppConfigPage | B22 | P (MFA) | 9 |

## 3. Module screens

### B01 Platform core (Phase 1)

No user-facing pages. Platform core provides infrastructure consumed by every other module:

- **Error boundary** wrapping the router; catches unhandled errors, shows ErrorState, reports to Sentry with `request_id`.
- **Health check** page at `/health` (development only) that calls `GET /health` and `GET /ready`.
- **App config** fetched on startup via `GET /app-config`; checked against the running web version to prompt the user to reload when `min_mobile_version` logic is extended to web builds.

### B02 Auth and users (Phase 1)

**LoginPage** (`/login`). Public. Email and password form. Fields: `email` (required, email format), `password` (required, min 10). Calls Supabase Auth `signInWithPassword`. On success, redirects to `/groups` or the originally requested route. On failure, shows inline error from `message_key`. Rate-limit feedback shown on 429. Link to register and forgot-password.

**RegisterPage** (`/register`). Public. Fields: `email` (required, unique), `password` (min 10, not in common list — validated server-side), `display_name` (2–80 chars), `phone` (E.164, optional), `language` (select: en, am). Calls Supabase Auth `signUp`, then the first authenticated request provisions the `users` row (B02 logic). Success redirects to email confirmation notice.

**ForgotPasswordPage** (`/forgot-password`). Public. Field: `email`. Calls Supabase Auth `resetPasswordForEmail`. Always shows a success message regardless of whether the email exists (anti-enumeration, D07 §5).

**ResetPasswordPage** (`/reset-password`). Public, token from URL. Fields: `password`, `confirm_password` (must match). Calls Supabase Auth `updateUser`. Redirects to login.

**PhoneVerificationPage** (`/verify-phone`). Authenticated. Shows current phone, input for one-time code. Calls Supabase Auth phone verification flow. On success, `phone_verified` becomes true.

**ProfilePage** (`/profile`). Authenticated. Displays user info from `GET /me`. Editable form: `display_name`, `phone`, `language` (en/am), `calendar` (gregorian/ethiopian). Avatar upload calls `POST /me/avatar` (B15). `PATCH /me` on save. Section showing group memberships from `GET /me/groups` with role badges. Links to devices, notification preferences, data export. Delete account button with ConfirmDialog; blocked if sole owner of active group (`RULE_VIOLATION` mapped to an explanation). Sign-out-everywhere button.

**DevicesPage** (`/profile/devices`). List of registered devices from the profile data. Each row shows platform, app version, last seen. Delete button calls `DELETE /me/devices/{token}`.

**NotificationPreferencesPage** (`/profile/notification-preferences`). Grid of notification categories with toggle switches for push, sms, in_app. Data from `GET /me/notification-preferences`, updates via `PATCH /me/notification-preferences`. SMS toggles disabled when the user has no verified phone or the group has `sms_enabled` false.

**DataExportPage** (`/profile/export`). Button to trigger `GET /me/export` (JSON download). Explanation of what is included.

### B03 Groups and settings (Phase 2)

**GroupListPage** (`/groups`). Displays groups the user belongs to from `GET /me/groups`. Each card shows group name, status badge, role badge, contribution amount (MoneyText), frequency, member count. "Create group" button. Clicking a card navigates to `/groups/:groupId/dashboard`.

**GroupCreatePage** (`/groups/create`). Multi-step form (wizard). Step 1: name (3–80), description (≤500), currency (ISO 4217 select, default ETB), timezone (IANA select, default Africa/Addis_Ababa). Step 2: contribution_amount (MoneyInput, 1–10,000,000), frequency (select: weekly, biweekly, monthly, custom_days), interval_days (number, shown only for custom_days, 1–365), schedule_calendar (gregorian/ethiopian), rounds_total (2–500), start_date (DateField), due_offset_days (0–30), grace_days (0–14), payout_method (fixed_rotation/random_draw). Step 3: review all fields. Submit calls `POST /groups` **[idem]**. Zod schema validates all field constraints matching D03 B03 and D06 §4. Success navigates to the new group's settings page.

**GroupSettingsPage** (`/groups/:groupId/settings`). Data from `GET /groups/{id}` and `GET /groups/{id}/settings`. Two panels: group info (left) and settings (right). Group info shows all fields; editable by O only while `draft` status. Settings panel shows penalty configuration, payment rules, payout deduction, reconciliation requirement, reminder days, voting and quorum rules, SMS toggle, member join requests toggle. Editable by O while `draft`; after activation, changes require a rule change (B14) and a banner explains this. Lifecycle action buttons at the top, visible by role: Activate (O, draft), Suspend (O, active), Resume (O, suspended), Archive (O, completed). Activate calls `POST /groups/{id}/activate` **[idem]** and shows precondition failures from `details` if `RULE_VIOLATION`. Each action uses ConfirmDialog with a summary.

**ApprovalPoliciesPage** (`/groups/:groupId/settings/approval-policies`). Data from `GET /groups/{id}/approval-policies`. Table of all `approval_action` values with `required_count` (1–5 number input) and `approver_roles` (multi-select checkboxes). Editable by O in draft or through rule change. Save calls `PUT /groups/{id}/approval-policies`.

### B04 Memberships, invitations, join requests (Phase 2)

**MemberListPage** (`/groups/:groupId/members`). Data from `GET /groups/{id}/members`. Filters: status (all, active, pending, suspended), role, search (`q`). DataTable columns: member_no, display_name, role (badge), status (StatusBadge), payout_position, joined_at. Phone column visible only to O, T, S, A. Row click navigates to member detail. Actions: "Register member" button (O, S), "Manage invitations" link (O, S).

**MemberDetailPage** (`/groups/:groupId/members/:memberId`). Data from `GET /members/{id}`. Tabs: (1) Profile — display_name, phone (role-gated), role, status, payout_position, joined_at; editable name and phone for O, S; role change select for O only with minimum-owner protection. (2) Financial summary — data from `GET /members/{id}/financial-summary`: contribution history table, missed payments, outstanding balance (MoneyText), payout turn. Visible to own member and O, T, S, A. Action buttons: Suspend (O), Reinstate (O, when suspended), Remove (O, ConfirmDialog with arrears acknowledgment option, calls `POST /members/{id}/remove` **[idem]**), Replace (O, ConfirmDialog with transfer_arrears toggle, calls `POST /members/{id}/replace` **[idem]**).

**MemberRegisterPage** (`/groups/:groupId/members/register`). Form: display_name (2–80), phone (E.164, optional). Calls `POST /groups/{id}/members` **[idem]**. Shows `MEMBER_LIMIT_REACHED` error if at capacity.

**InvitationListPage** (`/groups/:groupId/invitations`). Data from `GET /groups/{id}/invitations`. Table: code (masked, copy button), role_on_join, expires_at, use_count/max_uses, status (active/expired/revoked). "Create invitation" form inline: role_on_join (select), max_uses (1–500), expiry (date picker, max 30 days). Revoke button calls `DELETE /invitations/{id}`.

**JoinRequestListPage** (`/groups/:groupId/join-requests`). Data from `GET /groups/{id}/join-requests`. Table: user display_name, message, created_at, status. Approve and Reject buttons per row; approve calls `POST /join-requests/{id}/approve` **[idem]**, reject calls `POST /join-requests/{id}/reject`.

**JoinPreviewPage** (`/join/:code`). Data from `GET /invitations/{code}`. Shows group name and member count. "Join" button calls `POST /invitations/{code}/join` **[idem]**. Handles `INVITATION_INVALID` (expired, revoked, used up) and `MEMBER_LIMIT_REACHED`.

### B05 Payout order and draws (Phase 3)

**PayoutOrderPage** (`/groups/:groupId/payout-order`). Data from `GET /groups/{id}/payout-order`. Table: position (1..N), member display_name, payout_position. In draft: O can drag-and-drop to reorder (fixed rotation) and save via `PUT /groups/{id}/payout-order` **[idem]**. Validation: every active member exactly once. After activation: read-only. Shows the draw result hash if the method is `random_draw`.

**DrawPage** (`/groups/:groupId/draw`). Available only for `random_draw` groups in `draft`. Button "Execute draw" with ConfirmDialog explaining that the draw runs once and positions are final. Calls `POST /groups/{id}/draw` **[idem]**. On success, displays the result list and SHA-256 hash. Shows `DRAW_ALREADY_DONE` if already executed.

### B06 Rounds and obligations (Phase 3)

**RoundListPage** (`/groups/:groupId/rounds`). Data from `GET /groups/{id}/rounds`. DataTable columns: round_no, status (StatusBadge), opens_on, due_on, recipient (display_name), total collected (MoneyText), total expected (MoneyText), collection percentage (progress bar). Filters: status (scheduled, open, closed). Row click navigates to round detail. Actions: "Open next round" button (O, T, for the next scheduled round, calls `POST /rounds/{id}/open` **[idem]**).

**RoundDetailPage** (`/groups/:groupId/rounds/:roundId`). Data from `GET /rounds/{id}`. Header: round_no, status, dates, recipient, rules_snapshot summary. Tabs: (1) Obligations — data from `GET /rounds/{id}/obligations`, table of membership display_name, base_amount, penalty_amount, verified_amount, payment_state (StatusBadge, derived from the API response), due_on. Filter by state. Member row click navigates to member detail. (2) Payout — shows payout preview or current payout (B09). (3) Summary — totals and collection percentage. Action buttons: Close round (O, T, calls `POST /rounds/{id}/close` **[idem]**, shows checklist failures from `CLOSURE_BLOCKED` or `RECONCILIATION_UNRESOLVED`), Edit dates (O, only while scheduled, calls `PATCH /rounds/{id}`).

**SchedulePage** (`/groups/:groupId/schedule`). Data from `GET /groups/{id}/schedule`. Timeline or table view: round_no, recipient, opens_on, due_on, payout_status. Dates displayed in the user's calendar preference. Useful for members to see when their turn is.

### B07 Payments and receipts (Phase 4)

**PaymentListPage** (`/groups/:groupId/payments`). Data from `GET /groups/{id}/payments`. Filters: status (submitted, verified, rejected, reversed), round_id, member_id, method, date range (from, to). DataTable columns: date (paid_on), member, amount (MoneyText), method, status (StatusBadge), round_no. Members see own payments only with full detail; other members' payments show status and amount only. Officers and auditors see all. Row click navigates to payment detail. "Record payment" button (O, T) opens a dialog selecting the member and obligation first.

**PaymentDetailPage** (`/groups/:groupId/payments/:paymentId`). Data from `GET /payments/{id}`. Header: amount, method, paid_on, status, reference (visible to O, T, S, A only), note. Sections: (1) Evidence documents — linked documents with download buttons (signed URL from `GET /documents/{id}/url`). Upload button to link more evidence (`POST /payments/{id}/documents`, max 5). (2) Allocation — principal_amount and penalty_amount (visible after verification). (3) Receipt — link to receipt PDF (`GET /receipts/{id}/pdf`) when verified. Action buttons (role-gated): Verify (O, T, not submitter, not payer's user — enforced by API returning `SELF_APPROVAL_NOT_ALLOWED`; ConfirmDialog showing amount, member, allocation preview), Reject (O, T, requires reason textarea min 5 chars), Reverse (O, T, ConfirmDialog, calls `POST /payments/{id}/reverse` **[idem]** which creates an approval request), Withdraw (submitter only, while submitted), Edit (submitter only, while submitted, calls `PATCH /payments/{id}`).

**Payment submission flow** (inline on RoundDetailPage obligations tab or standalone). For a member submitting their own payment: select the obligation, form fields: `amount` (MoneyInput, greater than 0, not more than outstanding; if `allow_partial_payments` false, must equal outstanding), `method` (select: cash, bank_transfer, mobile_money), `paid_on` (DateField, not future, not before start_date), `reference` (required for bank_transfer and mobile_money, 3–64 chars, alphanumeric plus `-_/`), `note` (optional, ≤500). File upload for evidence. Calls `POST /obligations/{id}/payments` **[idem]**. For officers recording for another member: same form plus member selection.

**ReceiptViewPage** (`/groups/:groupId/receipts/:receiptId`). Displays receipt details: receipt_no, group name, member, amount, date, method. Download PDF button (`GET /receipts/{id}/pdf`). Print button.

### B15 Documents and files (Phase 4)

**DocumentListPage** (`/groups/:groupId/documents`). Data from `GET /groups/{id}/documents`. Filters: kind (payment_evidence, payout_evidence, expense_evidence, meeting_minutes, group_agreement, receipt_pdf, report, avatar). Table: original_name, kind, size, uploaded_by, created_at. Download button per row (calls `GET /documents/{id}/url`, opens signed URL). Delete button (uploader or O, not if linked to verified payment or completed payout — shows `DOCUMENT_LOCKED`). Upload button: `POST /groups/{id}/documents` (multipart, max 10 MB, JPEG/PNG/WebP/PDF).

### B10 Ledger, expenses, reconciliation, adjustments (Phase 4 ledger reads, Phase 6 rest)

**LedgerPage** (`/groups/:groupId/ledger`). Data from `GET /groups/{id}/ledger`. Filters: type (all ledger_type values), method, round_id, member_id, date range, search (q). DataTable columns: entry_no, date (occurred_on), type (badge), direction (in/out with color), amount (MoneyText, green for in, red for out), method, member, round, memo. Keyset pagination with cursor. Members see totals only (the page shows a restricted view with group balance and cashbook summary). Officers and auditors see full detail.

**CashbookPage** (`/groups/:groupId/cashbook`). Data from `GET /groups/{id}/cashbook?from=&to=`. Date range selector. Summary cards: opening balance, money in (by type), money out (by type), closing balance. Breakdown table by type and method. Accessible to O, T, S, A fully; M sees totals.

**ExpenseListPage** (`/groups/:groupId/expenses`, Phase 6). Data from `GET /groups/{id}/expenses`. Table: title, category, amount, incurred_on, payee, method, status (StatusBadge). Filter by status. Row click opens detail view. Cancel button for pending expenses (calls `POST /expenses/{id}/cancel`).

**ExpenseCreatePage** (`/groups/:groupId/expenses/create`, Phase 6). Form: title (required, 3–120), category (text), amount (MoneyInput, greater than 0), incurred_on (DateField), payee (text), method (select). Evidence upload required above configurable threshold (default 1,000). Calls `POST /groups/{id}/expenses` **[idem]**. Creates an approval request (B11).

**ReconciliationListPage** (`/groups/:groupId/reconciliations`, Phase 6). Data from `GET /groups/{id}/reconciliations`. Table: as_of, ledger_balance, counted_total, difference (highlighted red if nonzero), status (StatusBadge). Row click opens detail.

**ReconciliationCreatePage** (`/groups/:groupId/reconciliations/create`, Phase 6). Form: as_of (DateField, not future, not before first ledger entry), then a row per payment_method with counted_amount (MoneyInput, non-negative). The page shows the current ledger amounts per method as read-only reference. Submit calls `POST /groups/{id}/reconciliations` **[idem]**. Shows computed difference and status.

**ReconciliationDetailPage** (`/groups/:groupId/reconciliations/:id`, Phase 6). Data from `GET /reconciliations/{id}`. Shows all lines (method, ledger_amount, counted_amount), total difference, status. If `unresolved`: "Resolve" button with options: propose adjustment (navigates to adjustment form with pre-filled amounts) or accept with note (calls `POST /reconciliations/{id}/resolve` **[idem]** through approval).

**Adjustment flow** (from ledger page or reconciliation detail). Form: direction (in/out), amount (MoneyInput), method (select), reason (textarea, min 10 chars), optional reverses_entry_id (select from recent entries for reversals). Calls `POST /groups/{id}/ledger/adjustments` **[idem]**. Creates an approval request.

**Opening balance** (one-time, from ledger page). Shown as a banner when no ledger entries exist. Form: amount, method. Calls `POST /groups/{id}/ledger/opening-balance` **[idem]**. O only.

### B11 Approvals (Phase 5)

**GlobalApprovalListPage** (`/approvals`). Data from `GET /approvals` (pending requests across all groups for the caller). Table: group name, action (badge), subject summary, requested_by, created_at, expires_at. Row click navigates to the group-scoped approval detail.

**ApprovalListPage** (`/groups/:groupId/approvals`). Data from `GET /groups/{id}/approvals`. Filters: status, action. Table: action, subject summary, requested_by, status, required_count, decisions made, expires_at. Row click opens detail.

**ApprovalDetailPage** (`/groups/:groupId/approvals/:requestId`). Data from `GET /approvals/{id}`. Shows: action type, subject link (navigates to the relevant entity), payload summary rendered as key-value pairs, requester, status, required_count, expiry. Decision history: list of decisions with decider, decision (approve/reject), comment, timestamp. Action buttons (for eligible deciders only, not the requester): Approve (ConfirmDialog), Reject (requires comment textarea, min 5 chars). Calls `POST /approvals/{id}/decide` **[idem]**. Cancel button for requester (calls `POST /approvals/{id}/cancel`).

### B08 Penalties (Phase 5)

**PenaltyListPage** (`/groups/:groupId/penalties`). Data from `GET /groups/{id}/penalties`. Filters: status (applied, waived), round_id, member_id. Table: member, round, period_key, type (fixed/percentage), amount (MoneyText), status (StatusBadge). Members see only own penalties. "Waive" button per row (T, O, applied status only): dialog with reason textarea (min 10 chars), calls `POST /penalties/{id}/waive` **[idem]**. Shows `PENALTY_ALREADY_PAID` if the penalty has been collected. Per-obligation penalties are also visible inline on the RoundDetailPage obligation rows and the MemberDetailPage financial summary.

### B09 Payouts (Phase 5)

**PayoutListPage** (`/groups/:groupId/payouts`). Data from `GET /groups/{id}/payouts`. Filters: status, member_id. Table: round_no, recipient, gross_amount, deduction_amount, net_amount (all MoneyText), status (StatusBadge), paid_on. Row click opens detail.

**PayoutDetailPage** (`/groups/:groupId/payouts/:payoutId`). Data from `GET /payouts/{id}`. Header: recipient, round, status, amounts (gross, deduction, net). Detail sections: (1) Preview/amounts — from `GET /rounds/{id}/payout` when pending, showing calculation breakdown. (2) Evidence — linked documents (O, T, S, A). (3) Timeline — prepared_by, approval request link, approved_at, completed_by, completed_at, paid_on, method, reference. Action buttons: Prepare (T, O, on the round detail page, calls `POST /rounds/{id}/payout` **[idem]**; ConfirmDialog showing gross, deduction, net; checks `PAYOUT_ALREADY_EXISTS`, `RECIPIENT_NOT_ELIGIBLE`, `COLLECTION_INCOMPLETE`, `INSUFFICIENT_FUNDS`). Complete (T, O after approval, form: paid_on DateField not future, method select, reference required for bank/mobile, evidence upload required, calls `POST /payouts/{id}/complete` **[idem]**; ConfirmDialog showing final amounts). Cancel (T, O, before completion, reason required, calls `POST /payouts/{id}/cancel` **[idem]**).

### B16 Reports and exports (Phase 6)

**ReportIndexPage** (`/groups/:groupId/reports`). Grid of report type cards: Collection, Outstanding, Payouts, Cashbook, Punctuality, Round, Settlement. Each card links to the specific report page. Member statement has its own entry linking to the member's statement.

**CollectionReportPage**. Data from `GET /groups/{id}/reports/collection?round_id=`. Round selector. Table of members with obligation amount, paid amount, payment_state, paid_on. Members see status and amounts for all members (transparency) but not references or evidence. Format switcher: JSON (default table view), PDF, XLSX (calls with `format` query param). Large exports show async job tracking.

**OutstandingReportPage**. Data from `GET /groups/{id}/reports/outstanding`. Table: member, round, outstanding amount, days overdue, penalty amount. Export buttons.

**PayoutReportPage**. Data from `GET /groups/{id}/reports/payouts`. Table: round, recipient, gross, deduction, net, status, paid_on. Export buttons.

**CashbookReportPage**. Data from `GET /groups/{id}/reports/cashbook?from=&to=`. Date range picker. Opening balance, money in, money out, closing balance by type and method. Export buttons.

**PunctualityReportPage**. Data from `GET /groups/{id}/reports/punctuality`. Table: member, on-time percentage, late count, overdue count. Visualization: bar chart.

**RoundReportPage**. Data from `GET /groups/{id}/reports/round/{round_no}`. Round number input. Full round summary: obligations, payments, payout, reconciliation. Export buttons.

**SettlementReportPage**. Data from `GET /groups/{id}/reports/settlement`. Full group lifecycle summary. Only available for completed or archived groups. Export buttons.

**MemberStatementPage**. Data from `GET /members/{id}/statement?from=&to=`. Date range picker. Running balance table: date, description, in, out, balance. Members can view their own; officers can view any member. Export buttons.

**Report job tracking**. When a report returns 202 (async), the page polls `GET /report-jobs/{id}` and shows a progress indicator. On completion, provides a download link to the generated document.

### B13 Announcements and meetings (Phase 7)

**AnnouncementListPage**. Data from `GET /groups/{id}/announcements`. List of announcement cards: title, author, published_at, pinned badge. Pinned announcements shown first. "Create" button for O, S.

**AnnouncementCreatePage**. Form: title (3–120), body (≤5,000, rich text or markdown), pinned (toggle), notify (toggle, default true). Calls `POST /groups/{id}/announcements`.

**AnnouncementDetailPage**. Shows title, body, author, date. Comments section: data from `GET /announcements/{id}/comments`. Comment form (active members). Each comment shows author and timestamp. Hide button on comments for O, S (calls `POST /announcement-comments/{id}/hide`). Hidden comments show "[hidden]" to members. Edit and soft-delete for O, S on the announcement itself.

**MeetingListPage**. Data from `GET /groups/{id}/meetings`. Table: title, scheduled_at, status (StatusBadge), duration, location/online_url. Filter by status. "Create" button for O, S.

**MeetingCreatePage**. Form: title (3–120), agenda (textarea), scheduled_at (DateTimeField, must be future), duration_min (number), location (text), online_url (URL). Calls `POST /groups/{id}/meetings`.

**MeetingDetailPage**. Data from `GET /meetings/{id}`. Header: title, date, status, location/link. Sections: (1) Agenda. (2) RSVP — current user's RSVP (yes/no/maybe buttons, calls `PUT /meetings/{id}/rsvp`), RSVP summary counts. (3) Attendance — visible after scheduled_at, table of members with status (present/absent/excused), editable by O, S (calls `PUT /meetings/{id}/attendance`). (4) Minutes — textarea (≤20,000), editable by O, S (calls `PUT /meetings/{id}/minutes`, uses `version` for concurrency). (5) Decisions — list and "Add decision" form (text, optional poll link, calls `POST /meetings/{id}/decisions`). Cancel button (O, S).

### B14 Polls, votes, rule changes (Phase 7)

**PollListPage**. Data from `GET /groups/{id}/polls`. Table: title, kind (proposal/poll badge), status, closes_at, vote count, result. Filter by status.

**PollCreatePage**. Form: kind (select: proposal, poll), title (3–120), description (textarea). For poll: 2–10 options (dynamic field list). For proposal: rule_change payload builder (select changeable setting from D03 B14's allowed list, enter new value). closes_at (DateTimeField, 1 hour to 30 days). Calls `POST /groups/{id}/polls`.

**PollDetailPage**. Data from `GET /polls/{id}`. Shows title, description, status, closes_at, quorum_percent, threshold_percent, eligible_count, current vote count. Vote section: for polls, radio buttons per option; for proposals, yes/no/abstain radio. Vote button calls `PUT /polls/{id}/vote` **[idem]**. Vote can be changed until closed. Result section (after close): shows result, reason (quorum_not_met, threshold_not_met, or passed), vote breakdown. Cancel button (O, S, while open).

**RuleChangeListPage**. Data from `GET /groups/{id}/rule-changes`. Table: proposed_by, changes summary, status (StatusBadge), poll link, applied_by, applied_at. Filter by status.

**RuleChangeCreatePage** (direct, when `voting_required_for_rule_changes` is false). Form: select settings to change from the allowed list, enter new values. Calls `POST /groups/{id}/rule-changes`. Creates approval request `rule_change_apply`.

**Rule change application** (from rule change detail). "Apply" button for O on a passed or directly-created rule change. Calls `POST /rule-changes/{id}/apply` **[idem]**. Shows the effective_from_round_no and a summary of what will change. ConfirmDialog.

### B12 Notifications (Phase 8)

**NotificationListPage** (`/groups/:groupId/notifications` or `/notifications` for global). Data from `GET /notifications` with cursor pagination. Filter: unread_only toggle, group_id (global page). Each notification: icon by category, rendered text (from `template_key` and `params` in the user's language), timestamp, read/unread indicator. Click marks read (`POST /notifications/{id}/read`) and navigates to the linked entity if applicable. "Mark all read" button (`POST /notifications/read-all`). Unread count badge in the top bar from `GET /notifications/unread-count`, polled every 60 seconds.

### B17 Search (Phase 8)

**SearchPage** (`/groups/:groupId/search`). Search input (2–64 chars) with type filter checkboxes (members, payments, ledger_entries, rounds, receipts, documents, announcements, meetings, polls). Data from `GET /groups/{id}/search?q=&types=&limit=`. Results grouped by type, at most 20 per type. Each result links to the relevant detail page. Role scoping: members see own payments and receipts, public announcements, meetings, polls; officers and auditors see everything. Response time expectation: under 300 ms.

### B18 Dashboard (Phase 3 basic, Phase 8 full)

**DashboardPage** (`/groups/:groupId/dashboard`). Data from `GET /groups/{id}/dashboard`.

Officer view (O, T, S, A): StatCard grid — total members, active members, expected contributions (current round), collected contributions (current round), total collected (all rounds), total paid out, ledger balance, pending approvals count. Next deadlines section: next 3 due dates with round and recipient. Next payout section: recipient name, date, status. Outstanding section: count and total amount of unpaid obligations. Recent activity: last 10 events (safe summaries, no sensitive data).

Member view (M): StatCard grid — own next due date, own outstanding amount, own payout turn (position and estimated date). Next payout section: recipient and date (public info). Recent receipts: list of own recent receipts.

User overview (`GET /me/overview`) powers the `/groups` page cards with per-group: role, next due date, outstanding amount, unread notification count.

### B19 Audit logs (Phase 2)

**AuditLogPage** (`/groups/:groupId/audit-logs`). Data from `GET /groups/{id}/audit-logs`. Filters: actor_id, action (select from the audited actions list in D06 §11), entity_type, entity_id, date range. DataTable with cursor pagination: timestamp, actor (display_name), role, action (badge), entity type and id (link), summary of change. Detail expansion: before and after JSON (sensitive fields redacted). O and A only.

### B21 Group closure (Phase 9)

**ClosurePage** (`/groups/:groupId/closure`). Data from `GET /groups/{id}/closure-check`. Shows the checklist: all rounds closed (yes/no), all payouts completed, no pending approvals, no unresolved reconciliations, no outstanding arrears (or acknowledgment note input), ledger balance zero (or residual note input). Each item is a green check or red cross. "Close group" button enabled only when all items pass or have notes; ConfirmDialog; calls `POST /groups/{id}/close` **[idem]** (creates approval). After completion: "Archive" button (O), calls `POST /groups/{id}/archive` **[idem]**. Shows settlement report link (B16).

### B22 Platform admin (Phase 9, separate SPA)

The platform admin console is a separate React app at `/admin` with its own entry point, layout, and route configuration. It shares the design token system and shared components but has a distinct color scheme (D01 §3, admin accent). Access requires `is_platform_admin` and assurance level 2 (MFA). Every page checks this; 403 redirects to the admin login with a "Multi-factor authentication required" message.

**AdminLoginPage**. Supabase Auth sign-in, then MFA challenge. Only users with `is_platform_admin` proceed.

**AdminDashboardPage**. Data from `GET /admin/stats`. StatCards: total users, active users, total groups, active groups. No financial data.

**AdminUserListPage**. Data from `GET /admin/users`. Filters: search (q), status. Table: display_name, email, status, created_at. No phone numbers, no financial data. Row click opens detail.

**AdminUserDetailPage**. Data from user row. Shows display_name, email, status, created_at, group memberships (group name and role only, no financial data). Action buttons: Disable (calls `POST /admin/users/{id}/disable`), Enable (calls `POST /admin/users/{id}/enable`). ConfirmDialog for each.

**AdminGroupListPage**. Data from `GET /admin/groups`. Table: name, status, member count, created_at. No ledger, payment, or member contact data. "Suspend" button per group (reason required), calls `POST /admin/groups/{id}/suspend`.

**AdminFeatureFlagsPage**. Data from `GET /admin/feature-flags`. Table: key, enabled (toggle), config (JSON editor). Save calls `PATCH /admin/feature-flags/{key}`.

**AdminAppConfigPage**. Data from `GET /admin/app-config`. Editable key-value pairs: `min_mobile_version`, `maintenance_message`. Save calls `PATCH /admin/app-config/{key}`.

## 4. State management

### 4.1 Query key conventions

All query keys are arrays. The first element is the resource type. Group-scoped resources include the group id as the second element. Filters and pagination cursors are the final elements.

| Resource | Key pattern | Endpoint |
| --- | --- | --- |
| User profile | `['me']` | `GET /me` |
| User groups | `['me', 'groups']` | `GET /me/groups` |
| User overview | `['me', 'overview']` | `GET /me/overview` |
| Notifications | `['notifications', { groupId?, unreadOnly? }]` | `GET /notifications` |
| Unread count | `['notifications', 'unread-count']` | `GET /notifications/unread-count` |
| Group detail | `['groups', groupId]` | `GET /groups/{id}` |
| Group settings | `['groups', groupId, 'settings']` | `GET /groups/{id}/settings` |
| Approval policies | `['groups', groupId, 'approval-policies']` | `GET /groups/{id}/approval-policies` |
| Members | `['groups', groupId, 'members', filters]` | `GET /groups/{id}/members` |
| Member detail | `['members', memberId]` | `GET /members/{id}` |
| Member financial | `['members', memberId, 'financial-summary']` | `GET /members/{id}/financial-summary` |
| Invitations | `['groups', groupId, 'invitations']` | `GET /groups/{id}/invitations` |
| Join requests | `['groups', groupId, 'join-requests']` | `GET /groups/{id}/join-requests` |
| Payout order | `['groups', groupId, 'payout-order']` | `GET /groups/{id}/payout-order` |
| Draw | `['groups', groupId, 'draw']` | `GET /groups/{id}/draw` |
| Rounds | `['groups', groupId, 'rounds', filters]` | `GET /groups/{id}/rounds` |
| Round detail | `['rounds', roundId]` | `GET /rounds/{id}` |
| Schedule | `['groups', groupId, 'schedule']` | `GET /groups/{id}/schedule` |
| Obligations | `['rounds', roundId, 'obligations', filters]` | `GET /rounds/{id}/obligations` |
| Obligation detail | `['obligations', obligationId]` | `GET /obligations/{id}` |
| Payments | `['groups', groupId, 'payments', filters]` | `GET /groups/{id}/payments` |
| Payment detail | `['payments', paymentId]` | `GET /payments/{id}` |
| Receipt | `['receipts', receiptId]` | receipt data |
| Penalties | `['groups', groupId, 'penalties', filters]` | `GET /groups/{id}/penalties` |
| Obligation penalties | `['obligations', obligationId, 'penalties']` | `GET /obligations/{id}/penalties` |
| Payouts | `['groups', groupId, 'payouts', filters]` | `GET /groups/{id}/payouts` |
| Payout detail | `['payouts', payoutId]` | `GET /payouts/{id}` |
| Payout preview | `['rounds', roundId, 'payout']` | `GET /rounds/{id}/payout` |
| Ledger | `['groups', groupId, 'ledger', filters]` | `GET /groups/{id}/ledger` |
| Cashbook | `['groups', groupId, 'cashbook', { from, to }]` | `GET /groups/{id}/cashbook` |
| Expenses | `['groups', groupId, 'expenses']` | `GET /groups/{id}/expenses` |
| Reconciliations | `['groups', groupId, 'reconciliations']` | `GET /groups/{id}/reconciliations` |
| Reconciliation detail | `['reconciliations', reconciliationId]` | `GET /reconciliations/{id}` |
| Approvals (global) | `['approvals', filters]` | `GET /approvals` |
| Approvals (group) | `['groups', groupId, 'approvals', filters]` | `GET /groups/{id}/approvals` |
| Approval detail | `['approvals', requestId]` | `GET /approvals/{id}` |
| Reports | `['groups', groupId, 'reports', reportType, params]` | various |
| Report job | `['report-jobs', jobId]` | `GET /report-jobs/{id}` |
| Announcements | `['groups', groupId, 'announcements']` | `GET /groups/{id}/announcements` |
| Announcement comments | `['announcements', announcementId, 'comments']` | `GET /announcements/{id}/comments` |
| Meetings | `['groups', groupId, 'meetings']` | `GET /groups/{id}/meetings` |
| Meeting detail | `['meetings', meetingId]` | `GET /meetings/{id}` |
| Polls | `['groups', groupId, 'polls']` | `GET /groups/{id}/polls` |
| Poll detail | `['polls', pollId]` | `GET /polls/{id}` |
| Rule changes | `['groups', groupId, 'rule-changes']` | `GET /groups/{id}/rule-changes` |
| Documents | `['groups', groupId, 'documents', filters]` | `GET /groups/{id}/documents` |
| Search | `['groups', groupId, 'search', { q, types }]` | `GET /groups/{id}/search` |
| Dashboard | `['groups', groupId, 'dashboard']` | `GET /groups/{id}/dashboard` |
| Audit logs | `['groups', groupId, 'audit-logs', filters]` | `GET /groups/{id}/audit-logs` |
| Closure check | `['groups', groupId, 'closure-check']` | `GET /groups/{id}/closure-check` |
| Admin stats | `['admin', 'stats']` | `GET /admin/stats` |
| Admin users | `['admin', 'users', filters]` | `GET /admin/users` |
| Admin groups | `['admin', 'groups']` | `GET /admin/groups` |
| Admin feature flags | `['admin', 'feature-flags']` | `GET /admin/feature-flags` |
| Admin app config | `['admin', 'app-config']` | `GET /admin/app-config` |

### 4.2 Mutation patterns

Every mutation hook wraps `useMutation` and follows this pattern:

1. Call the API through the typed client.
2. On success: invalidate the affected query keys (listed per mutation below), show a success toast via the shared Toast component, navigate if appropriate.
3. On error: map the `code` field to `message_key`, show it as an inline error or toast. For `409 CONFLICT` (version mismatch), refetch the resource and prompt the user to retry.

Key invalidation rules after mutations:

| Mutation | Invalidates |
| --- | --- |
| Create group | `['me', 'groups']` |
| Update group or settings | `['groups', groupId]`, `['groups', groupId, 'settings']` |
| Activate/suspend/resume/archive group | `['groups', groupId]`, `['me', 'groups']` |
| Register/suspend/remove/replace member | `['groups', groupId, 'members']`, `['groups', groupId, 'dashboard']` |
| Decide join request | `['groups', groupId, 'join-requests']`, `['groups', groupId, 'members']` |
| Set payout order / draw | `['groups', groupId, 'payout-order']`, `['groups', groupId, 'draw']` |
| Open / close round | `['groups', groupId, 'rounds']`, `['rounds', roundId]`, `['groups', groupId, 'dashboard']` |
| Submit / verify / reject / reverse payment | `['payments', paymentId]`, `['groups', groupId, 'payments']`, `['rounds', roundId, 'obligations']`, `['obligations', obligationId]`, `['groups', groupId, 'ledger']`, `['groups', groupId, 'dashboard']`, `['members', memberId, 'financial-summary']` |
| Prepare / complete / cancel payout | `['payouts', payoutId]`, `['groups', groupId, 'payouts']`, `['rounds', roundId, 'payout']`, `['groups', groupId, 'ledger']`, `['groups', groupId, 'dashboard']` |
| Decide approval | `['approvals', requestId]`, `['groups', groupId, 'approvals']`, `['approvals']`, plus the subject entity's queries |
| Waive penalty | `['groups', groupId, 'penalties']`, `['obligations', obligationId, 'penalties']`, `['obligations', obligationId]` |
| Post expense / adjustment / reconciliation | `['groups', groupId, 'ledger']`, `['groups', groupId, 'cashbook']`, `['groups', groupId, 'expenses']` or reconciliations |
| Vote | `['polls', pollId]` |
| Mark notification read | `['notifications']`, `['notifications', 'unread-count']` |

### 4.3 Optimistic updates

Optimistic updates are used sparingly and only for low-risk, reversible actions: marking a notification read, toggling an RSVP, changing a vote. Financial mutations (payments, payouts, approvals, ledger) are never optimistic because the server may reject them for business rule violations and the user needs to see the real state.

### 4.4 Polling and real-time

Notification unread count is polled every 60 seconds. The dashboard is refetched on window focus. No WebSocket or SSE in the initial release; this is reconsidered after the pilot based on user feedback.

## 5. API integration

### 5.1 Generated typed client

The typed client is generated from `packages/contracts/openapi.json` using `openapi-typescript` and `openapi-fetch`. The output lives in `apps/web/src/api/client.ts` and is regenerated by `make gen`. Feature code imports typed request and response types from the generated output and calls endpoints through a configured `createClient` instance.

### 5.2 Interceptors

**Auth interceptor.** Adds `Authorization: Bearer <access_token>` to every request. If the token is expired, attempts a refresh through the Supabase SDK before retrying the request once. On refresh failure, signs the user out and redirects to `/login`.

**Idempotency interceptor.** For every `POST`, `PATCH`, or `DELETE` request to an endpoint marked **[idem]** in D03, generates a fresh UUID as the `Idempotency-Key` header. The key is stored in session storage keyed by a hash of the request path and body so that a retry of the same user action reuses the key.

**Request ID interceptor.** Generates `X-Request-ID` (UUID) if not already present. Passes it to error tracking.

**Language interceptor.** Sets `Accept-Language` to the user's selected language (`en` or `am`).

### 5.3 Error handling

All API errors follow the shape `{code, message_key, message, details, request_id}` (D03 §2). The error handler:

1. Reads `code` and branches: `AUTH_TOKEN_EXPIRED` triggers refresh; `AUTH_INVALID_TOKEN` or `AUTH_ACCOUNT_DISABLED` triggers sign-out; `RATE_LIMITED` shows a retry countdown from `Retry-After`.
2. For `422 VALIDATION_ERROR`, maps `details[].field` to form field errors through React Hook Form's `setError`.
3. For all other errors, uses `message_key` as the i18n key for the toast or inline error message. Falls back to `message` if the key is not found in the translation file.
4. Logs `request_id` to the console and Sentry for debugging.

## 6. Shared components

All shared components live in `apps/web/src/components/` and implement the specifications in D01 §5. Web-specific details:

**DataTable.** Props: `columns` (array of column definitions with header i18n key, accessor, sortable flag, render function), `data`, `loading`, `emptyState`, `errorState`, `onSort`, `onFilter`, `cursor`, `onNextPage`, `onPreviousPage`. Implements keyset pagination (not offset): "Next" and "Previous" buttons, no page numbers. Sorting sends `sort=field` or `sort=-field` to the API. Below the `md` breakpoint (768 px), renders as stacked cards instead of a table (D01 §6).

**MoneyInput.** Wraps a text input that accepts only decimal input (up to 2 decimal places). Sends the value as a string (`"1250.00"`). Props: `currency` (from the group), `max`, `min`. Uses `inputmode="decimal"`.

**MoneyText.** Formats a decimal string with the group's currency and the user's locale. English: `ETB 1,250.00`. Amharic: `ብር 1,250.00`. Uses tabular figures and right-alignment in table columns. Negative values use a minus sign and the danger color.

**DateField.** A date picker that respects the user's calendar preference (gregorian or ethiopian). When set to Ethiopian, the picker shows Ethiopian month names (Meskerem through Pagume) and validates Pagume length (5 or 6 days based on leap year where `year % 4 == 3`). The value emitted is always an ISO Gregorian date string (`YYYY-MM-DD`). The underlying conversion uses the shared converter in `packages/contracts/` which passes the test vectors in D01 §8.

**DateTimeField.** Same calendar awareness as DateField, with an additional time picker. Emits RFC 3339 UTC.

**StatusBadge.** Maps the status value to a color and label using D01 §3.1 (success, warning, danger, neutral, info). Label text comes from `status.<enum>.<value>` i18n key.

**ConfirmDialog.** Modal dialog with a title, description, optional summary section (for financial amounts), Cancel and Confirm buttons. Confirm button shows a loading spinner while the action is pending. Required for all destructive and financial actions (D01 §7).

**FileUploadField.** Drag-and-drop zone with click fallback. Validates type (JPEG, PNG, WebP, PDF) and size (10 MB) before upload. Shows progress bar during upload. Preview for images; file name and size for PDFs. Retry button on failure.

**PageHeader.** Title, optional breadcrumb trail (auto-generated from the route), primary action slot (button or dropdown).

**EmptyState.** Icon, title, description, action button. Used when a list query returns zero items.

**ErrorState.** Error icon, message (from `message_key`), retry button that re-fetches the query.

**ForbiddenState.** Lock icon, message explaining which role is needed.

**LoadingSkeleton.** Animated placeholder matching the shape of the content (table rows, cards, form fields).

**RoleGuard.** Wrapper component that conditionally renders children based on the caller's role in the current group. Props: `roles` (array of allowed roles), `fallback` (optional, defaults to null; set to ForbiddenState for full-page guards). This is a UI convenience only; the API enforces permissions independently.

**Toast.** Success and recoverable error messages via a toast/snackbar. Blocking errors use inline messages on the page.

**LanguageSwitcher.** Dropdown toggle between English and Amharic. Persists to the user profile via `PATCH /me`.

**CalendarSwitcher.** Dropdown toggle between Gregorian and Ethiopian calendar display. Persists to the user profile.

**StatCard.** Label, value (large text), optional delta (percentage change with up/down arrow and color). Used on dashboard pages.

## 7. Responsive design and accessibility

### 7.1 Responsive

Breakpoints follow D01 §6: sm 640, md 768, lg 1024, xl 1280. Layout is mobile-first.

- Shell: top bar (group switcher, search icon, notification bell with unread badge, profile avatar) is always visible. Left sidebar (navigation) is visible from lg up; below lg it is a drawer toggled from the top bar.
- Content area max-width 1280 px, centered.
- DataTable switches to stacked cards below md. Key columns (amount, status, date) are always visible; secondary columns collapse.
- Forms are single-column, max-width 640 px. Primary action is bottom-right on desktop, full-width bottom on mobile.
- Touch targets are at least 44 px.
- Dialogs are centered on desktop, full-screen sheets on mobile viewports.

### 7.2 Accessibility

- Visible focus ring on all interactive elements: 2 px solid with `color.primary`, offset 2 px (D01 §6).
- ARIA landmarks: `main`, `navigation`, `banner`, `complementary` for sidebar.
- DataTable uses `role="table"`, `role="row"`, `role="cell"` (or native table elements). Sort buttons have `aria-sort`.
- Status badges pair color with text (D01 §7: never use color as the only signal). Icons have `aria-label` or are `aria-hidden` when accompanied by text.
- Financial amounts use `aria-label` with the full formatted value including currency name (not just the symbol).
- Modals trap focus and return focus to the trigger on close.
- Form errors are linked to their fields with `aria-describedby`. Required fields have `aria-required`.
- Skip-to-content link is the first focusable element.
- Tested with axe-core in CI (D02 §6 dev tools).

## 8. Client security

### 8.1 Token management

The Supabase Auth SDK manages tokens in memory. Tokens are never stored in cookies that the API reads (D07 §7). Sign-out clears the session and all cached data. The token is added to API requests by the auth interceptor (§5.2).

### 8.2 Content Security Policy

The web app sets a strict CSP: `default-src 'self'`; `script-src 'self'`; `style-src 'self' 'unsafe-inline'` (for Tailwind); `connect-src 'self' <api-origin> <supabase-origin>`; `img-src 'self' blob: data:`; `font-src 'self'`; `frame-ancestors 'none'`. No third-party scripts. `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`.

### 8.3 No financial calculations

The web client never computes money totals, payment allocations, balances, penalty amounts, payout deductions, or derived payment states. All financial values are displayed exactly as the API provides them (D01 §1, D03 §1). The only exception is the MoneyInput component formatting the user's input for display; the raw string value is sent to the API.

### 8.4 RoleGuard is UI-only

The RoleGuard component and route-level role checks improve the user experience by hiding actions the user cannot perform. They are never the only protection. The API enforces permissions independently. If a role guard is bypassed (through URL manipulation or a development error), the API returns 403 and the error handler shows the appropriate message.

### 8.5 Re-authentication for sensitive actions

D07 §7 requires a fresh authentication within 10 minutes for: approve payout, complete payout, adjust ledger, close group, change roles. Before calling these endpoints, the web app checks the token's `amr` claim for the most recent authentication timestamp. If older than 10 minutes, the app prompts the user to re-enter their password through a Supabase re-authentication call. On success, a fresh token is obtained and the action proceeds. On failure or dismissal, the action is cancelled. The prompt explains why re-authentication is needed.

### 8.6 Inactivity timeout

On financial screens (payments, payouts, ledger, reconciliation, approvals), an inactivity timer warns after 25 minutes and signs out after 30 minutes of no interaction (D07 §7). Non-financial screens do not have this timeout.

## 9. Cross-reference checklist

- Every `GET` endpoint in D03 has a corresponding data view or component that calls it and displays its response.
- Every `POST`, `PATCH`, `PUT`, and `DELETE` endpoint in D03 has a form, button, or action that calls it.
- Every endpoint marked **[idem]** in D03 is called with an `Idempotency-Key` header by the idempotency interceptor.
- Every error code in D03 §2 is handled by the error handler (§5.3) and maps to a user-visible message through `message_key` and the i18n system.
- Every action in D07 §3's permission matrix has a corresponding RoleGuard or route guard that matches the allowed roles. The matrix is the authority; the UI gates match it.
- Every financial action requiring ConfirmDialog is listed in D01 §7: payout approval, verification, adjustment, group closure, and any action that changes money or status.
- Every form validates the same constraints as the corresponding D03 endpoint (field lengths, ranges, required fields, format rules). The Zod schema mirrors the Pydantic schema.
- The five UI states (loading, empty, error, forbidden, success) from D01 §7 are implemented on every data view page.
- Both English and Amharic translations exist for every i18n key referenced by every page and component before the feature merges (CI check).
- MoneyText and DateField use the group's currency and the user's calendar preference on every occurrence.
- The platform admin SPA (B22) never displays ledger, payment, or member contact data, matching D03 B22 and D07 §3.
