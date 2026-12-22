# P6 — Fixtures, schedule revisions and approvals

| Phase | Status | Owner | Needs | Decisions | Unlocks |
|---|---|---|---|---|---|
| P6 | ⬜ Pending | A | P5 (`Competition`, `Event`: built) | C01, C06 (answered: D-055, D-056) | Fixtures & Schedule page; venue and club responses |

**Objective:** the core promise: who proposed a change, who approved it, and which version is current.

**Layer:** L4. **Track:** domain (A). Fixtures belong to events (P5 tables), so P5 and P6 stay in order with the same owner.

**Entry criteria:** under D-063 P6 is step 6: after roles (P12.3), the decided competition model with teams and reference venues (P5.1–P5.4) and readiness to Doc 03 (P12.15). P6.6 (venue and club responses) is built with P6.1–P6.5, because the publication guard needs it (D-056).

**Specified by:**
- Doc 02, Fixtures & Schedule:
  - list and calendar WF-02A/B; detail WF-02C;
  - create and publish WF-02D; change request WF-02E; review WF-02F;
  - lifecycles §06, backend binding §07, failure states §08, decisions D02-01 to D02-06.
- Doc 09 §03 and Doc 10 §03: the venue and club responses that P6.6 records.

Older sources: HO §06/§08, FSD T09–T11, T26.

**Company decisions (answered 2026-12-15, recorded 2026-12-18):**
- **C01 → D-055:** each fixture belongs to exactly one event; Doc 02 fixture states stay separate from Doc 07 session states; participant formats without a global home/away.
- **C06 → D-056:**
  - independent organizer approval of the exact proposal version for first publication and every material change; no self-approval through any role or account;
  - venue confirmation for the first allocation and any change of interval, resource or venue; a known conflict blocks it; a reference-only venue's external confirmation is recorded by the organizer and validated independently;
  - club consultation mandatory to attempt, response optional; deadline = earlier of sent + 24 h or start − 6 h; silence is not consent;
  - conflicts: same exclusive venue resource OR same team, half-open intervals, 15-minute default turnover (configurable, never below 0); multi-court venues use resource IDs; drafts reserve nothing;
  - the publication guard in one transaction, rechecked on commit (exclusion constraints or locking); a material edit invalidates earlier approvals, confirmations and consultations.
- **Roles → D-058:** COMP_MANAGER proposes, SCHEDULE_REVIEWER decides; separation of duties across a person's memberships.
- **Venue resources and teams → D-062.** Notification triggers for publication: D-059.

## Work packages (in order)

| ID | Work package | Status | Owner | Depends on | PR / commit |
|---|---|---|---|---|---|
| P6.1 | Tables: fixture, schedule revision, change proposal, approval request, approval decision | ⬜ Pending | A | P5 | |
| P6.2 | Services: create, propose, request approval, approve and publish, discard | ⬜ Pending | A | P6.1 | |
| P6.3 | Version protection: stale publish → 409; published revisions immutable in the database | ⬜ Pending | A | P6.2 | |
| P6.4 | Allowed actions per fixture; recipient preview from participating organizations | ⬜ Pending | A | P6.2, P3.5 | |
| P6.5 | Calendar and summary queries; Fixtures & Schedule screen endpoint | ⬜ Pending | A | P6.4 | |
| P6.6 | Venue allocation responses and club consultation responses | ⬜ Pending | A | P6.2; C06 | |

### P6.1 Tables
- Planned code: new modules `backend/scheduling/` and `backend/approvals/`.
- `Fixture`: owner, event, sport/format, state, current revision, version.
- `ScheduleRevision`: immutable revision number; participant entries; venue and resource; UTC start and end; IANA zone and the local wall time; buffers; source request; publisher and time.
- `ChangeRequest`: base revision, proposed change, reason, requester, state.
- `ApprovalDecision`: actor, the role they held at the time, outcome, reason.
- Allocation: resource, active time range, verification state; only a published allocation is active.
- `VenueResource` (court or field, maintained by VENUE_LEAD; a venue without resources is one exclusive resource, D-062) and per-resource turnover buffer (default 15 minutes, D-056).
- **First pull request of P6:** the event formats in `scheduling/events.py` (for example `fixture.schedule_published.v1`), so the platform track can build notifications against them (P7).
- States (Doc 02 §06, enum names to reconcile with C01):
  - fixture: Draft → Published, then Postponed, Canceled or Completed;
  - request: Draft → Submitted → In review ↔ Needs information → Approved → Published; or Rejected, Withdrawn or Stale.

