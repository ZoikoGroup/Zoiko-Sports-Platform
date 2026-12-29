# P12 — Remaining Phase 1 modules

| Phase | Status | Owner | Needs | Decisions | Unlocks |
|---|---|---|---|---|---|
| P12 | 🔄 In progress | A + B | Per module (D-063) | C03, C06, C08, C11–C13 (answered: D-056–D-061); D-053 | Remaining sidebar pages and workspaces |

**Objective:** the rest of Phase 1. Each module plugs into the existing engines (permissions, events, work items, notifications) without restructuring them.

**Layer:** L6. **One module per pull-request series**: each needs its own decisions.

**Owners (two developers, D-034 updated 2026-12-18):** Developer A: P12.2, P12.5, P12.8, P12.9, P12.12, P12.15 (readiness, event day, workspaces, files). Developer B: P12.3, P12.4, P12.6, P12.7, P12.14 (roles, reports, staff console, settings, overdue events). Waves and hand-offs: [STATUS.md](../STATUS.md), "Who is doing what".

**Entry criteria:** each module's step in the D-063 order ([STATUS.md](../STATUS.md)): P12.3 step 2; P12.15, P12.12 and P12.9 step 5; P12.14 step 8; P12.2 step 10; P12.5 step 11; P12.4 and P12.7 step 12; P12.6 and P12.8 step 13. Every decision they need is answered (D-056 to D-061).

**Specified by:**
- Doc 03: venue readiness (P12.1, P12.8–P12.15).
- Doc 07: event day (P12.2).
- Doc 08: Team & Access (P12.3).
- Doc 11: reports (P12.4).
- Docs 09 and 10: the venue and club workspaces (P12.5).
- Doc 12: Internal Administration (P12.6).
- Doc 13: Settings (P12.7).
- Docs 15 and 16: files (P12.8).

**Not specified by any document:** Participating Organizations (only partly), Communications,
Content & Resources, Sponsorships & Partners, Documents and Help. C13 removed them from Phase 1 (D-061)
([specifications.md](../specifications.md)).

## Work packages (modules)

| ID | Work package | Status | Owner | Depends on | PR / commit |
|---|---|---|---|---|---|
| P12.1 | Venue readiness: checklists, evidence records, update requests, Venues & Readiness page | ✅ Done | A | P5, P8 (built ahead on D-047) | PR #7 |
| P12.2 | Event-day exceptions | ⬜ Pending | A | P5, P8 | |
| P12.3 | Participating Organizations and Team & Access (self-service invitations) | 👀 In review (part 1: role catalogue; part 2: delegation, access requests, ownership, 72-hour invitations; scoped grants moved to P12.17) | B | P3, P5 | PR #15 |
| P12.4 | Reports and audit exports | ⬜ Pending | B | P3.7, P9 | |
| P12.5 | Venue and Club & Team workspaces | ⬜ Pending | A | P5–P8 | |
| P12.6 | Internal Administration (staff console) | ⬜ Pending | B | P3 | |
| P12.7 | Settings (B), Documents (A) and Help (B) | ⬜ Pending | B | P3; Documents needs P12.8 storage | |
| P12.8 | Evidence files: upload, storage and malware scanning | ⬜ Pending | A | P12.1, GI3 | |
| P12.9 | Readiness queue hygiene: finished events leave the queue; rate limit on update requests | ⬜ Pending | A | P12.1, P5.3; D-056 | |
| P12.10 | Organizer reviews readiness checks (accept / request changes) from the page | ✅ Done | A | P12.1 | PR #10 |
| P12.11 | Venue access to its own readiness and to the organizer's update requests | ✅ Done | A | P12.1; C06 (built ahead on D-050; C06 answered by D-056) | PR #10 |
| P12.12 | Readiness checklist set-up for an event's venue | 👀 In review | A | P12.1, P5.6; D-056 (built ahead on D-049) | PR #10 (merged; versioned templates from D-056 still to build) |
| P12.13 | Readiness detail endpoint and a capped queue (scale) | ✅ Done | A | P12.1 | PR #10 (built), PR #12 (targets proven) |
| P12.14 | Overdue readiness checks publish an event (Action Centre, notifications) | 🔄 In progress (built 2026-12-29; awaiting review) | B | P12.1, P8.1 | |
| P12.15 | Readiness model aligned with Doc 03: check states and results, not-applicable, request lifecycle, checklist versions | ⬜ Pending | A | P12.10, P12.11; D-056 | |
| P12.16 | Team & Access, first slice: the team screen, self-service invitations, role changes and ending access (D-053) | ✅ Done | A | P3, P4.6; C03 (built ahead on D-053; C03 answered by D-058) | PR #12 |
| P12.17 | Scoped and temporary grants: roles limited to a competition, event, venue or team, with an expiry (D-058) | ⏸ Deferred (split from P12.3, 2026-12-22) | B | P12.3, P5.4 | |

