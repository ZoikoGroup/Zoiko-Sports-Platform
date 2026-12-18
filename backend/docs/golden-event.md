# The golden event

One fictional scenario, taken from the project documents (GAP §16, HO §07), that every phase
tests against. All names are synthetic.

## Organizations and people

| Organization | Kind | In the seed today | Role in the scenario |
|---|---|---|---|
| Riverside Invitational | Organizer | ✅ | Runs the competition |
| Northfield Arena | Venue | ✅ | Hosts it; shares 14 of its 16 readiness checks (P12.1) |
| Club A | Club | ✅ | Invited participant |
| Club B | Club | ✅ (P3.8) | Invited participant |
| Club C | Club | ✅ (P3.8) | **Not invited**: must see nothing, ever |

The demo seed (`backend/accounts/management/commands/seed_demo.py`, password from
`ZS_DEMO_PASSWORD`, never printed) creates these accounts:

| Account | Memberships |
|---|---|
| `demo@zoikosports.test` | Riverside (comp_manager, schedule_reviewer, event_lead, readiness_reviewer), Northfield (venue_lead, readiness_reviewer), Club A (team_coordinator), plus Individual |
| `organizer@zoikosports.test` | Riverside (comp_manager, schedule_reviewer, event_lead, readiness_reviewer) |
| `venue@zoikosports.test` | Northfield (venue_lead, readiness_reviewer) |
| `club@zoikosports.test` | Club A (team_coordinator) |
| `clubb@zoikosports.test` | Club B (team_coordinator) |
| `clubc@zoikosports.test` | Club C (team_coordinator), never invited to anything |
| `access@zoikosports.test` | Riverside (access_admin, org_owner) |
| `individual@zoikosports.test` | Individual only |

## The story each phase adds to

| Phase | What the scenario checks |
|---|---|
| P2 ✅ | The multi-workspace account chooses; switching works without sign-out; a removed member is locked out on the next request |
| P3 ✅ | Every role × every endpoint, including denials; Club C gets nothing (`access/tests/test_permission_matrix.py`) |
| P5 | Riverside creates a competition and invites Northfield and Clubs A and B; Club C gets 404 on every path |
| P6 | A kick-off moves from 12:15 to 12:25: proposed, approved, published as version 2; version 1 stays readable |
| P7 | Clubs A and B are notified; delivered is not acknowledged; a club revoked after queueing gets nothing |
| P8 | The approval and the outstanding acknowledgments appear in the Action Centre; totals equal lists |
| P12.1 ✅ | Northfield's 16 readiness checks: 14 shared, 2 not shared; Riverside sees and counts only the 14 (`readiness/tests/test_readiness.py`) |
| P12.2 | The turnstile incident on event day: opened, triaged, resolved |
| P11.8 | The pilot rehearsal below, end to end on staging |

## The pilot rehearsal (Document 16)

Document 16 proposes a pilot of the same size as this scenario: one organizer, one venue, two
clubs, one competition, one event and one fixture, with adult users only. It adds an
unrelated organization for negative tests; Club C already plays that part. Each step names the
document that specifies it and the phase that builds it.

| Step | Who | What happens | Expected evidence | Docs | Phase |
|---|---|---|---|---|---|
| 1 | Organizer | Creates the competition, event and draft fixture; assigns Northfield and Clubs A and B | Correct parent links; only authorized participants | 01, 02 | P5, P6 |
| 2 | Venue, clubs | Answer the allocation and consultation | Current proposal revision; conflicts visible; schedule unchanged | 09, 10 | P6.6, P12.5 |
| 3 | Organizer | Independent approval and publication; notices go out | Revision 1 published; delivery tracked apart from acknowledgment | 02, 04 | P6, P7 |
| 4 | Venue, reviewer | Venue submits shared evidence; the organizer reviews it; one check stays private | Review recorded; the private check absent from organizer views and counts | 03 | P12.1 ✅ (private part), P12.10, P12.11 |
| 5 | Organizer | Requests a material time change; rejects it once, then approves a valid revision | Rejection leaves revision 1; revision 2 published only after approvals; the old acknowledgment does not count for revision 2 | 02 | P6 |
| 6 | Coordinators | Acknowledge revision 2; one is deliberately late | Escalation and overdue state correct; the task closes only when its source does | 04, 05 | P7, P8 |
| 7 | Event lead | Records an exception, a decision, the resolution and the close; loses connection on purpose | Manual fallback; reconciliation keeps time and actor; no silent overwrite | 07 | P12.2 |
| 8 | Product, QA | Reconcile Overview and Reports; remove a test grant | Exact authorized counts and exports; nothing visible after revocation; audit kept | 06, 08, 11 | P9, P12.3, P12.4 |

**Seed gap:** Document 16 needs two separate organizer users, a requester and an independent
approver, so self-approval can be tested. The seed has one Riverside-only account
(`organizer@zoikosports.test`), plus the multi-workspace demo account with the same role. P6
adds a second Riverside account with a reviewer role.

## Rules for seed data

- Seed only through the owning module's `services` (the boundary rule applies to the seed
  command too), so seeded actions produce the same audit entries and events as real ones.
- No real people, organizations or passwords; nothing in the seed is printed except email
  addresses.
- See D-036 for why the seed is still a single command.
- The seed also creates Riverside's competition at Northfield and four more fictional venues
  (Harbour Point Stadium, Lakeside Park, Southern Cross Ground, Bayfront Arena) so the Venues &
  Readiness page shows every status (`accounts/management/demo_readiness.py`, D-047).
