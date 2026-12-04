# Status

Updated 2026-12-04:
- `main` = `4adf889` (PR #8).
- Branch `vivekkumar` = `04bbbfd`: the Venues & Readiness page refinements (frontend, browser tests, docs). CI is green; no pull request yet.
- 16 close-out documents mapped to the tracker ([specifications.md](specifications.md)).

## In one paragraph

P0–P4, the database integrity rules (D-046) and venue readiness (P12.1) are merged. **The
Venues & Readiness page is the first Organizer page on live data**: 2 of the 13 entries in
`frontend/src/features/organizer/api/endpoints.ts` are connected. On 2026-11-30 the project
management team issued 16 close-out documents covering every remaining Phase 1 page, the
company decisions (C01–C13), hosting and the pilot. They are now the specification baseline
(D-048). Each phase file cites the document sections it implements. Six work packages were
added for work the documents introduce (P6.6, P7.5, P8.5, P11.7, P11.8, P12.15), so Phase 1 now
has 91 work packages. All 16 documents are still "proposed for approval" and **none of C01–C13
is closed**. The code keeps its documented defaults until each decision closes;
[specifications.md](specifications.md) lists the 18 places where documents and code disagree.

## Built versus specified

| | Built (merged, tested) | Specified by the 16 documents | Not specified anywhere |
|---|---|---|---|
| Backend work packages (Phase 1) | 38 of 91: foundation, sign-in, organizations, permissions, audit, outbox, activity, venue readiness (organizer side) | Nearly all of the other 53. Exceptions: Documents and Help in P12.7, and the Participating Organizations part of P12.3 | Communications (sending), Content & Resources, Sponsorships & Partners, Documents, Help |
| API | 19 paths in the contract plus 2 health probes ([architecture.md](architecture.md)) | Competitions, fixtures, notifications, actions, overview, search, event day, team & access, reports, workspaces, staff console, settings | — |
| Pages on live data | 1 of 13 Organizer pages (Venues & Readiness, viewing and requesting updates) | 9 more Organizer pages (Participating Organizations only partly) + Venue, Club/Team and Internal Administration workspaces | 3 Organizer pages: Content & Resources, Communications, Sponsorships & Partners |

## Implementation priorities

In dependency order. Each item needs only the items above it and the decision named.

**Now: no company decision needed**

1. Open the pull request for `04bbbfd` (Venues & Readiness refinements).
2. **P12.10** organizer review and **P12.11** venue access to its own readiness (domain track A).
3. **P11.7** contract freeze, gates A and C: export the contract with its SHA and add a compatibility check to CI (platform track B, can start now).
4. **P7.1** notification tables and **P8.1** work-item store, against the documented formats (track B; D-035).
5. Preparation for **P11.4** (monitoring) and **P11.2** (load-test scripts at Doc 15's envelope).

**After C01 and C02** (model, lifecycles, sports and regions)

6. **P5.1–P5.7** Competitions & Events, then **P12.12** checklist set-up (also needs C06).

**After C06** (fixture and readiness policies)

7. **P6.1–P6.6** Fixtures, approvals, venue confirmation and club consultation.
8. **P12.15** readiness aligned with Doc 03; then **P12.5** Venue and Club workspaces.

**After C03, C07 and C08** (roles, email, priority and KPI rules)

9. **P12.3** Team & Access on the 11 roles; **P7.2–P7.5** notifications; **P8.2–P8.5** Action Centre; **P9** Overview and search; **P12.2** event day; **P12.4** reports; **P12.7** settings.

**After C10, C11 and C12** (hosting, legal, files and MFA)

10. **P10**, **P11.1–P11.6**, **P12.6** staff console, **P12.8** evidence files.
11. **P11.8** pilot rehearsal and GO / NO-GO (C09).

## Who is doing what

Each developer edits only their own line. A and B are the two tracks in D-034; names are added
when assigned.

- **Developer A (domain track):** Now: P12.1 refinements (`04bbbfd`, awaiting PR) · Next: P12.10, P12.11, then P5.1 · Blocked: C01, C02 (P5); C06 (P6, P12.12, P12.15)
- **Developer B (platform track):** Now: P4 done · Next: P11.7 gates A and C, P7.1 (if D-035 is approved), P11 preparation · Blocked: C07 (email), C10 (hosting)

## Waiting on people outside the code

The company decisions from Document 14. Owners are proposed by function; Leadership names the
people. Details and defaults: [specifications.md](specifications.md).

| Decision | Owner | Blocks |
|---|---|---|
| C01 Competition / edition / event / fixture model and lifecycles | Product | P5.2–P5.5, P6.1 |
| C02 Sports list, countries and regions, create fields | Product | P5.1, P5.4 |
| C03 Role catalogue (Doc 08's 11 roles); Individual; invitation lifetime | Security | P12.3 |
| C04 Freeze the generated OpenAPI | Architect | P11.7 sign-off |
| C05 Repository administrator; protect `main` | IT | P0.9 |
| C06 Fixture change, venue confirmation, consultation and readiness policies | Product | P6, P12.12, P12.15 |
| C07 Email provider and notification policy | IT + Product | P7.2, P7.5 |
| C08 Action priority rules and KPI definitions | Product | P8.5, P9, P12.2 |
| C09 Pilot participants, dates and success measures | Leadership | P11.2, P11.8 |
| C10 Hosting provider, region, budget, recovery targets | IT + Leadership | P11.3, P11.5, P11.6 |
| C11 Privacy, retention, data location, penetration test | Legal + Security | P11.1, P12.4, P12.8 |
| C12 SSO, file storage and malware scanning, staff MFA | IT + Security | P12.6, P12.8 |
| C13 Reconcile the 21 Organizer routes with the approved pages | Product + Design | P12.7; pages with no specification |
| How long a finished event stays in the readiness queue (proposal: 24 hours after start) | Product | P12.9 |
| Confirm D-033 (workflow), D-034 (two tracks), D-035 (order changes), D-048 (document baseline) | Project lead | Planning |
| Archive the stale remote branch `feature/admin-dashboard` (Nov 3 prototype, unrelated, never merge) | Its owner | — |