P12.9–P12.15 are what the Venues & Readiness page still needs from the backend (audit of
2026-11-27 against `main` `3ddf2b7`; Doc 03 mapping added 2026-12-04). The page's full status,
element by element and layer by layer, is under [P12.1](#p121-venue-readiness) below.

How Doc 03 (Venues & Readiness) maps to these work packages:

| Doc 03 part | Work package | Status |
|---|---|---|
| Organizer queue, summary, filters, details, request update (WF-03A, 03B, 03D) | P12.1 | ✅ (queue default and paging: P12.13) |
| Organizer review: accept or request correction with a reason (WF-03C) | P12.10 | ✅ |
| Venue check queue, detail, submit; respond to requests (WF-03E–G) | P12.11, P12.5 | ✅ queue, detail, submit and read requests (D-050); responding to requests: the Doc 03 request lifecycle (D-056, P12.15) |
| Check states and results, not-applicable, request lifecycle, aggregation (§05) | P12.15 | ⬜ (4 states today, D-047) |
| Checklist templates and versions (§05, D03-2) | P12.12 | 👀 set-up from a suggested list (D-049); organizer-owned versioned templates and the 4 pilot checks decided (D-056), not built |
| Evidence files (§04, §07) | P12.8 | ⬜ |
| Overdue escalation (§07) | P12.14 | ⬜ |
| Tests R01–R10 | R01 ✅, R10 partly ✅; R02–R05 with P12.10/P12.11/P12.15; R06 with P12.15 and P6; R07 with P12.11/P12.8 | 🟡 |

### P12.1 Venue readiness
- **Code:** `backend/readiness/`, `backend/workspaces/organizer/venues.py`, `backend/competitions/`, `backend/activity/services.py`, `backend/accounts/management/demo_readiness.py`, `frontend/src/features/organizer/venues/VenuesPage.tsx`, `frontend/src/features/organizer/api/organizerApi.ts`
- **Tests:** `backend/readiness/tests/test_readiness.py`, `backend/workspaces/tests/test_module.py`, `backend/competitions/tests/test_competitions.py`, `backend/access/tests/test_permission_matrix.py`, `frontend/e2e/organizer/venues.spec.ts`
- Built ahead of P5 and P8 on the defaults of D-047 (venue = organization, 4 check states, evidence as records).
- `GET /api/v1/organizer/venues/` (screen endpoint, `readiness.view`): summary, queue, needs attention, today's activity, regions, from one scoped read of **shared** checks only.
- `POST /api/v1/venue-readiness/{id}/update-requests/` (`readiness.request_update`, idempotent): the venue sees it in its activity feed (notifications: P7).
- Golden fixture: Northfield Arena's 16 checks, 14 shared; the organizer sees and counts only the 14.

**What P12.1 delivers and what it does not** (audit of 2026-11-27 against `main` `3ddf2b7`).
Legend: ✅ implemented · 🟡 partial · ⬜ pending (with the work package that delivers it).

How the page gets its data:

```
/organizer/venues (VenuesPage.tsx)
  → organizerApi.venues() → GET /api/v1/organizer/venues/        (endpoints.ts: venues)
      workspaces/organizer/venues.py  VenuesScreenView  (readiness.view)
        → readiness.selectors.board(context)
            visible_readiness(): scope_to_context(owner = event → competition → organizer)
            shared checks only, evidence counted per check, statuses computed at read time
  ← venuesMapping.ts maps snake_case → the page's view model (types.ts)
"Request an update" → POST /api/v1/venue-readiness/{id}/update-requests/ + Idempotency-Key
      readiness/api/views.py  UpdateRequestCreateView  (readiness.request_update, @idempotent)
        → readiness.services.request_update(): row + audit entry + outbox event, one transaction
        → worker → activity.feed consumer → a line in the venue's activity feed
```

Page elements:

| Page element | Status | Backend behind it |
|---|---|---|
| Summary cards, tab counts | ✅ | Computed in the page from the rows the Competition and Region filters select (`summarize()` in `venues/readiness.ts`), so cards, tabs and queue always agree; unfiltered they equal `summary` from `board()` |
| Competition / region / status filters | ✅ | Values from each row (`competition_id`, `region`, `status`); filtering is in the browser. Competition and Region scope the cards, tabs, queue, Needs Attention and today's activity; the status tab narrows the queue only. A status line says what is shown ("Showing Europe", "Show all") |
| Readiness queue (all columns) | ✅ | `venues[]`: one row per venue and event, soonest event first |
| ⋯ View readiness, details panel | ✅ | `check_list` (shared checks only), `issue`, facts |
| ⋯ Request an update | 🟡 | Saved, audited, reaches the venue's feed; the venue cannot read the message (⬜ P12.11) |
| Needs Attention | ✅ | `attention[]`: changes requested, or open past due; critical = high |
| Today's Venue Activity | ✅ | `activity[]`: reviews, submissions and due dates today in each event's time zone |
| Regional Readiness Snapshot | ✅ | The design's four groups (North America, Europe, Asia-Pacific, Rest of World) built from each row's region (`REGION_GROUPS`); follows the Competition filter, always compares every group |
| "Review Readiness" button | ✅ | Filters to Pending Review; each submitted check in the details panel has **Accept** and **Request changes** (P12.10) |
| Evidence files in the details | ⬜ | Records only today (P12.8, GI3) |
| "Venue Calendar", "View calendar", "Fixtures & Schedule" links | ⬜ | Open Fixtures & Schedule, whose backend is P6 (`endpoints.ts`: `fixtures: null`) |
| "View by region" link | ⬜ | Opens the Reports placeholder (`/organizer/reports`), P12.4 |
| Readiness Framework, hero | — | Fixed content; no backend |

Backend layers:

| Layer | ✅ Implemented | 🟡 Partial | ⬜ Pending |
|---|---|---|---|
| API | `GET /api/v1/organizer/venues/`; `POST /api/v1/venue-readiness/{id}/update-requests/`; `POST /api/v1/readiness-checks/{id}/review/` (P12.10); `GET /api/v1/venue-readiness/{id}/` (P12.13); `GET /api/v1/venue-readiness/setup-options/`, `POST /api/v1/venue-readiness/` (P12.12); `GET /api/v1/venue/readiness/`, `GET /api/v1/venue/readiness/{id}/`, `POST /api/v1/readiness-checks/{id}/evidence/` (P12.11) (all in `openapi.yaml`) | — | Evidence upload (P12.5, P12.8); responding to update requests (P12.15, D-056) |
| Models and migrations | `readiness` 0001 (`VenueReadiness`, `ReadinessCheck`, `ReadinessEvidence`, `UpdateRequest`, CHECK constraints for states and times), then the review, set-up and venue permissions | `competitions` 0001 (`Competition`, `Event`): the P5.2 subset only | Checklist templates and versions (P12.12, P12.15; D-056); `EventParticipation` (P5.2) |
| Business logic | Statuses, severity, overdue, today in the event's zone, shared-only reads, filter-aware totals and a capped queue in 5 queries (`readiness/selectors.py`); state rules with row locks (`readiness/services.py`) | Queue scoping drops only cancelled events (P12.9); set-up uses the provisional D-049 item list | Overdue publishes no event (P12.14) |
| Workflows | Organizer views readiness; asks for an update; accepts or sends back a submitted check (P12.10); sets up a checklist (P12.12); the venue reads its checklist and the organizer's requests and submits evidence (P12.11) | — | Venue responds to update requests (P12.15, D-056); evidence files (P12.8) |
| Permissions | `readiness.view`, `readiness.request_update`, `readiness.review`, `readiness.setup` for competition manager (`readiness.review` for readiness reviewer); `readiness.venue_view`, `readiness.submit` for venue lead and venue contributor (D-058); every route in the permission matrix | — | Scoped and temporary grants (P12.3, D-058) |
| Security | Scoped reads (404 for other organizers), 403 without permission, private checks never read for the organizer, audit of every write, no free text in audit or events, idempotent create | — | Rate limit on update requests (P12.9) |
| Real-time | Update requests and reviews reach the venue's activity feed through the outbox worker; the page refreshes every 60 seconds while visible, on return to the tab, and on demand, and shows when it was updated (`venues/useAutoRefresh.ts`); notifications for submitted evidence, requested changes and update requests (P7, D-054, 2026-12-16) | — | Server push (P10); Action Centre items (P8, needs P12.14) |
| Testing | `readiness/tests/test_readiness.py` (42 tests), `workspaces/tests/test_module.py` (9), `workspaces/tests/test_venues_scale.py` (500 venue-event pairs: size, queries, speed; P12.13), `competitions/tests/test_competitions.py`, permission matrix, seed test in `accounts/tests.py`, `frontend/e2e/organizer/venues.spec.ts` (20 tests × 3 viewports: filters, region groups, refresh, failed refresh and load, review, set-up, dark theme, laptop width, permission-hidden action), `frontend/e2e/venue/readiness.spec.ts` | — | — |

Where to continue (dependency order; each step needs only those above it):

1. **P12.9** queue hygiene and rate limit: decided (terminal time + 24 h, D-056); the actual end and cancellation time it needs exist since P5.3 (👀 PR #14).
2. **P12.10** organizer review: ✅ built 2026-12-09, merged in PR #10.
3. **P12.11** venue access and update-request reads: ✅ built ahead on D-050, merged in PR #10.
4. **P12.12** checklist set-up: built ahead on D-049, merged in PR #10; versioned templates and the 4 pilot checks decided (D-056), built with P12.15.
5. **P12.13** detail endpoint and cap: ✅ built (PR #10); size, speed and loading state proven 2026-12-16 (PR #12).
6. **P12.14** overdue event: at the start of P8. Then P12.5 (venue workspace) and P12.8 (files).
7. **P12.15** Doc 03 alignment: states decided (D-056); it changes P12.10 and P12.11's state names, so it comes before the venue workspace (step 5 of D-063).

How to verify the page end to end: `python manage.py test readiness workspaces competitions
access.tests.test_permission_matrix` (from `backend/`); `npx playwright test e2e/organizer/venues.spec.ts`
(from `frontend/`); on the Docker stack with `ZS_SEED_DEMO=true`, sign in as
`organizer@zoikosports.test` and open `/organizer/venues` (5 demo venues: 2 ready, 2 pending
review, 1 needing attention).

### P12.8 Evidence files
- **Decided (D-060):** private S3 with GuardDuty Malware Protection, behind a switch that stays off until end-to-end tests pass; PDF, JPEG, PNG; 10 MiB a file; 5 files a check; server-generated keys; upload credentials ≤ 5 min; scan of the exact object version; Pending scan / Clean / Rejected / Scan failed; only clean versions released; every pending, failed or unknown result fails closed; mediated downloads with a fresh permission check; orphans cleaned after 7 days; evidence kept 90 days after the event (P11.9). Still needed: IT and Security validate the region and contracts.
- Doc 15 §04 sets the flow:
  - private object keys and short-lived pre-signed uploads;
  - quarantine until the scan is clean; a failed, unsupported or timed-out scan stays in quarantine;
  - every download is authorized again and short-lived; no public links.
- The same storage serves report exports (P12.4).
- Adds file upload to `readiness.services.submit_evidence`; the evidence record already exists (P12.1).
- **Accepted when:** a venue uploads a file for a check; it is scanned before anyone can download
  it; an infected or oversized file is refused with a clear error; the organizer downloads only
  files of shared checks; downloads are audited.

### P12.9 Readiness queue hygiene
- **Why:** `readiness/selectors.py` `visible_readiness()` excludes only cancelled *events*. Events
  of cancelled or completed competitions, completed events and events long past stay in the
  queue for ever; a past event with an open check stays under "Needs Attention". The
  update-request endpoint has no rate limit (`config/settings.py` throttles only `auth` and
  `invitation`; an `Idempotency-Key` stops duplicates of one submission, not repeated ones).
- **Decided (D-056, CTO 6.1):** not start + 24 h but **terminal time + 24 h**: an event stays in the
  active view until 24 hours after its confirmed actual end (Completed or Abandoned, recorded by the
  event lead, D-057) or its cancellation time, server UTC. A missing actual end keeps it visible and
  flagged for correction. Afterwards it moves to a History view; open obligations stay in the
  Action Center; terminal events leave the K04 denominator at once. Reads `Event.actual_end_at` and `canceled_at` (P5.3).
- **Code to change:** `readiness/selectors.py` (`visible_readiness`), `config/settings.py`
  (`DEFAULT_THROTTLE_RATES`, new `READINESS_REQUEST_THROTTLE_RATE`, passed through
  `docker-compose.yml`), `readiness/api/views.py` (`throttle_classes`).
- **Accepted when:**
  - [ ] Events of cancelled or completed competitions, completed events and events past the
        window are in no list, count, attention item, activity item or region total.
  - [ ] Summary totals still equal the queue's rows (existing tests stay green).
  - [ ] The request over the limit (default 20 per minute per person) answers 429 `rate_limited`;
        the page shows the server's message.
  - The page's error state when the screen endpoint fails is already covered by a browser test
    (`venues.spec.ts`, 2026-11-30).

### P12.10 Organizer reviews readiness checks
- **Status:** ✅ built 2026-12-09, merged in PR #10.
- **Code:** `backend/readiness/api/views.py`, `backend/readiness/api/check_urls.py`, `backend/readiness/selectors.py`, `backend/readiness/migrations/0003_review_permission.py`, `frontend/src/features/organizer/venues/VenueDrawer.tsx`
- **Why:** the page's "Review Readiness" button only filtered the queue. `review_check()` in
  `readiness/services.py` existed, but only the demo seed called it.
- **Code:**
  - API: `POST /api/v1/readiness-checks/{id}/review/` with `{"accepted": true}` or
    `{"accepted": false, "note": "…"}` → 200 `{id, readiness_id, title, state, note, reviewed_at}`.
    Needs an `Idempotency-Key`. Code in `readiness/api/views.py` (`CheckReviewView`),
    `readiness/api/check_urls.py`, and `readiness.selectors.shared_check()` (shared checks of
    visible readiness only).
  - Permission `readiness.review` (`readiness/migrations/0003_review_permission.py`: competition
    director, organizer coordinator); its row in the permission matrix.
  - Frontend: **Accept** and **Request changes** on each submitted check in `VenueDrawer.tsx`.
    Event-Day's "Needs Your Decision" → **Review** opens that check with Accept focused
    (`?review=<check id>`).
- **Accepted when:**
  - [x] Only a **submitted, shared** check of the organizer's own event can be reviewed; a private
        check or another organizer's check answers 404; a check in another state 409
        `check_not_submitted`.
  - [x] Requesting changes needs a note (1–300 characters); accepting clears it.
  - [x] Audited (`readiness.check_reviewed`) and published; the venue's activity feed shows
        "… accepted …" / "… requested changes to …" (now tested).
  - [x] After a review the page refreshes; status, Needs Attention and today's activity agree.
- **Tests:** `backend/readiness/tests/test_readiness.py`, `backend/access/tests/test_permission_matrix.py`, `frontend/e2e/organizer/venues.spec.ts`
  (CheckReviewApiTests, 7; review from Event-Day, accept, send back with a reason, hidden without
  the permission; × 3 viewports).

### P12.11 Venue access to its own readiness
- **When (audit 2026-12-08):** with P12.5. No built page reads it (the Venue workspace is still a placeholder), so it moves after the organizer-side work.
- **Why:** readiness is owned by the event's organizer (`VenueReadiness.owner_organization_id` in
  `readiness/models.py`), so the policy engine shows a venue nothing of its own readiness.
  `UpdateRequest` is written by `request_update()` and **read nowhere**: the venue's feed says a
  request arrived, but the venue cannot read what was asked.
- **Code (built 2026-12-10, D-050):** the visibility rule "readiness whose `venue` is my
  organization" (`own_readiness` in `readiness/selectors.py`); `GET /api/v1/venue/readiness/`
  (the venue's events and latest requests) and `GET /api/v1/venue/readiness/{id}/` (every check
  and every request) in `workspaces/venue/readiness.py`; `POST /api/v1/readiness-checks/{id}/evidence/`;
  permissions `readiness.venue_view` and `readiness.submit` for `venue_manager` and `venue_staff`
  (migration 0005); the Venue Workspace's Venue Readiness page (`frontend/src/features/venue/`).
- **Accepted when:**
  - [x] A venue sees all of its own checks (shared and private) and the update requests about
        them, message included; nothing of other venues (404).
  - [x] The organizer still sees only shared checks (existing tests stay green).
  - [x] Club C and other venues get 404 on every path (golden-event rule): organizers and clubs
        get 403 (no venue permission), other venues 404.
- **Code:** `backend/readiness/selectors.py`, `backend/workspaces/venue/readiness.py`, `backend/readiness/migrations/0005_venue_permissions.py`, `frontend/src/features/venue/`
- **Tests:** `backend/readiness/tests/test_readiness.py`, `backend/access/tests/test_permission_matrix.py`, `frontend/e2e/venue/readiness.spec.ts`
- **Feeds:** P12.5 (the venue workspace builds on these endpoints, then exposes `submit_evidence`).

### P12.12 Readiness checklist set-up
- **Why:** `open_readiness()` is called only by the demo seed
  (`accounts/management/demo_readiness.py`). Outside the demo nothing gives an event's venue a
  checklist, so on a real database the page stays empty ("No venues share readiness with your
  events yet.").
- **Decided (D-056):** both. The organizer owns versioned event or sport templates and the
  mandatory shared checks; the venue owns private checks and may share optional ones, never hide a
  required shared check. Pilot minimum: allocation confirmed, playing surface and equipment (60 min),
  access and staffing plan (60 min), communications and handover (30 min). Doc 03
  proposes versioned templates per sport, event or venue, each check with a due rule, a mandatory
  flag and an evidence policy. The version is pinned to the assignment. There is no universal
  safety checklist.
- **Depends on:** real events: P5.4 and P5.6 (create competitions and events through the API).
- **Accepted when:**
  - [x] An authorised user sets up an event venue's checklist from a template through the API; a
        second set-up for the same event and venue returns the existing one (as
        `open_readiness()` does). Done 2026-12-10: `GET /api/v1/venue-readiness/setup-options/`,
        `POST /api/v1/venue-readiness/`, permission `readiness.setup`; the Set Up Readiness dialog.
  - [ ] Template items, sharing and critical flags follow the decision; audited; publishes
        `readiness.opened`. Audited and published now; items, sharing and critical flags follow
        the provisional D-049 until P12.15 builds D-056's templates.

### P12.13 Readiness detail endpoint and a capped queue
- **Why:** the screen response carries every venue's full checklist: measured at about 1.9 KB per
  venue (9.7 KB for the 5 demo venues). At 500 venue-event pairs that is about 1 MB and 7,000
  checks per page load.
- **Code to change:** move `check_list` out of `workspaces/organizer/venues.py` into
  `GET /api/v1/venue-readiness/{id}/`; cap or paginate the queue; the details panel loads its
  checks when opened (`VenuesPage.tsx`, `VenueDrawer.tsx`, `venuesMapping.ts`). API contract
  change: regenerate `openapi.yaml` in the same pull request.
- **Code:** `backend/readiness/selectors.py`, `backend/workspaces/organizer/venues.py`, `frontend/src/features/organizer/venues/VenueDrawer.tsx`
- **Tests:** `backend/workspaces/tests/test_venues_scale.py`, `backend/workspaces/tests/test_module.py`, `backend/readiness/tests/test_readiness.py`, `frontend/e2e/organizer/venues.spec.ts`
- **Accepted when:**
  - [x] The screen endpoint returns totals per Competition and Region filter (`summary`,
        `venues_total`) and the page uses them (`VenuesPage.tsx`: `data.summary`); the queue is capped.
  - [x] Screen response under 300 bytes per venue; 95% of reads under 300 ms with 500
        venue-event pairs, with a constant query count. Proven 2026-12-16 by `test_venues_scale.py`
        (500 pairs, 8,000 checks): **35.6 KB = 71 bytes per pair**, the same query count at 50 and 500
        pairs, **median 138 ms, p95 223 ms** (local Docker, PostgreSQL 16; timing runs with
        `ZS_PERF_TESTS=1`, size and queries always). To get there, `board()` now lets the database
        count checks and evidence per record and reads as rows only the checks that need attention or
        have something today (5 queries); before, p95 was 355 ms. Queue rows carry `total`; their
        `checks` hold only the problems (the details read has every check).
  - [x] The details panel shows the same checks, with a loading state, and a failed read offers a
        retry (browser test "the details panel says it is loading its checks", 2026-12-16).

### P12.14 Overdue readiness checks publish an event
- **Why:** "overdue" is computed when the page is read (`_is_overdue()` in
  `readiness/selectors.py`); nothing is published when a check passes its due time, so the
  Action Centre (P8) and notifications (P7) cannot react.
- **Code to add:** a housekeeping task registered in `platform_core/maintenance.py` (the worker
  already runs these) that publishes `readiness.check_overdue` once per check and due time.
- **Accepted when:** each overdue check publishes exactly one event, even with several workers; a
  check submitted before its due time publishes none; the event appears in `contracts/events.md`.
- **When:** at the start of P8 (nothing consumes it before then).
- **Built (2026-12-29):** `readiness.check_overdue` v1 (`readiness/events.py`) with `check_id`,
  `readiness_id`, `event_id`, `venue_id`, `organizer_id`, `due_at`, `shared`, `critical`; scope the
  venue. Published by `workitems/overdue.py` (the user's choice: the "already announced" marker
  `OverdueAnnouncement`, unique per check and due time, lives in workitems, not readiness) from
  `readiness.selectors.overdue_checks`. It runs as a frequent job (`platform_core/jobs.py`, a scan at
  most once a minute) instead of housekeeping, which runs only every few hours; housekeeping purges
  markers after 30 days. Due times older than 7 days when first seen and canceled events are skipped.
  Tests: `workitems/tests/test_overdue.py` (once only, two racing workers on PostgreSQL, none when
  submitted before due).

### P12.15 Readiness model aligned with Doc 03
- **Why:** P12.1 was built on D-047's four check states before Doc 03 existed. Doc 03 §05 asks for more, and so does Doc 06 K04 (conflicts 8–10 in [specifications.md](../specifications.md)):
  - check states Not started → In progress → Submitted → Changes requested / Accepted, plus Not applicable (approved by a reviewer, excluded from the denominator);
  - a separate result: Pass / Fail / Not assessed. A failed or not-assessed check can never be accepted;
  - immutable submissions, so a review is bound to the exact submission;
  - an accepted check reopens when a material schedule change makes it stale (with P6);
  - update requests: Open → Acknowledged → Responded → Closed, or Withdrawn, with a required due time; closing a request never accepts a check;
  - status counted over **mandatory** shared checks only: Evidence complete, Attention required, Not assessed (no checks), Unknown (no data), Stale.
- **Decided (D-056):** these states, the separate result, not-applicable only with approval and
  template permission, reopening on a material change, organizer reviewers for shared checks and
  venue reviewers for private ones, never one's own submission.
- **Code to change:**
  - `readiness/models.py`: `CheckState`, a result field, a not-applicable reason, a `mandatory` flag, `UpdateRequest` state and due time;
  - an upgrade migration from the four states (D-046);
  - `readiness/selectors.py`: the aggregation;
  - `workspaces/organizer/venues.py` and the page mapping (`venuesMapping.ts`);
  - new events `readiness.check_reopened`, `readiness.update_responded`, `readiness.request_closed` (Doc 03 §07).
- **Accepted when:** Doc 03 R02–R06 and R10 pass. Existing rows migrate without loss, and the page's totals still equal its rows.

### P12.2 Event-day coordination
- **Specified by Doc 07** (WF-07A–E, §05 contract, tests ED-01 to ED-08). Planned module `backend/eventday/`.
- Records:
  - one coordination session per event: planned / active / closed;
  - milestones: Pending → In progress → Done, or Skipped with a reason;
  - exceptions: Open → In review → Action pending → Resolved, reopen only with an audit entry, void with a reason;
  - decisions, append-only, never rewriting a fixture.
- Milestones linked to a fixture read the published schedule; they never edit it.
- Exception text is limited (summary 1–160, details ≤ 1,000 characters). No medical or safeguarding details.
- Closing a session blocks while critical or mandatory items are open, unless a handover is approved. Closing never completes fixtures or certifies safety.
- **Decided (D-057):** Doc 05 severity with targets Critical ≤ 5 min (plus immediate manual contact),
  High ≤ 15 min, Normal ≤ 60 min; a missed target escalates to the deputy. The duty roster lives on
  the event (organizer primary and deputy, venue, each team; coverage window, verified contact,
  fallback owner). The event lead records actual start and end (P5.3, built: `event.run`; P12.2 adds the assigned-lead check and venue and club leads reporting times).
- Fills: Operational Alerts; the Event-Day Coordination page; the R03 close-out report (P12.4). Golden scenario: the turnstile incident.
- **Frontend ready (2026-12-04):** the Event-Day Coordination page exists
  (`frontend/src/features/organizer/eventday/`, browser tests `frontend/e2e/organizer/event-day.spec.ts`).
  - Live today, from `GET /api/v1/organizer/venues/`: the event list, start times and venue-local times, readiness per event, "Needs Your Decision" (readiness problems and submitted checks) and the venue part of the checklist.
  - Waiting for this work package: the run of show, exceptions, on-schedule status and live operations. They read the `eventDay` entry in `endpoints.ts` (now `null`) in the shape of `EventDayData` in `frontend/src/features/organizer/api/types.ts`. When P12.2 delivers it, fill that entry, map the response in `organizerApi.ts`, and enable "Log exception" and "Show Live Only".
  - The page lists only events whose venue readiness is set up (it says so on the page). `GET /api/v1/events/?from=&to=` (P5.8) now returns the organizer's events by their local date across competitions; connecting the page to it (with a "readiness not set up" state in its panels) is the next step, before P12.2.

### P12.16 Team & Access, first slice
- **Code:** `backend/organizations/services.py`, `backend/organizations/selectors.py`, `backend/organizations/api/`, `backend/organizations/migrations/0005_team_access.py`, `backend/workspaces/organizer/team_access.py`, `backend/activity/services.py`, `frontend/src/features/organizer/team/`, `frontend/src/features/organizer/api/organizerApi.ts`
- **Tests:** `backend/organizations/tests/test_team.py`, `backend/access/tests/test_permission_matrix.py`, `frontend/e2e/organizer/team-access.spec.ts`
- `GET /api/v1/organizer/team-access/` (`membership.view`): members and open invitations, roles as permission groups with member counts, the roles the signed-in member may give, and per row whether they may change it.
- `POST /api/v1/invitations/` and `POST /api/v1/invitations/{id}/revoke/` (`invitation.manage`); `PATCH /api/v1/memberships/{id}/` (role) and `POST /api/v1/memberships/{id}/remove/` (`membership.manage`). All take an `Idempotency-Key`; membership edits state `version` (409 when stale).
- Delegation defaults (D-053): roles that manage access stay with Zoiko, never your own access, whole-organization grants. New event `membership.role_changed`; the activity feed shows it.
- Demo account `access@zoikosports.test` (access administrator and owner at Riverside Invitational, since P12.3).
- Since then (P12.3, D-058): the 11 roles, delegation rules, access requests, ownership transfer, step-up and 72-hour invitations replace the D-053 defaults. Not yet: scoped and temporary grants (P12.17); invitation email beyond the console backend (P7.2, sending off until the IT gate, D-059).

### P12.3 Participating Organizations and Team & Access
- **First slice delivered as P12.16** (D-053): the team screen, self-service invitations, role changes and ending access.
- **Progress (2026-12-18, Developer B): role catalogue.**
  - Doc 08's 11 roles with their permissions (`access/migrations/0004_doc08_roles.py`); the 7 seed roles kept unassignable without permissions (`0005_retire_seed_roles.py`).
  - Several roles per member: `organizations.MembershipRole`; `Membership.role` stays the primary role; permissions are the union. Sessions (`contexts[].roles`), the team row (`roles`) and `PATCH /api/v1/memberships/{id}/` (`roles`) carry them; `membership.granted` and `membership.role_changed` gain optional `roles` / `previous_roles`.
  - Mapping migration (D-062, `organizations/migrations/0007_doc08_role_mapping.py`): the earliest active access manager of each organization also becomes `org_owner`; organizations without one get no owner, and `manage.py organizations grant-owner` names one. Intended access changes: organizer coordinator (now competition manager) loses `readiness.review`; venue manager (now venue lead + readiness reviewer) gains `readiness.view` and `readiness.review`.
  - Venue `readiness_reviewer` permissions follow the draft matrix until P12.15 refines them.
- **Progress (2026-12-22, Developer B): delegation, access requests and ownership (part 2).**
  - **Delegation (D-058)** in `organizations/policies.py`: an owner gives any offered role but ownership; an access administrator gives only viewer, competition manager, venue contributor, team coordinator and event participant, and changes only members whose roles all lie within that list. Nobody changes their own access (403 `own_access`); the last active owner can't be removed or lose ownership (409 `last_owner`). Replaces D-053.
  - **Step-up:** `POST /api/v1/me/step-up/` re-checks the password (audited, `auth` throttle); privileged grants, their approval and ownership transfer need it within 5 minutes (403 `step_up_required`).
  - **Privileged grants** (access administrator, schedule reviewer, readiness reviewer, venue lead, event lead) from an owner become an access request (202) that a second owner approves; nothing changes or is emailed until then. With no second owner the request says so (`awaits_security`) and Zoiko decides with `manage.py organizations approve-request` / `decline-request` (D-062).
  - **Access requests** (`organizations.AccessRequest`, `AccessRequestRole`, migration `0008_access_requests.py`): kinds role change, invitation, access request (a member asks for roles; an owner or access administrator who may give them decides) and ownership transfer. They lapse after 72 hours; one open request per member or address and kind; never decided by the requester or the member concerned; a member changed since the request is canceled on approval with the reason in `decision_note`. Endpoints under `/api/v1/access-requests/` (create, approve, decline, cancel, accept); the team screen lists open ones with what the viewer may do, and `reviews_due` counts those they may decide. Events `access_request.created` / `access_request.decided` (activity feed).
  - **Ownership transfer:** `POST /api/v1/memberships/{id}/transfer-ownership/`; the nominee accepts, a second owner (or Zoiko) approves, and ownership moves at once; the nominating owner keeps their other roles.
  - **Invitations:** several roles each (`InvitationRole`, backfilled), 72 hours by default (`INVITATION_TTL_HOURS`, 1–720; operator `--expires-hours`); pending 7-day invitations keep their expiry. `POST /api/v1/invitations/{id}/resend/` sends a new link and revokes the earlier one; on acceptance a member inviter's right to give the roles is checked again.
  - **Frontend:** role checkboxes with a "Needs approval" tag, the password dialog, pending approvals with approve / decline / accept / withdraw, "Request a Role", resend and transfer ownership (`frontend/src/features/organizer/team/`).
  - **Demo:** `owner@zoikosports.test` (Oscar Owner) is Riverside Invitational's second owner.
  - **Tests:** `organizations/tests/test_delegation.py`, `test_team.py`, `test_invitations.py`, the permission matrix, `frontend/e2e/organizer/team-access.spec.ts`.
  - **Kept by choice (2026-12-22):** the Individual workspace and its sign-in tile stay (D-024, D-058 update); D-058's "account only" waits for a product decision.
  - **Moved out:** scoped and temporary grants to P12.17 (⏸ Deferred). Participating Organizations' linking and "Send Invite" follow P5.4 and P7.2 (below).
- **Specified by Doc 08** (role catalogue, capability and delegation matrix, WF-08A–C, tests A01–A08). Participating Organizations is only partly specified (venue and team references in Doc 01, event sharing in Doc 08, Doc 10).
- **Decided (D-058):** Doc 08's 11 roles replace the 7 seed roles of D-039; migration mapping, step-up
  and the single-owner case in D-062.
- Delegation rules:
  - an access admin assigns only allowlisted roles and never their own;
  - there is always at least one owner;
  - ownership transfers need the nominee to accept and an independent approval;
  - privileged grants need a fresh sign-in and an independent approval.
- Grants can be scoped to a competition, event, venue or team, with an expiry for temporary participants (proposed: event close + 7 days). Deferred to P12.17.
- Revoking takes effect at once: the authorization version is bumped and caches and live connections are cleared.
- Doc 08 also resolves, now decided (D-058):
  - Individual is an account only (replaces D-024; the Individual sign-in tile goes). **Kept by choice (2026-12-22):** the workspace and tile stay for now;
  - invitations expire after 72 hours (replaces D-026); a resend revokes the earlier token;
  - linking a reference record needs the proposer, the organizer's owner and the candidate's owner;
  - separation of duties across one person's memberships.
- Also delivers the self-service invitation API deferred from P2 (P2.7, D-032).
- The first API that edits organizations and memberships: give those tables a `version` column (VersionedModel, 409 on stale edits), as the schema audit noted (D-046).
- **Participating Organizations frontend ready (2026-12-04):** `frontend/src/features/organizer/participants/`, browser tests `frontend/e2e/organizer/participants.spec.ts`.
  - Live today, from `GET /api/v1/organizer/venues/`: the venue organizations hosting the organizer's events, their competitions, countries and regions, the events each one hosts, and the regional breakdown.
  - Waiting for participation (P5.2/P5.4) and this work package: clubs, federations and partners; participation status; contacts; reviews; activity; "Add Organization" and "Send Invite".
  - The page reads the `participants`, `addParticipantOrganization` and `inviteParticipant` entries of `endpoints.ts` (now `null`), in the shapes `ParticipantsData`, `NewParticipantOrganization` and `ParticipantInvite` of `frontend/src/features/organizer/api/types.ts`.
  - Decided (D-058, D-061): COMP_MANAGER adds references and proposes links; owners approve and accept; standalone contacts, reviews and Export Directory are removed; only the minimum operational contact stays.
  - Delivered in two steps: "Add Organization" and the directory with participation status come with P5.2/P5.4 (reference organizations and participation, D-055); "Send Invite" comes with this work package and email (P7.2, D-059).
  - When connecting: the page's refresh re-reads only the venues data (`ParticipantsPage.tsx`, `refresh={venues.refresh}`); it must also refresh `participants`, or an added organization will not appear until reload. "Send Invite" depends on email delivery (P7.2, D-059); "Export Directory" is removed (D-061).

### P12.17 Scoped and temporary grants
- **Deferred (2026-12-22, split from P12.3):** a role limited to a competition, event, venue or team, with an expiry for temporary participants (D-058: no later than event close + 7 days).
- Today every grant covers the whole organization; the Team & Access page says "Limiting access to some competitions comes later".
- Needs participation and event sharing (P5.4); revoking at expiry bumps the authorization version like any other revoke.

### P12.4 Reports and audit exports
- **Specified by Doc 11** (tests RP-01 to RP-06). Planned module `backend/reports/`.
- Three fixed, read-only reports:
  - R01 Fixture Publication Register: one row per published revision in a period, in a chosen time zone;
  - R02 Operational Obligations Snapshot: exactly K02/K03, plus K04 and K05;
  - R03 Event Close-out Record: one closed session from P12.2.
- Also: saved filter presets and a stable snapshot per run (refreshed at most every 15 minutes, proposed).
- CSV export jobs run in the worker: Queued → Processing → Ready / Failed / Canceled; then Ready → Expired (24 h) / Revoked.
  - Cells that start like a formula are neutralized.
  - A download re-checks the current permission and scope.
- **Decided (D-060):** export files on the P12.8 storage; retention per P11.9. Undefined figures are hidden (D-057).

### P12.5 Venue and Club & Team workspaces
- **Specified by Doc 09** (Venue Operator, Dashboard 14, tests V09-01 to V09-07) and **Doc 10** (Team / Club, Dashboard 15, tests C10-01 to C10-07).
- Venue: assigned events (published assignments in the next 7 venue-local days), a calendar, pending allocation responses, and its own readiness (from P12.11).
- Club: "My fixtures" with a team selector, pending consultations, change requests through P6.2. No rosters and no scoring.
- Responses are recorded by P6.6; these workspaces add the screen endpoints and the club–team resolution.
- **Decided (D-056, D-058):** venues and clubs see only their assigned scope; VENUE_LEAD confirms allocations, VENUE_CONTRIBUTOR updates checks, TEAM_COORDINATOR answers consultations; venue-only details never reach organizer counts.
- Fills the workspace switcher's other workspaces (today they open a placeholder page).

### P12.6 Internal Administration
- **Specified by Doc 12** (Dashboard 16, tests SA-01 to SA-08). Planned module `backend/staff/`: a separate staff realm. Customer sessions are refused there, and staff sessions are refused at customer write APIs.
- Five staff roles: SUPPORT_AGENT, PLATFORM_OPERATOR, SECURITY_REVIEWER, STAFF_ACCESS_ADMIN, AUDIT_REVIEWER. No access to customer data by default.
- Temporary access:
  - Requested → Approved → Active → Expired / Revoked / Ended, or Requested → Denied / Withdrawn;
  - proposed maximum 60 minutes;
  - a fresh MFA check;
  - an independent reviewer; no self-approval;
  - no renewal: a new request each time.
- Support cases: Open → Assigned → In progress → Resolved → Closed. Closing a case revokes its grants.
- Incidents: Open → Investigating → Mitigated → Resolved → Closed.
- Staff audit view; service status read from the real monitoring (P11.4).
- No impersonation, wildcard access, password retrieval, raw database edits or global export.
- **Decided (D-058, D-060):** separate staff identity with MFA; case-based read grants of at most 60 minutes with independent approval; no impersonation or customer decision writes; customer SSO deferred. It also hosts the governed Security approval for privileged grants and link disputes (D-062).
- Replaces the operator command (`manage.py organizations`) for verifying and suspending organizations, and the Django admin (D-043).

### P12.7 Settings, Documents and Help
- **Settings: specified by Doc 13** (tests ST-01 to ST-06). Added to `organizations` rather than a new module.
  - Display name (1–120 characters).
  - Read-only organization ID, type and registered country.
  - Optional operational contact email (≤ 254 characters, visible only to authorized members).
  - Default display IANA time zone; date format (locale default / 12-hour / 24-hour).
  - A personal override wins over the organization default, which wins over UTC.
  - Saving sends the expected version; a stale save answers 409 and shows both values.
  - Changing a setting never changes fixture times, access, obligations or past decisions.
- Not in Settings: retention, residency, SSO, security thresholds and approval rules (they are company decisions).
- **Decided (D-061):** essential Settings kept, with links to Team & Access and notification
  preferences. Documents removed (evidence and report downloads stay); Help becomes a "Contact
  support" link; Sports Hub and Media deferred. Removed and deferred routes are blocked on the server
  too.

## Exit criteria

Each module defines its own when it starts; every module must pass the permission matrix (P3.8) and the golden-event tests.

## Acceptance evidence

(One block per module when accepted.)

**Venue readiness (P12.1)**

- 2026-11-27 backend `scripts/ci.sh` (with image build and Trivy scan): ruff, mypy, Django checks, tracker, event catalogue, migrations, OpenAPI zero warnings and matching, **359 tests OK** (2 skipped), **96% coverage**, `pip-audit` clean, image scan clean.
- 2026-11-27 frontend `scripts/ci.sh`: lint, type check, build, 0 npm vulnerabilities, image scan clean.
- 2026-11-27 browser tests: **196 passed, 14 skipped, 0 failed** (Venues & Readiness on live data on desktop, tablet and mobile).
- 2026-11-27 local Docker stack (nginx → API → PostgreSQL 16 → worker): migrations and seed applied to an existing database; the screen endpoint answered 200 (median 128 ms over 10 reads); Northfield showed 14 of 16 checks; an update request returned 201, its retry with the same key was replayed, and the line reached Northfield's activity feed through the worker; the venue manager got 403 on the organizer screen.

## Progress log

(One line per merged pull request.)

- 2026-11-27 · P12.1 · PR #7 · venue readiness module, screen endpoint, update requests; Venues & Readiness page connected (D-047).
- 2026-12-11 · P12.10, P12.11 · PR #10 · organizer review of readiness checks; the Venue workspace's own readiness, evidence and requests (D-050). P12.12 set-up and P12.13 detail and cap merged too; each keeps an open item.
- 2026-12-15 · P12.16 · PR #12 · Team & Access first slice: team screen, invitations, role changes, ending access (D-053).
- 2026-12-16 · P12.13 · PR #12 · scale targets proven at 500 venue-event pairs: 71 bytes a pair, p95 223 ms, the board in 5 queries at any size; the details panel shows its loading state and retries.
