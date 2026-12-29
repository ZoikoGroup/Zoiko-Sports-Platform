# P8 — Work items: the Action Centre engine

| Phase | Status | Owner | Needs | Decisions | Unlocks |
|---|---|---|---|---|---|
| P8 | 🔄 In progress | B | P6, P7 | C08 (answered: D-057) | Action Centre page, sidebar badge |

**Objective:** one definition of "what needs my attention", shared by every page.

**Layer:** L5. **Track:** platform (B). The engine (P8.1, P8.3) is generic and can start while P6/P7 finish; each source plugs in as it lands.

**Entry criteria:** P6 and P7 merged (for the approval and acknowledgment sources). Under D-063 P8 is step 8, with P12.14 (overdue readiness), after fixtures (step 6) and the notification policy (step 7).

**Specified by:**
- Doc 05, Action Center & Priority Rules:
  - queue and review panels WF-05A–D; reassignment WF-05E; venue and club views WF-05F;
  - priority and escalation §05, action catalogue and states §06, permissions §07;
  - backend contract §08, tests A01–A08.

Older source: FSD O-01 and §13 ("totals must equal the lists").

**Company decisions (answered 2026-12-15, recorded 2026-12-18):**
- **C08 → D-057:** Doc 05 rules as written. Critical only for an explicit approved critical exception; High = failed shared mandatory check, overdue mandatory obligation, outstanding material fixture acknowledgment, or a blocking dependency due within 6 h; Normal = other actionable obligations; Info = notifications only. Highest rule wins.
- Sort: priority, overdue first, earliest due (none last), created time, stable ID. Deadlines only from the source, never invented.
- Reminders: due − 2 h where feasible, once at due, once at + 2 h; receipt obligations follow D-059. An unassigned or revoked assignee routes at once to the duty owner (D-057 duty roster).
- **No manual priority override** in the pilot; corrections are authorized and audited.
- The design's sponsorship, media and registration item types stay out (D-061).

## Work packages (in order)

| ID | Work package | Status | Owner | Depends on | PR / commit |
|---|---|---|---|---|---|
| P8.1 | Work-item store: kind, title, context, assignee, due time, priority, status, target, source | 🔄 In progress (store, services and reads built 2026-12-29; awaiting review) | B | P4 | |
| P8.2 | Plug-in sources listening to events: approvals, invitations, acknowledgments | ⬜ Pending | B | P8.1, P6, P7 | |
| P8.3 | Summary totals computed with the same filter as the lists | ⬜ Pending | B | P8.1 | |
| P8.4 | Screen data: Action Centre endpoint; Overview, Needs Attention and badge sections | ⬜ Pending | B | P8.2, P8.3 | |
| P8.5 | Priority and escalation rules, deadline worker, reassignment | ⬜ Pending | B | P8.1; D-057 | |

### P8.1 Work-item store
- Planned code: new module `backend/workitems/`. Indexes on (assignee, status, due) and (organization, kind).
- Each obligation has one stable identity per source: source type, ID, revision, kind and generation. A replay never duplicates it.
- Each obligation records its priority rule and version.
- States (Doc 05 §06):
  - open: Unassigned, Assigned / In progress, Waiting on dependency;
  - closed: Resolved, or Canceled / Superseded / Revoked / Waived.
  - "Overdue" is computed (open and due before now), never stored.
- **Built (2026-12-29):** `backend/workitems/` ([README](../../workitems/README.md)):
  - `WorkItem` with the identity constraint `unique_work_item_identity`; status codes `unassigned`, `assigned`, `waiting`, `resolved`, `canceled`, `superseded`, `revoked`, `waived`;
  - `services.open_item` (idempotent; a racing duplicate returns the first item) and `services.close_items` (by source, optionally by kind);
  - `selectors.open_items` in the D-057 order with computed `overdue`, scoped to the workspace's organization and the permissions its roles grant, plus items assigned to the person.
  - Priority is Normal under rule `normal.actionable`, policy `D-057.1`, until P8.5. A kind `access_decision` is added for Team & Access requests (P12.3).
  - No sources, endpoint or totals yet (P8.2–P8.4). Tests: `workitems/tests/test_store.py`.

### P8.2 Sources
- Each source is a small consumer of another module's events; venue readiness and exceptions (P12.1, P12.2) add theirs later without changing the engine.
- Kinds (Doc 05 §06): `FIXTURE_REVIEW`, `FIXTURE_INFO`, `READINESS_REVIEW`, `READINESS_CORRECTION`, `VENUE_UPDATE`, `ACK_REQUIRED`, `EVENT_EXCEPTION` (only once P12.2 exists).
- An item closes only when its source moves on (a source event), never through a button in the Action Centre.
- Venue readiness had no "became overdue" event: P12.14 adds `readiness.check_overdue` (built 2026-12-29), so overdue checks can become Action Centre items.

### P8.3 Totals equal lists
- Every summary figure comes from the same query as its list, with permissions applied before counting.

### P8.4 Screen data
- `GET /api/v1/organizer/action-center/`; planned location `backend/workspaces/organizer/action_center.py`. Connect `actionCenter` in `endpoints.ts`.
- Order: Critical > High > Normal; then overdue first; then due time (none last); then created time; then ID.
- Venue and club workspaces list only their own assigned items (P12.5).
- **Shell counts (audit 2026-12-08):** every Organizer page loads the full Overview only to show the sidebar badge and the bell (`frontend/src/features/organizer/layout/OrganizerLayout.tsx`). Deliver one small endpoint with the open Action Centre count and the unread notice count (P7.4), and point the shell at it.

### P8.5 Priority, escalation and reassignment
- **Why:** Doc 05 §05 makes priority a rule evaluated on the server, with escalation at deadlines. Nothing in P8.1–P8.4 covers that.
- High: a failed mandatory shared check; an overdue mandatory obligation; an outstanding acknowledgment of a material change; a blocking dependency due within 6 h.
- Critical: only an explicitly approved condition. Lateness alone never makes an item critical.
- The highest matching rule wins. Rules are re-evaluated when the source, the assignment or the policy changes, and at deadlines.
- Reminders: one at due − 2 h when that time is still ahead; one overdue notice, then one follow-up after 2 h.
- Escalation never approves anything. It reaches people through the P7 pipeline.
- Reassignment stays inside the accountable organization, to an eligible active member, with a reason (1–500 characters); the due time is unchanged.
- **Accepted when:** Doc 05 A03 (priority and time), A05 (reassignment) and A06 (escalation) pass.

## Exit criteria

- [ ] Doc 05 A01–A08 pass:
  - replay and ordering;
  - domain authority;
  - priority and time;
  - tenancy;
  - reassignment;
  - escalation;
  - user experience and resilience;
  - reconciliation.
- [ ] Every total equals the length of its full list.
- [ ] Replaying events opens and closes items correctly.
- [ ] Adding a new source requires no change to Action Centre code (proved by a test).
- [ ] 95% of list reads under 500 ms on the server at pilot load (Doc 05 §08, proposed).

## Frontend unlocked

- The Action Centre page.
- Overview: Tasks & Approvals and Operational Alerts.
- Competitions: Needs Attention and the Awaiting Review figure.
- The sidebar badge.

## Acceptance evidence

(Filled when the phase is accepted.)

## Progress log

(One line per merged pull request.)
