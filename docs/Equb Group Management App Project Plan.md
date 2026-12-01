# Equb Group Management App: Project Plan

*Planning document · Stack: React, Flutter, FastAPI, Supabase/PostgreSQL*

> **Note:** This document is the high-level project overview. The D-series documents (D00–D10) expand and supersede its technical sections. Specifically: §4 Architecture → D02, §5 Technology → D02, §6 Domain model → D06, §7 Business rules → D03, §8 API → D03, §9 Security → D07, §10 Roadmap → D10, §11 Testing → D08, §12 Deployment → D09. This document remains authoritative for §1 Purpose, §2 Users, §3 Scope, §13 Risks, §14 Decisions, §15 Definition of done, §16 Next steps. See D00 §5 for the full mapping.

## 1. Project overview

### 1.1 Purpose

The Equb Group Management App digitizes traditional Ethiopian Equb (rotating savings groups). Members contribute a fixed amount on a schedule, and in each round the pooled money goes to one member until everyone has received a payout. The app replaces paper notebooks and chat messages with transparent, auditable records.

### 1.2 Goals

- Manage the full Equb lifecycle: create group, register members, collect contributions, run draws or fixed rotation, pay out, close the cycle.
- Give organizers and treasurers reliable financial records (obligations, payments, ledger, reconciliation).
- Give members visibility into their own payments, receipts, and payout turn.
- Provide two clients (React web, Flutter mobile) on one shared backend with one set of business rules.

### 1.3 Non-goals

- Holding, moving, or processing money. The app only **records** cash, bank transfer, and mobile-money payments made outside the app.
- Direct integration with banks or mobile-money providers.
- Public group discovery: groups are private and joined only by invitation code or link.

### 1.4 Assumptions

- Timeline estimates assume one to two developers working part-time to full-time; adjust if the team differs.
- Groups are small to medium (roughly 5 to 100 members).
- If the app later takes custody of funds or processes payments, Ethiopian legal and regulatory requirements must be clarified first.

## 2. Users and roles

A user can belong to several groups and hold a different role in each.

| Role | Responsibilities |
| --- | --- |
| Group owner | Creates the group, configures rules, assigns roles |
| Treasurer | Records and verifies contributions, prepares and records payouts |
| Secretary | Manages members, meetings, announcements |
| Member | Views own records, schedules, receipts; submits payment evidence |
| Auditor (read-only) | Reviews transactions, ledger, reports |
| System admin | Platform-wide administration (web only) |

High-impact financial actions (payout approval, adjustments, reversals) require explicit approval, and the person who creates a record should not be the only one to approve it.

## 3. Scope: all features, built together

