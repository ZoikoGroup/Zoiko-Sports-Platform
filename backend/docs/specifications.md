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

1. Company decisions C01–C13 once closed, each recorded as a decision file in [decisions/](decisions).
2. Documents 14–16 for what they own: company decisions, the API contract, hosting, the pilot.
3. Documents 01–13, each for its own page or workspace.
4. The older documents (FSD-001, HO-002, ARCH-001, GAP-HO-001) where the 16 say nothing.
5. Code defaults recorded as 🟡 Assumed decisions stay in force until a closed decision
   replaces them. Code is never changed silently to follow an unapproved proposal.

## The documents

| # | Document (reference) | What it specifies | Work packages | Backend today |
|---|---|---|---|---|
| 01 | Competitions & Events (ZS-CO-WF-001) | Domain model, lifecycles, create competition and event, sport and geography catalogue; tests T01–T08 | P5.1–P5.7 | 🟡 `Competition` and `Event` subset (D-047); list and create competitions and events over HTTP (P5.6 first slice, `4fc0f2c`); no edits, transitions, participation or reference data |
| 02 | Fixtures & Schedule (ZS-CO-WF-002) | Fixtures, immutable revisions, change requests, review, publication, conflicts, venue confirmation, club consultation | P6.1–P6.6 | ⬜ |
| 03 | Venues & Readiness (ZS-CO-WF-003) | Organizer review, venue side, update-request lifecycle, check states, mandatory-only aggregation; tests R01–R10 | P12.1, P12.8–P12.15 | 🟡 Organizer view and update requests (P12.1) |
| 04 | Notifications & Acknowledgments (ZS-CO-WF-004) | Notices, delivery attempts, acknowledgment per revision, preferences, reminders and escalation; tests N01–N10 | P7.1–P7.5 | ⬜ (activity feed only) |
| 05 | Action Center & Priority Rules (ZS-CO-WF-005) | Obligations from source events, priority Critical/High/Normal/Info, ordering, reassignment, escalation; tests A01–A08 | P8.1–P8.5 | ⬜ |
| 06 | Overview & KPI Definitions (ZS-CO-WF-006) | KPIs K01–K05 with exact formulas, panels, search, freshness, performance targets; tests T01–T06 | P9.1–P9.3, P10 | ⬜ |
| 07 | Event-Day Coordination (ZS-CO-WF-007) | Coordination session, run-of-show milestones, exceptions, decisions, close-out; tests ED-01–ED-08 | P12.2 | ⬜ |
| 08 | Team & Access, Role Catalogue (ZS-CO-WF-008) | 11 customer roles, capability and delegation matrix, grant lifecycle, ownership transfer; tests A01–A08 | P12.3 (and the P3 role seed) | 🟡 Memberships, invitations, permission engine, 7 seed roles (P2, P3); no Team & Access API |
| 09 | Venue Operator Workspace, Dashboard 14 (ZS-CO-WF-009) | Venue's assigned events, allocation responses (Confirmed / Conflict reported / Unable to verify); tests V09-01–V09-07 | P6.6, P12.5, P12.11 | ⬜ |
| 10 | Team / Club Workspace, Dashboard 15 (ZS-CO-WF-010) | Club's fixtures, consultation responses (Available / Constraint reported / Unable to verify), club change requests; tests C10-01–C10-07 | P6.6, P12.5 | ⬜ |
| 11 | Reports & Analytics, Dashboard 08 (ZS-CO-WF-011) | Three reports (R01 publication register, R02 obligations snapshot, R03 event close-out), saved filters, CSV export jobs; tests RP-01–RP-06 | P12.4 | ⬜ |
| 12 | Internal Administration, Dashboard 16 (ZS-CO-WF-012) | Separate staff realm with MFA, 5 staff roles, time-limited approved access, support cases, incidents, staff audit; tests SA-01–SA-08 | P12.6 | ⬜ (operator commands only) |
| 13 | Organization Settings (ZS-CO-WF-013) | Display name, contact email, default display time zone and date format, conflict-safe save; tests ST-01–ST-06 | P12.7 (Settings part) | ⬜ |
| 14 | Company Decisions & API Contract Freeze (ZS-CO-DEC-014) | Decisions C01–C13, proposed lifecycles, minimum create fields, 26-sport seed, contract-freeze gates A–D, branch-protection policy | P0.9, P5.1, P11.7 | 🟡 `openapi.yaml` is generated and checked in CI, not frozen |
| 15 | Hosting & Production Readiness (ZS-CO-INF-015) | Cloud architecture (AWS proposed), environments, migrations, live updates, backups, targets, monitoring; gates INF-01–INF-07 | P10.3, P10.4, P11.2–P11.6, P12.8 | ⬜ (Docker stack is the interim staging, D-021) |
| 16 | Pilot Acceptance & Release (ZS-CO-PIL-016) | Pilot size, data handling, providers, 8-step rehearsal, gates PIL-01–PIL-07, GO / NO-GO flow | P11.1, P11.8, P7.2 (email), P12.8 | ⬜ |