### P6.2 Services
- Approve and publish is one transaction: decision row, new revision row, fixture's current version, audit entry, outbox event.
- Approval never publishes on its own. The publisher may be the reviewer but never the requester of a material change.
- Postponing removes the active slot only when published; the last published time stays visible as history.

### P6.3 Version protection
- Two simultaneous approvals: exactly one success and one 409. Revisions cannot be updated (database-enforced).
- No overlapping confirmed use of the same resource, buffers included. Use a PostgreSQL exclusion constraint or a transaction-safe lock (Doc 02 §07).
- Cross-organization conflicts answer "resource unavailable in this interval" and never name the other fixture.

### P6.4 Allowed actions and recipients
- Each fixture lists the actions the current user may take; the drawer's recipient preview comes from current participations.

### P6.5 Screen endpoint
- `GET /api/v1/organizer/fixtures/`; planned location `backend/workspaces/organizer/fixtures.py`.
- Counts follow the current filters: next 7 days, unallocated, open requests, known conflicts. The calendar uses the display zone's day boundaries converted to UTC.
- Connect the page: `fixtures`, `createFixture`, `proposeFixtureChange`, `requestFixtureApproval`, `publishFixtureChange`, `discardFixtureChange` in `endpoints.ts`.

### P6.6 Venue confirmation and club consultation
- **Why:** Doc 02 needs venue confirmation and club consultation before a material change is published. Docs 09 and 10 define the venue's and the club's side of that same record; no parallel store.
- One response record, keyed by request, proposal version and the affected venue or entrant. Each new answer is appended; earlier answers stay as history.
  - Venue: Pending → Confirmed / Conflict reported / Unable to verify. Confirming needs a basis: the venue's own booking record was checked, or an authorized facility confirmation.
  - Club: Pending → Available / Constraint reported / Unable to verify. A constraint needs a category and a reason.
  - A changed or withdrawn proposal closes the response; a new proposal needs a new response. Silence is never consent.
- A known hard conflict makes "Confirmed" or "Available" impossible, even through a hand-crafted request.
- With no linked venue account, the organizer records the external confirmation as evidence. The record is labelled as entered by the organizer, never as the venue's answer.
- A club may submit a change request through the P6.2 command (Doc 10); only the organizer publishes.
- **Accepted when:** Doc 09 V09-02 to V09-05 and Doc 10 C10-02 to C10-05 pass:
  - the current revision and the proposal stay separate;
  - a conflict blocks confirmation;
  - an external confirmation needs a recorded basis;
  - an old answer can't satisfy a changed proposal;
  - a retry gives one result.
- **Feeds:** P12.5 (the venue and club screens show and send these responses).

## Exit criteria

- [ ] Doc 02 §08 scenarios pass:
  - two publishers race and exactly one wins;
  - ID substitution, forged approver and self-approval are denied;
  - daylight-saving gaps and repeats, venue zones, midnight, adjacent ranges and buffers behave correctly;
  - counts match between the list and the calendar.
- [ ] The Doc 02 demo passes: FX-101 r3 → CR-301 conflicts → revised 15:00–17:00 → independent approval → r4 published → old allocation released.
- [ ] FSD T09, T10, T11 and T26 (time zones and daylight saving) pass.
- [ ] Two simultaneous approvals produce exactly one success and one 409.
- [ ] An unauthorized approval returns 403 even when the request is hand-crafted.
- [ ] Version 1 is still retrievable after version 2 is published.

## Frontend unlocked

Fixtures & Schedule: list, calendar, details drawer, propose / approve / publish / discard, create fixture. The venue and club response screens (P12.5).

## Acceptance evidence

(Filled when the phase is accepted.)

## Progress log

(One line per merged pull request.)