| Module | Key capabilities | Where |
| --- | --- | --- |
| Dashboard | Total and active members, expected vs collected contributions, funds collected, payouts completed, upcoming deadlines, next payout recipient and date, outstanding payments, recent activity | Web, mobile |
| Authentication | Registration, login, password reset, optional phone verification, secure session handling | Web, mobile |
| User profile | Contact details, profile picture, account settings | Web, mobile |
| Multi-group membership | Join several Equb groups, switch between them, different role per group | Web, mobile |
| Group management | Create group with name, description, rules; contribution amount and frequency; number of members and duration; start date and deadline; activate, suspend, complete, archive | Web (mobile view) |
| Member management | Register members, member numbers and status, approve membership requests, invite by code or link, suspend or remove, contribution history, missed payments, outstanding balances, payout turn, member financial statements | Web, mobile |
| Payout order and rotation | Fixed payout sequence or random draw, recorded draw result, upcoming recipients, locked positions | Web, mobile |
| Contribution management | Obligations per round, record payments and dates, cash/bank/mobile-money methods, receipts and transaction references, member payment confirmations, officer verification, pending/paid/late/overdue tracking, issued receipts, audited adjustments | Web, mobile |
| Payout management | Round totals, payout amount by group rules, actual date and recipient, payout evidence, pending/approved/completed status, duplicate prevention, round history | Web, mobile |
| Cashbook and ledger | Contributions, payouts, fees, approved expenses; opening balance, received, paid, closing balance; transaction reference per entry; reconciliation with actual cash or bank balance; restricted adjustments; full change history | Web (mobile view) |
| Penalties and late rules | Configurable late-payment rules and penalties, automatic penalty entries, approved waivers | Web, mobile |
| Notifications and reminders | Contribution reminders, overdue notices, payment confirmation and receipts, draw and payout announcements, rule and amount changes, meeting reminders, administrator announcements; push plus optional SMS | Mobile, web |
| Reports and analytics | Collection report by round, member statements, outstanding and overdue report, payout history and schedule, cashbook summary, participation and punctuality statistics, PDF and Excel export | Web, mobile |
| Roles and permissions | Owner, treasurer, secretary, member, auditor/read-only; approval requirements for high-impact operations; activity logs | Web, mobile |
| Communication and meetings | Announcements and messages, meeting schedules and attendance, minutes and decisions | Web, mobile |
| Voting and polls | Voting on proposals, polls for meeting dates and non-financial decisions, quorum and approval rules, recorded rule changes | Web, mobile |
| Group rules and settings | Weekly, monthly, or other schedules; fixed or variable amounts; late and penalty rules; fixed, draw, or other payout method; quorum rules; leaving, replacing, adding members; currency and time zone; closure and final settlement | Web |
| Search and filters | Find members, transactions, rounds, receipts | Web, mobile |
| Document storage | Payment evidence, meeting minutes, group agreements | Web, mobile |
| Audit trail | Who created, approved, or changed important records | Web |
| Security | Role-based access, protected APIs, secure session handling | Both |
| Offline support | View cached schedules and records; synchronize permitted changes when connected | Mobile |
| Data backup | Automated database backups and tested recovery procedure | Operations |
| Localization | English and Amharic, switchable per user | Web, mobile |
| Payment provider integration | Direct processing through banks or mobile-money providers is **not** included; payments are recorded, not processed | Out of scope |

## 4. Architecture

### 4.1 Overview

- **React web app**: admin dashboard, treasurer portal, member portal.
- **Flutter mobile app** (Android and iOS): member and officer features.
- **FastAPI backend**: authentication checks, permissions, business rules, REST API. The single authority for financial calculations, payment verification, and payout authorization.
- **Supabase**: PostgreSQL database, Supabase Auth for identity, Supabase Storage for receipts and documents.

### 4.2 Key architectural rules

1. Both clients call the same FastAPI API. Neither client implements financial calculations.
2. FastAPI validates Supabase Auth access tokens on every request.
3. The Supabase service-role key lives only on the server and is never shipped in a client.
4. Sensitive financial operations go through FastAPI, not direct Supabase access from clients. Row-level security stays enabled as a second line of defense.
5. Files in Storage are private; clients receive short-lived signed URLs after the API checks permissions.

### 4.3 Platform responsibilities

| Web (React) | Mobile (Flutter) |
| --- | --- |
| Group administration | Group and payout schedules |
| Member and role management | Contribution status |
| Ledger and reconciliation | Submit payment evidence |
| Payout approvals | Reminders and push notifications |
| Detailed reports and exports | Receipts and statements |
| System administration | Multiple groups; treasurer recording and verification |

This split is a starting point, not a restriction.

## 5. Technology stack

| Layer | Choice | Notes |
| --- | --- | --- |
| Web client | React (TypeScript), React Router, TanStack Query | Component library such as MUI or shadcn/ui |
| Mobile client | Flutter (Dart) | State management with Riverpod or Bloc; Dio for HTTP |
| Backend | FastAPI (Python), Pydantic, SQLAlchemy 2 + Alembic | Async endpoints, typed schemas |
| Database | PostgreSQL on Supabase | Decimal money types, transactions, constraints, full-text search |
| Auth | Supabase Auth | FastAPI verifies JWTs; optional phone verification |
| File storage | Supabase Storage | Private buckets, signed URLs |
| Push notifications | Firebase Cloud Messaging | Mobile and web push |
| SMS | An SMS gateway available in Ethiopia, behind a provider interface | Optional per group |
| Offline storage (mobile) | SQLite through Drift or similar | Cached schedules and records, queued changes |
| Localization | Flutter intl (ARB files), react-i18next | English and Amharic from the start |
| Reports and export | Server-side PDF and Excel generation | For example WeasyPrint or ReportLab, and openpyxl |
| Background jobs | APScheduler or a worker such as Celery/ARQ | Round generation, reminders, overdue marking, penalties |
| API docs | OpenAPI (built into FastAPI) | Generate typed clients where useful |
| CI/CD | GitHub Actions | Lint, test, build, deploy |
| Hosting | Backend on a container host (Render, Railway, Fly.io, or a VPS); web on Vercel/Netlify | Choose based on cost and region latency |

