# readiness

**Purpose:** venue readiness for events: the venue's checklist, the evidence it submits, the
organizer's review, and the organizer asking a venue for an update. Feeds the Organizer's
Venues & Readiness page.
**Built in:** P12.1 ([roadmap](../docs/roadmap/P12-remaining-modules.md)), on the defaults of
[D-047](../docs/decisions/D-047-venue-readiness-defaults.md). **Owner:** Developer A.

## Models

| Model | Notes |
|---|---|
| `VenueReadiness` | One venue for one event (unique). Owned, for permissions, by the event's organizer |
| `ReadinessCheck` | `position`, `title`, `state` (open, submitted, accepted, changes_requested), `shared` (visible to the organizer), `critical`, `due_at`, `submitted_at`, `reviewed_at`, `note`. CHECKs: valid state, submitted/reviewed states have their times |
| `ReadinessEvidence` | A record of something submitted for a check (no files yet: P12.8) |
| `UpdateRequest` | `message`, who asked and for which organizer |

## Public interface (other modules may use)

| Function | Kind | What it does |
|---|---|---|
| `services.open_readiness(event, checks)` | write | The venue's checklist (1–100 `CheckSpec`s); returns `(readiness, created)`; 409 `venue_not_on_platform` for an event at an unlinked venue record (P5.2) |
| `services.submit_evidence(check, title)` | write | Check → submitted (409 once accepted) |
| `services.review_check(check, accepted, note)` | write | Submitted → accepted, or changes_requested with a note (409 otherwise) |
| `services.request_update(readiness, message, actor, context)` | write | The organizer asks the venue (message 1–500 characters) |
| `selectors.board(context)` | read | Everything the page shows, from shared checks only (statuses, attention, today's activity, regions); 5 queries at any size, counts done by the database, so a queue row's `checks` holds only its problems and `total` the count (P12.13: p95 223 ms at 500 pairs) |
| `selectors.readiness_labels(ids)` | read | (event name, venue name) by readiness ID, for consumers (notifications) |
| `selectors.visible_readiness(context)` / `readiness_record(context, id)` | read | Scoped through `access`: the organizer's own events, not cancelled |
| `selectors.shared_check(context, id)` | read | One shared check of visible readiness (private checks look unknown) |
| `selectors.check_titles(ids)` | read | For event consumers |

## Endpoints

| Endpoint | Purpose |
|---|---|
| `POST /api/v1/venue-readiness/{id}/update-requests/` | `{"message": "Upload the renewed certificate."}` → 201 `{"id", "readiness_id", "message", "created_at"}`. Needs `readiness.request_update` and an `Idempotency-Key`; another organizer's readiness answers 404 |
| `GET /api/v1/venue-readiness/{id}/` | One record's shared checks for the organizer's details panel (P12.13). Needs `readiness.view` |
| `GET /api/v1/venue-readiness/setup-options/` | Upcoming events at a venue organization whose venue has no checklist, and the suggested checks (P12.12, D-049; events at venue records are left out, P5.2). Needs `readiness.setup` |
| `POST /api/v1/venue-readiness/` | `{"event_id", "checks": [{"title", "critical"}], "due_at"}` → 201 the new readiness, or 200 the existing one (P12.12). Needs `readiness.setup` and an `Idempotency-Key`; a cancelled or started event 409 `event_not_upcoming` |
| `POST /api/v1/readiness-checks/{id}/evidence/` | `{"title": "Fire NOC 2026"}` → 201 `{"id", "check_id", "title", "check_state", "created_at"}` (P12.11, D-050). Needs `readiness.submit` and an `Idempotency-Key`; another venue's check 404; an accepted check 409 `check_already_accepted` |
| `POST /api/v1/readiness-checks/{id}/review/` | `{"accepted": true}` or `{"accepted": false, "note": "The report is unsigned."}` → 200 `{"id", "readiness_id", "title", "state", "note", "reviewed_at"}` (P12.10). Needs `readiness.review` and an `Idempotency-Key`; a private or another organizer's check answers 404; a check that is not submitted 409 `check_not_submitted` |

The pages' reads are screen endpoints: `GET /api/v1/organizer/venues/` (`workspaces/organizer/venues.py`)
and the venue's `GET /api/v1/venue/readiness/` and `/{id}/` (`workspaces/venue/readiness.py`).

## Events, permissions, audit

- **Events published:** `readiness.opened` (scope: organizer), `readiness.check_submitted` (scope:
  venue), `readiness.check_reviewed` (scope: venue), `readiness.update_requested` (scope: venue).
  Payloads carry IDs only (never the request message), with `venue_id` and `organizer_id`.
- **Consumed by** `activity.feed`: update requests and reviews become lines in the venue's feed.
- **Permissions** (`policies.py`, migrations `0002`–`0005`): `readiness.view`,
  `readiness.request_update`, `readiness.review` and `readiness.setup`, held by
  competition_director and organizer_coordinator; `readiness.venue_view` and `readiness.submit`,
  held by venue_manager and venue_staff (D-050).
- **Audit:** every write (`readiness.opened`, `.check_submitted`, `.check_reviewed`, `.update_requested`).

## Tests

| File | Covers |
|---|---|
| `tests/test_readiness.py` | State rules, database constraints, golden 16/14 sharing, statuses and severities, today's activity across time zones, scoping, the update-request API (idempotency, refusals, feed), the review API (accept, send back with a reason, 404 for private and other organizers' checks, 409, idempotency, feed wording) |
| `tests/fixtures.py` | The golden event's readiness, used by `workspaces` tests too |

## Known gaps

Each is a tracked work package with acceptance criteria in
[roadmap/P12](../docs/roadmap/P12-remaining-modules.md):

- **P12.9:** the queue drops only cancelled events (`visible_readiness()`); finished events and
  cancelled competitions stay. No rate limit on update requests.
- **P12.11:** a venue cannot see its own readiness, and `UpdateRequest` is read nowhere (the
  message never reaches the venue).
- **P12.12:** `open_readiness()` is called only by the demo seed; there is no checklist set-up.
- **P12.13:** the screen response carries every checklist (about 1.9 KB per venue).
- **P12.14:** overdue is computed at read time; no `readiness.check_overdue` event for P7/P8.
- Evidence files, storage and malware scanning: P12.8 (GI3). Evidence submission by the venue:
  P12.5.
