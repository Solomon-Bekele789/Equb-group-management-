# D00 Document Map and Shared Decisions

Oct 24, 2026 · @solomon

This is the entry point for the Equb project documentation. It lists every plan document, defines the reading order, explains how conflicts are resolved, and tracks shared decisions and open questions.

## 1. Document registry

| ID | Title | Purpose | Status |
| --- | --- | --- | --- |
| D00 | Document Map and Shared Decisions | Index, reading order, conflict resolution, open questions | Active |
| D01 | Agent Rules and Development Standards | Coding conventions, design tokens, typography, component specs, task workflow, definition of done | Active |
| D02 | Technology Stack and Technical Architecture Plan | Stack versions, system architecture, repo structure, dev environment, library inventory | Active |
| D03 | Backend Development Plan | Every backend module (B01–B22): endpoints, logic, permissions, errors, tests | Active |
| D04 | Web (React) Client Development Plan | Every web screen, route, component, form, data flow, state management | Active |
| D05 | Mobile (Flutter) Client Development Plan | Every mobile screen, navigation, offline architecture, push notifications, platform concerns | Active |
| D06 | Database Design and Data Management Plan | Full schema, enumerations, constraints, indexes, integrity rules, retention, backup targets | Active |
| D07 | Security and Access Control Plan | Authentication, RBAC matrix, API protection, file storage security, threat model, incident response | Active |
| D08 | Testing Strategy and Test Plan | Test types, coverage targets per module, test data strategy, CI matrix, security scenarios, acceptance criteria | Active |
| D09 | Deployment, Environments, and Operations Plan | Environments, environment variables, CI/CD pipelines, monitoring, backup procedures, secret rotation, maintenance | Active |
| D10 | Phased Implementation Roadmap | Granular phase-by-phase build order, task checklists, dependencies, milestone mapping | Active |
| — | Equb Group Management App Project Plan | High-level project overview: goals, scope, users, domain model, business rules summary, timeline | Active (overview only; D-series documents govern all technical detail) |

## 2. Supplementary files

| File | Purpose |
| --- | --- |
| `docs/open-questions.md` | Unresolved questions and decisions awaiting input (D01 §1 directs agents to write here) |
| `docs/versions.md` | Pinned dependency versions confirmed during Phase 1 (D02 §2) |
| `docs/adr/NNNN-title.md` | Architecture Decision Records for choices that affect multiple modules |
| `docs/erd/` | Generated ERD from CI (D06 §10) |
| `docs/runbooks/` | Operational runbooks: secret rotation, restore drills, incident response, hotfixes (D09 §11) |

## 3. Reading order

Read in this order before starting any work:

1. **D00** (this document) — understand the document set and conflict rules.
2. **D01** — ground rules, task workflow, conventions, and definition of done.
3. **D10** — find the current phase and what it includes.
4. **D06** — understand the data model (tables, enums, constraints).
5. **D03** — understand the backend module you are working on (endpoints, logic, errors).
6. **D07** — understand the security and permission rules that apply.
7. **D04** or **D05** — understand the client screens for the module (web or mobile, depending on the task).
8. **D02** — reference for stack versions, repo structure, and architecture decisions.
9. **D08** — understand the testing requirements for the module.
10. **D09** — reference for environment setup, CI pipelines, and deployment.

For a specific task, also read the sections of D03, D04, D05, D06, and D07 that cover the module named in the task.

## 4. Conflict resolution

When two documents disagree, trust them in this order (highest authority first):

1. **D06** — Database schema and data rules
2. **D03** — Backend behavior and business logic
3. **D07** — Security and access control
4. **D04** and **D05** — Client specifications
5. **D02** — Technology and architecture
6. **D08** — Testing strategy
7. **D09** — Deployment and operations
8. **D01** — Development standards and conventions
9. **D10** — Phase and build order
10. **D00** — Document map (this file)
11. **Master Project Plan** — High-level overview (superseded by D-series for all technical detail)

If you find a conflict: record it in `docs/open-questions.md`, follow the higher-authority document, mark the code `TODO(plan)`, and stop work on the conflicting part until it is resolved.

## 5. Relationship between the Master Project Plan and the D-series

The Master Project Plan ("Equb Group Management App Project Plan") was written first as a high-level overview. The D-series documents expand and supersede its technical sections:

| Master Plan section | Superseded by |
| --- | --- |
| §4 Architecture | D02 |
| §5 Technology stack | D02 |
| §6 Domain model | D06 |
| §7 Business rules | D03 |
| §8 API outline | D03 |
| §9 Security and compliance | D07 |
| §10 Development roadmap | D10 |
| §11 Testing strategy | D08 |
| §12 Deployment and operations | D09 |

The Master Plan remains the authoritative source for: §1 Purpose, §2 Users and roles, §3 Scope (feature list), §13 Risks and mitigations, §14 Decisions and open questions, §15 Definition of done, §16 Immediate next steps.

## 6. Architecture Decision Records (ADRs)

Decisions that affect multiple modules or change the architecture are recorded as ADRs in `docs/adr/`. Each ADR follows the format `NNNN-title.md` with sections: Status, Context, Decision, Consequences.

| ADR | Decision | Status |
| --- | --- | --- |
| ADR-001 | Monorepo with shared contracts, tokens, i18n | Decided |
| ADR-002 | Backend-only database access; RLS deny-all for clients | Decided |
| ADR-003 | Procrastinate job queue instead of Redis-based queue | Decided |
| ADR-004 | Backend-proxied file upload to private Supabase Storage | Decided |
| ADR-005 | Mobile offline: read cache plus whitelisted write queue | Decided |
| ADR-006 | SMS gateway selection | Open — decide in Phase 0 |
| ADR-007 | Mobile cache encryption approach (SQLCipher or alternative) | Open — decide in Phase 1 |
| ADR-008 | Container host for API and worker (default Fly.io) | Open — decide in Phase 1 |
| ADR-009 | Ethiopian calendar library vs in-house converter | Open — decide in Phase 1 |
| ADR-010 | Supabase region (lowest latency from Addis Ababa) | Open — decide in Phase 1 |

## 7. Change process

Any change to a D-series document follows these steps:

1. Identify which document(s) are affected.
2. Check the conflict resolution order (§4) to confirm you are changing the right document first.
3. Make the change in the highest-authority document first, then update all downstream documents in the same pull request.
4. If the change affects the data model (D06), update D03 endpoints and D04/D05 screens accordingly.
5. If the change affects permissions (D07 §3), update D03 permission annotations and D04/D05 role guards.
6. Record architectural decisions as ADRs (§6).
7. If the change cannot be resolved (ambiguous requirements, missing domain knowledge), add the question to `docs/open-questions.md` and stop work on that part.

## 8. Open questions log

Open questions are tracked in the separate file `docs/open-questions.md`. The initial questions from the Master Project Plan §14.2 have been migrated there.