## 6. Domain model

### 6.1 Core entities

| Entity | Purpose |
| --- | --- |
| users | Profile linked to the Supabase Auth identity, language preference |
| equb\_groups | Name, description, amount, frequency, dates, status, currency, time zone |
| group\_settings | Rules: late and penalty rules, payout method, quorum and approval rules, member-change rules |
| invitations, join\_requests | Invite codes and links, membership requests awaiting approval |
| memberships | User-in-group, role, status, member number, payout position |
| draws | Draw executions, seed/result, timestamp, who ran it |
| contribution\_rounds | One cycle period in a group (round number, due date, status) |
| contribution\_obligations | What one member owes for one round |
| payments | Money actually received: amount, method, reference, evidence, verification status |
| penalties | Late-payment penalties per obligation, status, waiver and approver |
| payouts | Round payout: recipient, amount, status, approval, evidence |
| expenses | Approved group expenses and fees, approver, evidence |
| ledger\_entries | Append-only financial records tied to payments, payouts, penalties, fees, expenses |
| reconciliations | Recorded vs actual cash or bank balance, difference, resolution |
| approvals | Pending and decided approval requests for high-impact actions |
| announcements, messages | Group communication |
| meetings, attendance, minutes | Schedules, who attended, decisions recorded |
| polls, poll\_options, votes | Proposals and polls, quorum tracking, results |
| rule\_changes | Approved changes to group rules with the vote that approved them |
| notifications, device\_tokens | Messages sent, read state, push registration, SMS preferences |
| documents | Stored files and metadata (evidence, minutes, agreements) |
| audit\_logs | Who did what, when, before/after values |

### 6.2 Key relationships

- A group has many memberships and many rounds.
- A round has one obligation per active member and at most one payout.
- An obligation can have zero or more payments (partial payments) and is derived as pending, paid, late, or overdue.
- Every verified payment and completed payout creates ledger entries.

### 6.3 Design rules

- **Obligations and payments are separate.** An obligation is what is owed; a payment is money received and verified. This makes overdue tracking and reconciliation reliable.
- Use `NUMERIC` decimal types for money, never floats.
- Financial records are never deleted or silently edited. Corrections are reversal or adjustment entries linked to the original.
- Unique constraints prevent duplicate obligations (group, round, member) and duplicate payouts (round).
- Soft-delete or status changes for members, never hard delete when financial history exists.

## 7. Business rules

### 7.1 Group lifecycle

Draft, Active, Suspended, Completed, Archived. Rules can only be edited before the first round or through a recorded, approved change.

### 7.2 Round generation

When a round opens, create one obligation per active member with the group's amount and due date, then notify members.

### 7.3 Payment verification flow

Member or treasurer records a payment (method, amount, date, reference, optional receipt) → status *submitted* → authorized officer verifies or rejects → on verification, ledger entry and receipt are created → obligation status is recalculated.

### 7.4 Payout flow

Round total is computed from verified payments → payout amount is calculated by group rules → treasurer prepares the payout → approver (not the preparer) approves → actual payout recorded with evidence → status Completed → ledger entry created. The system blocks a second payout for the same round.

### 7.5 Payout order

- **Fixed rotation**: positions assigned at start and stored on memberships.
- **Random draw**: draw executed server-side, result and timestamp stored, positions locked.

### 7.6 Member changes

Leaving, replacing, or adding members mid-cycle follows the group's configured rules and creates audit entries. Define these rules precisely with real Equb groups before building (see section 14.2).

### 7.7 Round closure

