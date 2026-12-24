# Specifications: the 16 close-out documents

The project management team issued 16 close-out documents (V1.0, dated 2026-11-30, all
"proposed for approval"). This page shows what each one specifies, which work packages carry
it, and how much of it the code already does. The documents themselves are kept by the project
management team, not in this repository; cite them by number and section (for example
"Doc 03 §05").

How to read the status columns: ✅ built and tested · 🟡 partly built · ⬜ not built.
Built means merged to `main` with tests; a specification alone is not progress.

## Which source wins

When sources disagree, the higher one wins (D-048):

1. Company decisions C01–C13, each recorded as a decision file in [decisions/](decisions). All
   13 were answered by the CTO on 2026-12-15 and 2026-12-17 (D-055 to D-061); see the register below.
2. Documents 14–16 for what they own: company decisions, the API contract, hosting, the pilot.
3. Documents 01–13, each for its own page or workspace.
4. The older documents (FSD-001, HO-002, ARCH-001, GAP-HO-001) where the 16 say nothing.
5. Code defaults recorded as 🟡 Assumed decisions stay in force until a closed decision
   replaces them. Code is never changed silently to follow an unapproved proposal.

## The documents

| # | Document (reference) | What it specifies | Work packages | Backend today |
|---|---|---|---|---|
| 01 | Competitions & Events (ZS-CO-WF-001) | Domain model, lifecycles, create competition and event, sport and geography catalogue; tests T01–T08 | P5.1–P5.7 | 🟡 List, filter, details and create competitions and events over HTTP; events by local date; venue choices (P5.6, P5.8). In review (PR #14): reference data (P5.1), the D-055 model with venue and team records (P5.2), status moves with their guards and the event lead's commands (P5.3). Not yet: edits, participation, the screen endpoint |
| 02 | Fixtures & Schedule (ZS-CO-WF-002) | Fixtures, immutable revisions, change requests, review, publication, conflicts, venue confirmation, club consultation | P6.1–P6.6 | ⬜ |
| 03 | Venues & Readiness (ZS-CO-WF-003) | Organizer review, venue side, update-request lifecycle, check states, mandatory-only aggregation; tests R01–R10 | P12.1, P12.8–P12.15 | 🟡 Organizer view, update requests, review, set-up, server filters (P12.1, P12.10, P12.12, P12.13); venue side: own checklist and evidence (P12.11); no update-request lifecycle, check results or files |
| 04 | Notifications & Acknowledgments (ZS-CO-WF-004) | Notices, delivery attempts, acknowledgment per revision, preferences, reminders and escalation; tests N01–N10 | P7.1–P7.5 | 🟡 Notices, inbox, read versus acknowledged, unread badge, bell, email copies off (P7.1–P7.4, D-054); reminders, escalation and preferences ⬜ (P7.5, D-059) |
| 05 | Action Center & Priority Rules (ZS-CO-WF-005) | Obligations from source events, priority Critical/High/Normal/Info, ordering, reassignment, escalation; tests A01–A08 | P8.1–P8.5 | ⬜ |
| 06 | Overview & KPI Definitions (ZS-CO-WF-006) | KPIs K01–K05 with exact formulas, panels, search, freshness, performance targets; tests T01–T06 | P9.1–P9.3, P10 | ⬜ |
| 07 | Event-Day Coordination (ZS-CO-WF-007) | Coordination session, run-of-show milestones, exceptions, decisions, close-out; tests ED-01–ED-08 | P12.2 | ⬜ |
| 08 | Team & Access, Role Catalogue (ZS-CO-WF-008) | 11 customer roles, capability and delegation matrix, grant lifecycle, ownership transfer; tests A01–A08 | P12.3 (and the P3 role seed) | 🟡 The 11 roles, delegation, owners and ownership transfer, step-up, second-owner approval, access requests, 72-hour invitations with several roles and resend (P12.3, D-058); scoped and temporary grants ⏸ (P12.17) |
| 09 | Venue Operator Workspace, Dashboard 14 (ZS-CO-WF-009) | Venue's assigned events, allocation responses (Confirmed / Conflict reported / Unable to verify); tests V09-01–V09-07 | P6.6, P12.5, P12.11 | 🟡 Venue Readiness screen: own events, checklists, update requests, evidence (P12.11); no allocation responses (P6.6) |
| 10 | Team / Club Workspace, Dashboard 15 (ZS-CO-WF-010) | Club's fixtures, consultation responses (Available / Constraint reported / Unable to verify), club change requests; tests C10-01–C10-07 | P6.6, P12.5 | ⬜ |
| 11 | Reports & Analytics, Dashboard 08 (ZS-CO-WF-011) | Three reports (R01 publication register, R02 obligations snapshot, R03 event close-out), saved filters, CSV export jobs; tests RP-01–RP-06 | P12.4 | ⬜ |
| 12 | Internal Administration, Dashboard 16 (ZS-CO-WF-012) | Separate staff realm with MFA, 5 staff roles, time-limited approved access, support cases, incidents, staff audit; tests SA-01–SA-08 | P12.6 | ⬜ (operator commands only) |
| 13 | Organization Settings (ZS-CO-WF-013) | Display name, contact email, default display time zone and date format, conflict-safe save; tests ST-01–ST-06 | P12.7 (Settings part) | ⬜ |
| 14 | Company Decisions & API Contract Freeze (ZS-CO-DEC-014) | Decisions C01–C13, proposed lifecycles, minimum create fields, 26-sport seed, contract-freeze gates A–D, branch-protection policy | P0.9, P5.1, P11.7 | 🟡 `openapi.yaml` is generated and checked in CI, not frozen. The decisions are answered (D-055 to D-061); the CTO corrected the seed to 24 sports |
| 15 | Hosting & Production Readiness (ZS-CO-INF-015) | Cloud architecture (AWS proposed), environments, migrations, live updates, backups, targets, monitoring; gates INF-01–INF-07 | P10.3, P10.4, P11.2–P11.6, P12.8 | ⬜ (Docker stack is the interim staging, D-021) |
| 16 | Pilot Acceptance & Release (ZS-CO-PIL-016) | Pilot size, data handling, providers, 8-step rehearsal, gates PIL-01–PIL-07, GO / NO-GO flow | P11.1, P11.8, P7.2 (email), P12.8 | ⬜ |

Document 16 ends the series: no more Phase 1 specifications are planned unless the page
reconciliation (PIL-01, C13) finds a specific unmet requirement.

## Pages and the documents behind them

| Page or workspace | Specified by | Phase | Backend |
|---|---|---|---|
| Overview | 06 | P9 | ⬜ |
| Action Center | 05 | P8 | ⬜ |
| Competitions & Events | 01 | P5 | 🟡 "Create Competition" (name, sport) and "Create Event" save; the directory waits for the P5.7 screen endpoint |
| Fixtures & Schedule | 02 | P6 | ⬜ |
| Venues & Readiness | 03 | P12.1, P12.9–P12.15 | 🟡 live for viewing and requesting updates |
| Event-Day Coordination | 07 | P12.2 | 🟡 events, readiness and decisions from the readiness data; run of show and exceptions ⬜ |
| Participating Organizations | Partly: 01 (venue and team references), 08 (sharing), 10 | P12.3 | 🟡 venue organizations from the readiness data; clubs, invitations ⬜ **not fully specified** |
| Reports & Analytics | 11 | P12.4 | ⬜ |
| Team & Access | 08 | P12.16, P12.3 | 🟡 live: members, invitations, role changes, ending access (P12.16); 11 roles, access requests, ownership transfer and step-up (P12.3); scoped grants ⏸ (P12.17) |
| Content & Resources | — | — | **Removed from Phase 1** (D-061) |
| Communications | 04 (bell and notification center only) | P7 | **Standalone page removed** (D-061); the bell stays |
| Sponsorships & Partners | — | — | **Removed from Phase 1** (D-061) |
| Settings | 13 (organization settings only) | P12.7 | ⬜ essential Settings kept (D-061) |
| Documents, Help | — | — | **Removed** (D-061); evidence and report downloads stay, Help becomes a "Contact support" link |
| Venue workspace (Dashboard 14) | 03, 09 | P12.5, P12.11 | 🟡 Venue Readiness page live (P12.11) |
| Club / Team workspace (Dashboard 15) | 10 | P12.5 | ⬜ |
| Internal Administration (Dashboard 16) | 12 | P12.6 | ⬜ |
| Notifications bell (shell) | 04 | P7 | 🟡 live in the Organizer and Venue workspaces (P7.1–P7.4) |
| Results & Standings, Compliance, Media, Sports Hub | — | — | **Deferred** (D-061) |

C13 is answered (D-061): the removed and deferred pages are hidden from navigation, search and
direct links, and get no backend.

## Company decisions C01–C13

Document 14 replaces the older gap IDs with one register. The CTO answered all 13 in two documents,
kept by the project management team: the **decision response of 2026-12-15** (C01, C02, C06, C08,
C13) and the **outstanding decisions directive of 2026-12-17** (C03, C04, C05, C07, C09–C12).
Engineering builds on them now, on synthetic data. Each closes formally only when its owner records
ratification, evidence, version and date in the Doc 14 ledger; the last column is what is still
missing for that.

| ID | Question | Answer (decision file) | Code today | Still needed from the owner |
|---|---|---|---|---|
| C01 | Competition, event and fixture model; lifecycles; reference-only parties | Competition → Event → Fixture, no edition; decided lifecycles; dates (D-055) | D-047 subset until P5.2, P5.3 | Founder/Product ratification |
| C02 | Sports, countries, regions, create fields | 24 sport keys; ISO 3166, UN M49; US / California only; name, sport, country, zone (D-055) | Free sport code, 6 regions until P5.1 | Ratification |
| C03 | Role catalogue and who may assign roles | Doc 08's 11 roles, delegation limits, ownership, linking, 72-hour invitations, Individual account only (D-058; migration in D-062) | Built in P12.3 (2026-12-22) except scoped grants (P12.17) and Individual account only (kept by choice) | Security + Product sign the role-to-permission matrix |
| C04 | The API contract | Generated OpenAPI is the only contract; freeze the exact artifact (D-060) | `openapi.yaml` generated and diffed in CI (D-019) | Architect + Security sign the artifact (P11.7) |
| C05 | Repository protection | Protect `main` and release branches now (D-060) | Not enforced (P0.9) | IT names an administrator and a backup and applies the rules |
| C06 | Fixture approvals, conflicts, readiness rules | Independent approval, venue confirmation, consultation deadlines, conflict rules with 15-min buffer; Doc 03 states, templates, 4 pilot checks, terminal + 24 h history (D-056) | No fixtures; 4 check states (D-047, D-049) until P6, P12.15 | Ratification |
| C07 | Notification and email policy | In-app authoritative; trigger table; receipt deadlines; SES (D-059) | D-054 defaults; email off | IT: sender domain, SPF/DKIM/DMARC, SES production access |
| C08 | Priorities, KPIs, event day | Doc 05 rules; K01–K05; severity targets; event lead records actual start and end; duty roster (D-057) | Not built (P8, P9, P12.2) | Ratification |
| C09 | Pilot | 1 organizer, 1 venue, 2 clubs, basketball or soccer, US / California, adults (D-060) | Golden event (synthetic) | Leadership: real organizations, people, dates, scorecard |
| C10 | Hosting | AWS ECS Fargate + RDS PostgreSQL 16 Multi-AZ, us-west-2 first; Doc 15 targets (D-060) | Docker stack (D-021) | IT + Finance: account, region decision, quote, monthly ceiling |
| C11 | Privacy, retention, security testing | Adults only, minimal data; configurable retention, legal holds, purge; ASVS L2 + pen test (D-060) | No real personal data; no retention jobs (P11.9) | Legal signs periods and contracts; Security appoints the pen-test provider |
| C12 | Files, scanning, SSO | Private S3 + GuardDuty, fail closed, switch off until tested; SSO deferred (D-060) | No uploads (P12.8) | IT + Security: region, contracts, scan tests |
| C13 | Page scope | 12 features removed, 4 deferred, essential Settings kept (D-061) | Placeholders and "not available" pages | Product maps the 21 page records to the approved destinations |

Engineering defaults for the details the answers leave open: D-062. Order of work: D-063.

## Conflicts to resolve

The table compares the code today with the documents. Every row is now decided (2026-12-18); the
code changes in the listed work package, with an upgrade migration where data exists (D-046).

| # | Topic | Code today | Decided | Decision → work package |
|---|---|---|---|---|
| 1 | Hierarchy | Competition → Event; no fixtures yet | Competition → Event → Fixture; no edition level | D-055 → P5.2, P6.1 |
| 2 | Competition states | `planned`, `active`, `completed`, `cancelled` | Draft → Active / Canceled; Active → Completed / Canceled; Completed, Canceled → Archived | D-055 → P5.3 (👀 PR #14) |
| 3 | Event states | `scheduled`, `completed`, `cancelled` | Draft → Scheduled / Canceled; Scheduled → In progress / Canceled; In progress → Completed / Abandoned | D-055 → P5.3 (👀 PR #14) |
| 4 | Venue placement | One venue organization per event | Allocation per fixture on a venue resource; reference-only venues and teams allowed | D-055, D-056, D-062 → P5.2, P6.1 |
| 5 | Sports | Free code (`football`) | Exactly 24 keys (`BASKETBALL`, `SOCCER`, `AM_FOOTBALL`…) | D-055 → P5.1 |
| 6 | Regions | 6 fixed values on `Event`; the page groups them into 4 | UN M49 from the ISO 3166 country; versioned imports | D-055 → P5.1 |
| 7 | Minimum fields for a draft competition | Name and sport | Name, sport, country, IANA zone; dates required for Active | D-055 → P5.4 |
| 8 | Readiness check states | 4: `open`, `submitted`, `accepted`, `changes_requested` | Doc 03's six states plus Pass / Fail / Not assessed | D-056 → P12.15 |
| 9 | Update requests | One record, no states, no due time | Doc 03 lifecycle (Open → Acknowledged → Responded → Closed, or Withdrawn) | D-056 → P12.15 |
| 10 | Readiness status | Ready / Pending review / Needs attention over all shared checks | Mandatory shared checks only (Doc 03) | D-056 → P12.15 |
| 11 | Roles | Doc 08's 11 roles (P12.3) | Doc 08's 11 roles; migration mapping in D-062 | D-058 → P12.3 ✅ |
| 12 | Individual | A workspace (D-024) | Account level only | Kept by choice (2026-12-22): the workspace and sign-in tile stay until a product decision (D-058 update) |
| 13 | Invitation lifetime | 72 hours, resend revokes the earlier link (P12.3) | 72 hours | D-058 → P12.3 ✅ |
| 14 | Speed targets | ARCH: Overview 300 ms, search 800 ms, live 3 s | Doc 15: Overview p95 ≤ 2 s, search p95 ≤ 500 ms, update ≤ 10 s | D-060 → P9, P10 exit criteria |
| 15 | Recovery targets | ARCH: RPO 5 min, RTO 60 min | PITR RPO ≤ 5 min / RTO ≤ 2 h in one region | D-060 → P11.3 |
| 16 | Pilot load | ARCH: 25 live events, 20,000 subscriptions, 500 events/s | 50 users, 10 req/s, 30/s bursts for 5 min, 2-hour soak | D-060 → P11.2 |
| 17 | Stale edits | `409 version_conflict`, version sent in the body (D-015) | 409 or 412 with ETag / If-Match (Docs 02–13) | P5.4 adds ETag (D-015) |
| 18 | Staff access | Django admin off (D-043), operator commands | Separate staff realm, MFA, 5 staff roles, case-based grants ≤ 60 min | D-058 → P12.6 |
| 19 | Status labels on the pages | Backend: competition `planned/active/completed/cancelled`, event `scheduled/completed/cancelled` | The page follows D-055's lifecycles | D-055 → P5.3 (👀 PR #14), then the page (P5.7) |
| 20 | Competition and event dates | `Competition` has no dates or country; `Event` has a start only | Competition local start and end dates; event actual start and end recorded by the event lead | D-055, D-057 → P5.2, P5.3 (👀 PR #14) |

## Document tests and where they run

Several documents reuse the same short IDs (T01 is in Docs 01 and 06; A01 in Docs 05 and 08).
In test docstrings, always prefix the document: `"""P5.3 / Doc01-T02: illegal transitions fail."""`.

| Document tests | Work packages | Covered today |
|---|---|---|
| Doc 01 T01–T08 | P5 (T03 and T05 also P6) | — |
| Doc 02 scenarios (§08) | P6 | — |
| Doc 03 R01–R10 | P12.1, P12.9–P12.15, P12.8 | R01 (private checks never reach the organizer) and part of R10 (overdue checks counted): `backend/readiness/tests/test_readiness.py` |
| Doc 04 N01–N10 | P7 | — |
| Doc 05 A01–A08 | P8 | — |
| Doc 06 T01–T06 | P9, P10 | — |
| Doc 07 ED-01–ED-08 | P12.2 | — |
| Doc 08 A01–A08 | P12.3 (A02 isolation and A06 revocation partly P3) | A02 (isolation): `backend/access/tests/test_permission_matrix.py`; delegation, step-up, second owner, access requests and ownership: `backend/organizations/tests/test_delegation.py`; part of A06 (a removed member is locked out on the next request, P2); scoped grants with P12.17 |
| Doc 09 V09-01–V09-07, Doc 10 C10-01–C10-07 | P6.6, P12.5 | — |
| Doc 11 RP-01–RP-06 | P12.4 | — |
| Doc 12 SA-01–SA-08 | P12.6 | — |
| Doc 13 ST-01–ST-06 | P12.7 | — |
| Doc 15 INF-01–INF-07 | P11 | — |
| Doc 16 PIL-01–PIL-07 and the 8-step rehearsal | P11.8 ([golden-event.md](golden-event.md)) | — |

Current status, priorities and owners: [STATUS.md](STATUS.md). Work package details:
[roadmap/](roadmap).