Document 16 ends the series: no more Phase 1 specifications are planned unless the page
reconciliation (PIL-01, C13) finds a specific unmet requirement.

## Pages and the documents behind them

| Page or workspace | Specified by | Phase | Backend |
|---|---|---|---|
| Overview | 06 | P9 | ⬜ |
| Action Center | 05 | P8 | ⬜ |
| Competitions & Events | 01 | P5 | 🟡 "Create Competition" saves (name, sport); directory and "Create Event" not connected |
| Fixtures & Schedule | 02 | P6 | ⬜ |
| Venues & Readiness | 03 | P12.1, P12.9–P12.15 | 🟡 live for viewing and requesting updates |
| Event-Day Coordination | 07 | P12.2 | 🟡 events, readiness and decisions from the readiness data; run of show and exceptions ⬜ |
| Participating Organizations | Partly: 01 (venue and team references), 08 (sharing), 10 | P12.3 | 🟡 venue organizations from the readiness data; clubs, invitations ⬜ **not fully specified** |
| Reports & Analytics | 11 | P12.4 | ⬜ |
| Team & Access | 08 | P12.3 | 🟡 invitations and memberships exist; no management API |
| Content & Resources | — | — | **No specification** |
| Communications | Only delivery tracking (04) | — | **No specification for sending notices** |
| Sponsorships & Partners | — | — | **No specification** (outside Phase 1 per FSD) |
| Settings | 13 (organization settings only) | P12.7 | ⬜ |
| Documents, Help | — | P12.7 | **No specification** |
| Venue workspace (Dashboard 14) | 03, 09 | P12.5, P12.11 | ⬜ |
| Club / Team workspace (Dashboard 15) | 10 | P12.5 | ⬜ |
| Internal Administration (Dashboard 16) | 12 | P12.6 | ⬜ |
| Notifications bell (shell) | 04 | P7 | ⬜ |

The pages marked **No specification** stay disabled until C13 (page reconciliation) either drops
them from Phase 1 or the project management team specifies them.

## Company decisions C01–C13

Document 14 replaces the older gap IDs with one register. Until a decision closes, the
default in the last column is what the code uses.