Reconcile the round's collected funds against payouts and recorded balances, generate the round report, and lock the round.

### 7.8 Penalties and late rules

Each group configures grace period, penalty type (fixed amount or percentage), and cap. A background job marks obligations late and overdue and creates penalty records. Penalties post to the ledger when applied; waivers need an approver and create a reversal entry.

### 7.9 Fees and expenses

Organizers record fees and group expenses with evidence. An expense needs approval under the group's approval rules before it posts to the ledger, and it reduces the closing balance in the cashbook.

### 7.10 Reconciliation

A treasurer enters the actual cash or bank balance for a date. The system compares it with the ledger balance, stores the difference, and requires a note or an adjustment entry to resolve it. Adjustments are restricted to authorized users and fully logged.

### 7.11 Voting, polls, and rule changes

Any member with the right role can open a proposal or poll with a deadline. Voting follows the group's quorum and approval rules. A passed rule proposal creates a rule\_changes record and, once applied, notifies all members. Polls are for non-financial decisions such as meeting dates.

### 7.12 Meetings and announcements

The secretary schedules meetings, sends reminders, records attendance, and stores minutes and decisions. Announcements and messages are group-wide and generate notifications.

### 7.13 Notifications

Events (upcoming due date, overdue, payment verified, receipt issued, draw or payout announced, rule or amount change, meeting reminder, announcement) create notifications. Push is the default channel; SMS is optional per group and per member preference. Delivery is retried and logged.

### 7.14 Offline support and sync

The mobile app caches schedules, obligations, receipts, and statements for read access. Permitted changes made offline, such as drafting a payment confirmation, are queued locally and sent when the device reconnects. The server rejects stale or unauthorized changes and returns a clear conflict result; financial verification and approval always require a live connection.

### 7.15 Localization

All user-facing text lives in translation files for English and Amharic, and each user picks a language. Dates, numbers, and currency formatting follow the group's currency and time zone settings. The layout and fonts must handle Amharic (Ge'ez script) in both clients and in exported PDFs.

### 7.16 Search, documents, and backup

Search and filters cover members, transactions, rounds, and receipts, scoped to groups the user can access. Documents (payment evidence, minutes, agreements) are stored privately with metadata and permission checks. Database backups run daily with a restore procedure tested before release.

### 7.17 Group closure and final settlement

When all rounds are finished, the owner starts closure. The system checks that every round is closed, all payouts are completed, and no unresolved obligations, penalties, or reconciliation differences remain. It produces the final settlement report, locks the records, and moves the group to Completed, then Archived.

## 8. API outline

REST, versioned under `/api/v1`, JSON, consistent error format, pagination on lists.

| Area | Example endpoints |
| --- | --- |
| Auth/users | `GET /me`, `PATCH /me` |
| Groups and settings | `POST /groups`, `GET /groups/{id}`, `PATCH /groups/{id}`, `POST /groups/{id}/activate`, `GET /groups/{id}/settings`, `POST /groups/{id}/close` |
| Membership | `POST /groups/{id}/invitations`, `POST /invitations/{code}/join`, `GET /groups/{id}/join-requests`, `PATCH /memberships/{id}` |
| Payout order | `PUT /groups/{id}/payout-order`, `POST /groups/{id}/draw` |
| Rounds | `GET /groups/{id}/rounds`, `POST /groups/{id}/rounds/{n}/open`, `POST /rounds/{id}/close` |
| Contributions | `GET /rounds/{id}/obligations`, `POST /obligations/{id}/payments`, `POST /payments/{id}/verify`, `POST /payments/{id}/reject` |
| Penalties | `GET /groups/{id}/penalties`, `POST /penalties/{id}/waive` |
| Payouts | `POST /rounds/{id}/payout`, `POST /payouts/{id}/approve`, `POST /payouts/{id}/complete` |
| Ledger, expenses, reconciliation | `GET /groups/{id}/ledger`, `POST /ledger/adjustments`, `POST /groups/{id}/expenses`, `POST /groups/{id}/reconciliations` |
| Approvals | `GET /approvals`, `POST /approvals/{id}/decide` |
| Meetings and announcements | `POST /groups/{id}/meetings`, `POST /meetings/{id}/attendance`, `POST /meetings/{id}/minutes`, `POST /groups/{id}/announcements` |
| Polls and votes | `POST /groups/{id}/polls`, `POST /polls/{id}/votes`, `GET /polls/{id}/result` |
| Reports | `GET /groups/{id}/reports/round/{n}`, `GET /members/{id}/statement`, `GET /groups/{id}/reports/punctuality`, export endpoints for PDF and Excel |
| Search | `GET /groups/{id}/search?q=` with type filters |
| Notifications | `GET /notifications`, `PATCH /notification-preferences`, `POST /devices` (push token registration) |
| Documents and files | `POST /uploads` (returns storage path), `GET /files/{id}/url` |
| Sync (mobile) | `POST /sync/changes`, `GET /sync/since?cursor=` |
| Audit | `GET /groups/{id}/audit-logs` |

Mutating financial endpoints accept an **idempotency key** so retries do not create duplicates.

## 9. Security and compliance

- Role-based access checked in the API per group, not just per user.
- Approval requirements and separation of duties for payouts and adjustments.
- Audit log for all important administrative and financial actions.
- Secrets only in server environment variables; never in client code or the repository.
- Rate limiting on auth and upload endpoints; file type and size validation.
- HTTPS everywhere; secure token storage on mobile (platform secure storage).
- Row-level security on Supabase tables as defense in depth.
- Personal data protection: collect minimum data, document retention and deletion policy.
- Legal check before any custody of funds or payment processing.

## 10. Development roadmap

Durations assume roughly one developer at steady pace; compress or extend as needed.

| Phase | Duration | Deliverables |
| --- | --- | --- |
| 0. Discovery and rules | 2 weeks | Interviews with real Equb organizers; written rules for payouts, penalties, voting, quorum, member changes; role and permission matrix; wireframes for all modules |
| 1. Foundation and database | 2 to 3 weeks | Repo structure, environments, CI, Supabase project, full ERD, migrations, seed data, auth integration, localization setup |
| 2. Backend | 7 to 8 weeks | Every module in section 3: groups, memberships, rounds, obligations, payments, penalties, payouts, ledger, expenses, reconciliation, approvals, draws, meetings, polls and rule changes, notifications, reports, search, documents, sync endpoints, audit log, permission layer, unit and API tests |
| 3. React web app | 6 to 7 weeks | Auth, dashboard, group setup and settings, members and roles, contributions, payment verification, payouts, ledger and reconciliation, reports and exports, meetings, voting, audit viewer, documents, Amharic and English |
| 4. Flutter mobile app | 6 to 7 weeks | Auth, group switcher, dashboard, contributions and evidence upload, payouts, receipts and statements, meetings and voting, search, push notifications, offline cache and sync, Amharic and English |
| 5. Integration and cross-cutting | 3 weeks | SMS gateway, scheduled jobs for reminders and penalties, PDF and Excel export polish, backup automation, accessibility and Amharic checks across both clients |
| 6. Hardening and testing | 3 to 4 weeks | Security review, load and concurrency tests, offline sync tests, bug fixing, pilot with at least one real group over two or more rounds |
| 7. Deployment and release | 2 weeks | Production setup, backup restore drill, monitoring, store submissions, documentation |

**Approximate total:** 31 to 38 weeks for a single release containing every feature. Two developers working on web and mobile in parallel could shorten Phases 3 and 4. To keep the release manageable, build each module end to end as a vertical slice (API, web, mobile, tests) and tick it off a shared feature checklist.

### 10.1 Suggested milestones

- **M1 (end of Phase 2):** Every backend module works through the API, and a complete Equb cycle runs in Swagger UI.
- **M2 (end of Phase 3):** Web app covers all web features; a treasurer can run a full round and close the group.
- **M3 (end of Phase 4):** Mobile app covers all mobile features, including offline mode and push notifications.
- **M4 (end of Phase 5):** All modules integrated, SMS and exports working, English and Amharic complete.
- **M5 (end of Phase 6):** Pilot feedback incorporated, release candidate.
- **M6 (end of Phase 7):** Production release.