| ID | Owner | Question | Older IDs | Blocks | Default in use |
|---|---|---|---|---|---|
| C01 | Product | Competition, edition, event and fixture model; lifecycles; registered versus reference-only venues and teams | GD3, K3 | P5.2–P5.5, P6.1 | D-047 |
| C02 | Product | Sports list, countries and regions, create-competition fields | P5 "sports list" | P5.1, P5.4 | Sport is a free code; 6 fixed regions |
| C03 | Security | Customer role catalogue (Doc 08's 11 roles) and who may assign them | GP1, GP2, K7 | P12.3; every new permission | D-039 (7 roles) |
| C04 | Architect | Adopt the generated OpenAPI as the frozen contract | — | P11.7 | `openapi.yaml` regenerated and diffed in CI (D-019) |
| C05 | IT | Name a repository administrator; protect `main` | — | P0.9 | D-007, D-013 (not yet enforced) |
| C06 | Product | Fixture change, venue confirmation, consultation and readiness review policies | K4, K5, D08 | P6.2–P6.6, P12.10–P12.15 | D-047 (4 check states) |
| C07 | IT + Product | Email provider and notification policy | GI2, GB3, GB6 | P7.2, P7.5 | Console email backend; no notices |
| C08 | Product | Action priority rules and KPI definitions | GB4, KPI definitions | P8.5, P9.1 | — |
| C09 | Leadership | Pilot participants, dates, capacity, success measures | — | P11.2, P11.8 | Golden event (synthetic) |
| C10 | IT + Leadership | Hosting provider, region, budget, availability and recovery targets | GI5 | P11.3, P11.5, P11.6 | Docker stack (D-021) |
| C11 | Legal + Security | Privacy, retention, data location, penetration test | D09 | P11.1, P12.4, P12.8 | No real personal data anywhere |
| C12 | IT + Security | Corporate sign-in (SSO), file storage, malware scanning | GI3 | P12.8, P12.6 (MFA), sign-in providers | Providers listed but not connected; no uploads |
| C13 | Product + Design | Reconcile the 21 built Organizer routes with the approved pages and Docs 01–13 | K2 | P12.7, pages without a specification | — |

Each closes only when its owner records the decision, evidence, version and date (Doc 14 §09).
Record it here as a decision file that names the C-ID.

### Questions for the Product team, in the order the backend needs them

Each question has the options from the documents and the proposal the code would follow.
Answers P-1 to P-3 unblock Stages 2 and 3 of the order in [STATUS.md](STATUS.md).

| # | Decision | Question | Options | Proposal |
|---|---|---|---|---|
| P-1 | C01 | Is there an edition (season) level between competition and event? | Doc 01: Competition → Edition → Event → Fixture. Doc 14: Competition → Event → Fixture | Doc 14 (simpler); add editions later if needed |
| | C01 | Which states do competitions and events have? | Doc 01: Draft, Active, Closed, Archived, Canceled / Draft, Planned, In progress, Completed, Canceled, Abandoned. Doc 14: Draft, Active, Completed, Archived / Draft, Scheduled, In progress, Completed | Doc 14, plus Canceled; the pages' labels follow it (conflict 19) |
| | C01 | Can a venue or team exist as a record with no account (reference only), later linked to a real organization? | Yes / no | Yes: needed for "Add Organization" and fixtures' home and away teams |
| | C01 | Does a competition have start and end dates, and may they be "to be decided" in draft? | Yes / no | Yes, optional in draft (conflict 20; Overview trends need them) |
| P-2 | C02 | Which sports list and keys? | Doc 01: about 50 slugs. Doc 14: 26 keys | Doc 14's 26; basketball and soccer enabled for the pilot |
| | C02 | Which countries and regions? | ISO 3166 countries, UN M49 regions | As proposed; which countries are enabled for the pilot? |
| | C02 | What must "Create Competition" ask for? | Doc 01: name and sport. Doc 14: also country and time zone | Doc 14 |
| P-3 | C06 | Who approves a fixture publication or change? | Independent organizer approval; no self-approval | As proposed |
| | C06 | Must the venue confirm a new or changed allocation, and must clubs be consulted before material changes? Is a club's answer mandatory? | Yes / no for each | Venue confirmation yes; club consultation yes, answer not mandatory |
| | C06 | Who defines a venue's readiness checklist, which items are standard, and does the venue choose what to share? | Organizer template, venue, or both | Versioned organizer templates per sport; venue marks items shared |
| | C06 | Which readiness check states? | Today 4; Doc 03: 6 states plus a result (Pass / Fail / Not assessed) | Doc 03 |
| P-4 | C08 | Priority rules for Action Centre items, due-time sources, escalation, manual override | Doc 05 proposals | Doc 05; manual override off in the pilot |
| | C08 | Approve KPIs K01–K05, the 7-day window, and the event-day severity scale | Doc 06, Doc 07 | As documented |
| P-5 | C13 | Which of the 21 Organizer pages stay in Phase 1, and what do these features do: Import Schedule, Sync Calendar, Team Chat, Export Directory, participant contacts and reviews, Upload Documents, Send Communication? | Specify or drop | Drop from Phase 1 unless specified |
| P-6 | — | How long does a finished event stay in the readiness queue? | Any duration | 24 hours after start |

## Conflicts to resolve

The table compares the code today with the documents. No row changes code until its decision closes.

| # | Topic | Code today | Documents | Decision → work package |
|---|---|---|---|---|
| 1 | Hierarchy | Competition → Event; no fixtures yet | Doc 01: Competition → Season/edition → Event → Fixture, standalone events allowed. Doc 14: no edition level | C01 → P5.2 |
| 2 | Competition states | `planned`, `active`, `completed`, `cancelled` | Doc 01: Draft → Active → Closed → Archived, plus Canceled. Doc 14: Draft → Active → Completed → Archived | C01 → P5.3 |
| 3 | Event states | `scheduled`, `completed`, `cancelled` | Doc 01: Draft → Planned → In progress → Completed, plus Canceled and Abandoned. Doc 14: Draft → Scheduled → In progress → Completed | C01 → P5.3 |
| 4 | Venue placement | One venue organization per event | Doc 01: venue per fixture; a venue or team may be a reference-only record with no login | C01 → P5.2, P6.1 |
| 5 | Sports | Free code (`football`) | Doc 01: about 50 slugs (`american-football`). Doc 14: 26 keys (`AM_FOOTBALL`), Pickleball added | C02 → P5.1 |
| 6 | Regions | 6 fixed values on `Event`; the page groups them into 4 | UN M49 regions and ISO 3166 countries, versioned; region filters never grant access | C02 → P5.1 |
| 7 | Minimum fields for a draft competition | Name and sport (seed only) | Doc 01: name and sport. Doc 14: also country and IANA time zone | C02 → P5.4 |
| 8 | Readiness check states | 4: `open`, `submitted`, `accepted`, `changes_requested` | Doc 03: Not started, In progress, Submitted, Changes requested, Accepted, Not applicable, plus a separate result (Pass / Fail / Not assessed) | C06 → P12.15 |
| 9 | Update requests | One record, no states, no due time | Doc 03: Open → Acknowledged → Responded → Closed, or Withdrawn; due time required | C06 → P12.15, P12.11 |
| 10 | Readiness status | Ready / Pending review / Needs attention over all shared checks | Doc 03: mandatory shared checks only; Evidence complete, Attention required, Not assessed, Unknown, Stale | C06 → P12.15 |
| 11 | Roles | 7 seed roles (D-039) | Doc 08: 11 roles (ORG_OWNER, ACCESS_ADMIN, ORG_VIEWER, COMP_MANAGER, SCHEDULE_REVIEWER, EVENT_LEAD, VENUE_LEAD, VENUE_CONTRIBUTOR, READINESS_REVIEWER, TEAM_COORDINATOR, EVENT_PARTICIPANT) | C03 → P12.3 |
| 12 | Individual | A workspace (D-024) | Doc 08: account only, no workspace | C03 → P12.3 |
| 13 | Invitation lifetime | 7 days (D-026) | Doc 08: 72 hours | C03 → P12.3 |
| 14 | Speed targets | ARCH: Overview 300 ms, search 800 ms, live 3 s | Docs 06 and 15: Overview p95 ≤ 2 s end to end, search p95 ≤ 500 ms, update visible ≤ 10 s | C08 → P9, P10 exit criteria |
| 15 | Recovery targets | ARCH: RPO 5 min, RTO 60 min | Doc 15: RPO ≤ 5 min, RTO ≤ 2 h in one region; regional targets only after a drill | C10 → P11.3 |
| 16 | Pilot load | ARCH: 25 live events, 20,000 subscriptions, 500 events/s | Doc 15: 50 users, 10 requests/s, 30/s bursts for 5 min, 2-hour soak | C09 → P11.2 |
| 17 | Stale edits | `409 version_conflict`, version sent in the body (D-015) | Docs 02–13: 409 or 412 with ETag / If-Match | P5.4 adds ETag (already planned in D-015) |
| 18 | Staff access | Django admin off (D-043), operator commands | Doc 12: separate staff realm with MFA, 5 staff roles, time-limited approved access | C12 → P12.6 |
| 19 | Status labels on the pages | Backend: competition `planned/active/completed/cancelled`, event `scheduled/completed/cancelled` | Frontend Competitions page: competition `draft/scheduled/preparing/active/completed`, event `confirmed/planning/draft` (built from the design, before Docs 01 and 14) | C01 → P5.3; the page follows the closed lifecycle, mapped in `organizerApi.ts` |
| 20 | Competition and event dates | `Competition` has no dates or country; `Event` has a start only | Overview and Competitions pages show start and end dates and monthly trends; Doc 01 has dates and "to be decided" in draft; Doc 14 adds country | C01, C02 → P5.2 |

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
| Doc 08 A01–A08 | P12.3 (A02 isolation and A06 revocation partly P3) | Part of A02 (isolation): `backend/access/tests/test_permission_matrix.py`; part of A06 (a removed member is locked out on the next request, P2) |
| Doc 09 V09-01–V09-07, Doc 10 C10-01–C10-07 | P6.6, P12.5 | — |
| Doc 11 RP-01–RP-06 | P12.4 | — |
| Doc 12 SA-01–SA-08 | P12.6 | — |
| Doc 13 ST-01–ST-06 | P12.7 | — |
| Doc 15 INF-01–INF-07 | P11 | — |
| Doc 16 PIL-01–PIL-07 and the 8-step rehearsal | P11.8 ([golden-event.md](golden-event.md)) | — |

Current status, priorities and owners: [STATUS.md](STATUS.md). Work package details:
[roadmap/](roadmap).