## 11. Testing strategy

| Type | Focus |
| --- | --- |
| Unit tests | Obligation generation, payout calculation, status derivation, penalty rules, quorum calculation |
| API/integration tests | Permissions per role, verification and payout flows, approvals, ledger correctness, search scoping |
| Concurrency tests | Two officers verifying the same payment, double payout attempts, retries with the same idempotency key |
| Data integrity checks | Ledger balance equals sum of entries; no round with two payouts; closed rounds stay locked |
| Offline and sync tests | Queued changes apply once, stale changes are rejected, no financial approval offline |
| Localization tests | Amharic text renders in both apps and PDFs, formats follow group currency and time zone |
| Client tests | Widget tests (Flutter), component tests (React), end-to-end flows for each module |
| Security tests | Access to another group's data, token tampering, file access without permission |
| Backup and recovery | Restore from backup into a clean environment and verify data |
| User acceptance | Pilot with a real Equb group over at least two rounds |

## 12. Deployment and operations

- Environments: local, staging, production, each with separate Supabase projects and keys.
- CI runs lint, tests, and migrations check on every pull request; deploy to staging on merge, production by tagged release.
- Database migrations through Alembic; never edit production schema by hand.
- Automated daily database backups, with a documented and tested restore procedure.
- Monitoring: error tracking (Sentry), uptime checks, structured logs, alerts on failed background jobs.
- Mobile release: internal testing track first, then Play Store and App Store submissions.

## 13. Risks and mitigations

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Equb rules vary widely between groups | Rework of core logic | Make rules configurable; validate with real organizers in Phase 0; start with fixed rotation |
| Financial calculation bugs | Loss of trust, disputes | Single backend authority, decimal types, extensive tests, append-only ledger |
| Large feature surface built in one release | Delay | Build in vertical slices; track every feature on one checklist; release only when all are tested |
| Two client apps double effort | Delay | Share API contract, generate typed clients, keep mobile feature set focused |
| Duplicate or conflicting actions | Wrong balances | Idempotency keys, unique constraints, database transactions, row locking |
| Regulatory issues if funds are handled | Legal exposure | Record-only payments; legal review before any custody or payments |
| Unreliable connectivity for users | Poor experience | Light payloads, caching, retry logic; offline mode later |
| Single-developer bottleneck | Delay | Keep architecture simple, document decisions, automate CI |

## 14. Decisions and open questions

### 14.1 Decisions already made

1. Both fixed rotation and random draw are built, selectable per group.
2. Record external payments; no payment processing.
3. Users can belong to multiple groups with different roles.
4. Decimal money, database transactions, reversal-based history, explicit approvals.
5. Supabase + FastAPI rather than MySQL with self-managed auth and storage.

### 14.2 Questions to resolve in Phase 0

- Is the payout amount always the full pool, or can the organizer take a fee or the group retain a reserve?
- Are partial payments allowed, and how are they treated for lateness?
- How are penalties calculated and who approves waiving them?
- What happens if a member who already received a payout stops contributing?
- Can two people share one Equb share, or can one person hold multiple shares?
- Who is allowed to approve payouts: owner, treasurer, or both?
- Is the app a portfolio/learning project, a free tool for specific groups, or a commercial product? (This affects legal, hosting, and support requirements.)
- Which notification channels matter most to the target users: push, SMS, or both?

## 15. Definition of done

The project is complete when every feature in section 3 is implemented, tested, deployed, and backed up. A real pilot group must be able to create a group, invite and approve members, choose fixed rotation or a random draw, generate round obligations, record and verify payments, apply penalties, approve and record payouts, reconcile the cashbook, hold meetings and votes, and close the group with a final settlement, using both web and mobile. Testing must show no double payout, no ledger mismatch, and no cross-group data access.

## 16. Immediate next steps

1. Interview two or three Equb organizers and write down their actual rules.
2. Finalize the role and permission matrix and the question list in section 14.2.
3. Draw the ERD and review it against the business rules in section 7.
4. Set up the repository, Supabase project, and CI.
5. Build the backend group, membership, and round endpoints first, with tests.
