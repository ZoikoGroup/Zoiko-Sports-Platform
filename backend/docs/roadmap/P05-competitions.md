# P5 — Competitions and event participation

| Phase | Status | Owner | Needs | Decisions | Unlocks |
|---|---|---|---|---|---|
| P5 | 🔄 In progress | A | P3, P4 | C01, C02 (answered: D-055, D-057) | Competitions & Events page |

**Objective:** competitions, events and the second security gate, "an organization does not equal an event".

**Layer:** L4. **Track:** domain (A).

**Entry criteria:** P3 and P4 merged.

**Specified by:**
- Doc 01, Competitions & Events: domain model §02, lifecycles §03, listing WF-01, create competition WF-02, event detail WF-03, reference catalogue §07, access §08, tests T01–T08.
- Doc 14, Company Decisions: C01 and C02, the minimal create fields §03, reference-data rules §04, the 26-sport seed §05.

Older sources: FSD §12, HO §08, FSD T04/T05/T07/T08.

**Company decisions (answered 2026-12-15, recorded 2026-12-18):**
- **C01 → D-055:** Competition → Event → Fixture, no edition level. Competition Draft → Active / Canceled; Active → Completed / Canceled; Completed, Canceled → Archived. Event Draft → Scheduled / Canceled; Scheduled → In progress / Canceled; In progress → Completed / Abandoned. Nothing changes state because time passes. Reference-only venues and teams, linked only by consent (D-058). Competition local start and end dates (optional in Draft, required for Active).
- **C02 → D-055:** exactly 24 sport keys (BASKETBALL and SOCCER enabled), ISO 3166-1/-2, UN M49, US only for live creation (California first). Draft needs name, sport, country and IANA zone.
- **Actual start and end → D-057:** recorded by the event lead, corrected only with a second, independent event lead.
- Teams and venue resources: D-062. The built D-047 subset stays until P5.1–P5.3 replace it with upgrade migrations.
- **Order:** steps 3 and 4 of D-063.

## Work packages (in order)

| ID | Work package | Status | Owner | Depends on | PR / commit |
|---|---|---|---|---|---|
| P5.1 | Reference data: sports, countries, regions, time zones | 👀 In review | A | P3; C02 | PR #14 |
| P5.2 | Competition, event and event-participation tables | 👀 In review | A | P5.1; C01 | PR #14 |
| P5.3 | Lifecycle transitions defined as data (allowed from/to pairs) | 👀 In review | A | P5.2; C01 | PR #14 |
| P5.4 | Services: create competition, create event, invite/accept/revoke participation | 🔄 In progress | A | P5.3, P4 | PR #7 (create, schedule); 4fc0f2c (409 on a closed competition) |
| P5.5 | Event participation added to the policy engine as the second gate | ⬜ Pending | A | P5.2, P3.2 | |
| P5.6 | First endpoints: list and create competitions, list and schedule a competition's events | ✅ Done | A | P5.4 | PR #9 |
| P5.7 | Competitions & Events screen endpoint, shaped like the frontend view model | ⬜ Pending | A | P5.8, P5.2 | |
| P5.8 | Competition details and filters, the organizer's events by local date, venue choices; "Create Event" connected | ✅ Done | A | P5.6 | PR #9 |

### P5.1 Reference data
- **Code:** `backend/reference/`, `backend/competitions/models.py`, `backend/competitions/services.py`, `backend/competitions/migrations/0003_reference_values.py`, `backend/competitions/migrations/0004_reference_keys.py`, `frontend/src/features/organizer/competitions/CreateDialogs.tsx`, `frontend/src/features/organizer/api/organizerApi.ts`
- **Tests:** `backend/reference/tests/`, `backend/competitions/tests/test_competitions.py`, `backend/competitions/tests/test_migrations.py`, `backend/access/tests/test_permission_matrix.py`, `frontend/e2e/organizer/competitions.spec.ts`
- **Built (2026-12-19), step 3 of D-063:**
  - New module `backend/reference/` (README there). Tables `Sport`, `Region`, `Country`, `Subdivision` and `ReferenceImport`, loaded from versioned files in `reference/data/` by migration `0002_load_reference_data`.
  - **Sports:** exactly the 24 keys of D-055 (Doc 14 V1.0) with label, aliases, participant model, status and effective date; BASKETBALL and SOCCER are `enabled`. Keys are never reused: a key missing from a newer file is retired, not deleted.
  - **Countries:** 249 ISO 3166-1 codes with alpha-3 and numeric codes, from the UN M49 overview (retrieved 2026-12-19) plus TW. Each country keeps its M49 region, sub-region and intermediate region, and the workspace region (`operating_region`) worked out from them: Americas split at South America (005). Only US is `enabled` for live creation.
  - **Regions:** the 29 UN M49 regions with their parents.
  - **Subdivisions:** the 57 ISO 3166-2:US codes (50 states, DC, 6 outlying areas). Other countries come when a market opens.
  - **Time zones:** IANA identifiers from the installed `tzdata` (its version is reported), per country from `zone.tab`, limited to the zones the platform accepts. A country is only a selection aid: the zone is always chosen.
  - **Imports:** `manage.py reference status` and `manage.py reference import [--dry-run]`. Each import records dataset, version, source, SHA-256 checksum, counts added/changed/retired and time; an unchanged file is skipped; a bad file changes nothing. Retired codes stay readable.
  - **API** (signed in with a workspace context, `Cache-Control: private, max-age=300`): `GET /api/v1/reference/sports/`, `GET /api/v1/reference/countries/`, `GET /api/v1/reference/countries/{code}/` (with subdivisions), `GET /api/v1/reference/time-zones/?country=`. Each answers `{version, results}`; `?include_retired=true` adds retired rows.
  - **Competitions:** `Competition.sport` and `Event.country` are now foreign keys to the reference tables. Creating a competition needs an active sport key (any case; `SOCCER`); scheduling an event needs an ISO country with an M49 region, and the server sets the event's `region` from it (a `region` sent by a client is ignored). Upgrade migration `0003_reference_values` maps old values (D-046) and stops, listing the rows, if any value has no match.
  - **Frontend:** both create forms load sports and countries from the API (pilot sports listed first); Create Event shows the region the server will derive and offers the country's own time zones first.
- **Decided while building (🟡, recorded here):**
  - The old sport code `football` maps to `SOCCER` (the demo seed used it); the other old codes map by upper case.
  - TW (not in M49) and AQ (no M49 region) are listed, but events there are refused: no region can be derived.
  - "Enabled" (pilot sport, live market) is checked when a competition is activated (P5.3), not at creation, so drafts can use any active key.
  - Disciplines, families and allowed formats come with formats in P6.
- A region filter never grants access.

### P5.2 Tables
- **Code:** `backend/competitions/models.py`, `backend/competitions/migrations/0005_competition_model.py`, `backend/competitions/migrations/0006_competition_values.py`, `backend/competitions/migrations/0007_competition_rules.py`, `backend/competitions/services.py`, `backend/competitions/selectors.py`, `backend/competitions/events.py`, `backend/competitions/api/`, `backend/readiness/services.py`, `backend/readiness/selectors.py`, `frontend/src/features/organizer/competitions/CreateDialogs.tsx`, `frontend/src/features/organizer/api/organizerApi.ts`
- **Tests:** `backend/competitions/tests/test_model.py`, `backend/competitions/tests/test_records_api.py`, `backend/competitions/tests/test_api.py`, `backend/competitions/tests/test_migrations.py`, `backend/access/tests/test_permission_matrix.py`, `frontend/e2e/organizer/competitions.spec.ts`
- **Built (2026-12-21), step 4 of D-063:**
  - **`Competition`** (D-055 1.1, 2.5): owner organization, name (1–120), sport key, country, optional subdivision (ISO 3166-2 of that country), IANA time zone, season label (60), description (1000), local start and end dates, status, `archived_from`, version. States: `draft`, `active`, `completed`, `canceled`, `archived` (an archived competition keeps its outcome, `completed` or `canceled`, in `archived_from`). A new competition is a **Draft**; dates are optional in Draft and required for Active and Completed (database rule). No edition table.
  - **`Event`** (D-055 1.2, D-057): at a venue organization (`venue`) **or** at one of the organizer's venue records (`venue_record`), at least one; states `draft`, `scheduled`, `in_progress`, `completed`, `abandoned`, `canceled`; actual start and end, each with when it was recorded, by whom and its source (`event_lead` or `correction`). Database rules: no actual times before the event starts, a start without an end while in progress, both when abandoned; the end is after the start; each recorded time has its recorder and source. Scheduling checks that the local start day, in the competition's zone, is within the competition's dates (`starts_at` field error).
  - **`VenueRecord`** (D-055 1.4): a venue that is not on the platform, owned by an organizer: name, city, country, optional subdivision, IANA zone; optionally linked to its verified venue organization (`linked_organization`, `linked_at`, set together).
  - **`Team`** (D-062): name and sport key; held by a club (`kind=club`) or kept by an organizer as a reference team (`kind=reference`); only a reference team can be linked to a verified club.
  - **`EventParticipation`** (invited, accepted, declined, revoked; one per event and organization) and **`LinkRequest`** (D-058: venue record or team, candidate organization, proposer, approver who is not the proposer, responder, expiry; one pending request per record): tables and database rules only. Their services and endpoints are P5.4 and P5.5.
  - **API:** `POST /api/v1/competitions/` takes `country`, `time_zone` (required), `subdivision`, `season_label`, `description`, `start_date`, `end_date`; responses carry them with `archived_from`. Scheduling takes `venue_id` or `venue_record_id` (exactly one); event responses add `venue_record_id`, `actual_start_at`, `actual_end_at` (`venue_id` is null at an unlinked record). New `GET`/`POST /api/v1/venue-records/` (`competition.view` / `event.create`) and `GET`/`POST /api/v1/team-records/` (`competition.view` / `competition.create`): the acting organization's records by name, `q` (and `sport` for teams); creates are idempotent and audited (`venue_record.created`, `team.created`).
  - **Events:** `event.scheduled` is version 2: `venue_id` and `venue_record_id` are optional (v1 had no consumers).
  - **Readiness:** opening a checklist for an event at an unlinked venue record answers 409 `venue_not_on_platform`; set-up choices list only events at a venue organization; canceled events are left out with the new spelling.
  - **Upgrade (D-046):** `0005` adds the tables and columns, `0006` maps the data, `0007` adds the rules. Event `cancelled` → `canceled`. Competition `planned` → `draft`, `cancelled` → `canceled`; `active`/`completed` take their dates from their events' local days. Country: the organizer's registered jurisdiction, else its first event's country; subdivision: the jurisdiction when it is in that country; zone: its first event in that country, else the country's first IANA zone. It stops, listing the rows, for a name over 120 characters, no country or zone, or a completed competition without events. Reversible while no event is at a venue record.
  - **Frontend:** Create Competition saves country, state (for countries with subdivisions), time zone (the country's own first), season, description and optional dates; it says a new competition is a Draft. Create Event offers only Draft and Active competitions, shows the competition's dates, lists "Venues on Zoiko Sports" and "Your venue records", and "A venue not on Zoiko Sports…" adds a venue record (with the event's city, country and zone) before scheduling at it.
- **Decided while building (🟡, recorded here):**
  - An event may be at an unlinked venue record; venue readiness starts once the record is linked (409 `venue_not_on_platform` until then).
  - Upgrade: `planned` → Draft; an old Active competition stays Active with dates from its events, or becomes Draft if it has none; country and zone as above.
  - Adding a venue record needs `event.create` (it is for hosting events); adding a team needs `competition.create`.
  - `event.scheduled` v2 replaces v1 instead of running both, because nothing consumed v1.
  - The demo competition is created as a Draft on a fresh seed; on an existing database it stays Active with dates from its events.
  - On upgraded data an Active competition's dates are its events' span, so a new event outside it is refused (`starts_at`) until P5.4 lets the dates be edited; a Draft takes events on any date.
  - Not built: a custom region (D-055 2.5 leaves it undefined); participation and link services (P5.4, P5.5). Cancel and abandon reasons and the lifecycle commands came with P5.3.
- Indexes: (owner organization, status) and (competition, start) as before; records and teams by (organization, name); link requests by (organization, status).

### P5.3 Lifecycle as data
- **Code:** `backend/competitions/lifecycle.py`, `backend/competitions/services.py`, `backend/competitions/selectors.py`, `backend/competitions/models.py`, `backend/competitions/events.py`, `backend/competitions/policies.py`, `backend/competitions/migrations/0008_lifecycle.py`, `backend/competitions/migrations/0009_lifecycle_permissions.py`, `backend/competitions/api/`, `backend/reference/selectors.py`
- **Tests:** `backend/competitions/tests/test_lifecycle.py`, `backend/competitions/tests/test_lifecycle_api.py`, `backend/competitions/tests/test_migrations.py`, `backend/access/tests/test_permission_matrix.py`
- **Scope:** one table of allowed moves; the guards of Doc 01 §03 (activate needs a valid sport, dates and an enabled market; complete needs every child final; cancel needs a reason and an impact preview and is blocked while a child is in progress); a parent's cancellation never silently rewrites its children (Doc 14 §02); the event lead's start, complete, abandon and correction commands of D-057.
- **Built (2026-12-21), step 3 of D-063 (Developer A):**
  - **The table** (`competitions/lifecycle.py`): each move is an action with its source statuses and target, exactly the D-055 pairs. Competitions: `activate` (Draft → Active), `complete` (Active → Completed), `cancel` (Draft or Active → Canceled), `archive` (Completed or Canceled → Archived). Events: `schedule` (Draft → Scheduled), `start` (Scheduled → In progress), `complete` and `abandon` (In progress → Completed or Abandoned), `cancel` (Draft or Scheduled → Canceled). Any other move answers 409 `transition_not_allowed` with the status and its `allowed_actions`. Competition and event responses list their next `actions`.
  - **Guards** answer 409 `transition_blocked` with every unmet reason at once (`reasons`: code and message):
    - activate: `sport_not_enabled` (BASKETBALL and SOCCER), `market_not_enabled` (US), `dates_required`, `events_outside_dates` (an event, not canceled, whose local day in the competition's zone is outside the dates);
    - complete: `events_not_finished` (each event must be completed, abandoned or canceled);
    - cancel: `event_in_progress`; a reason (1–500) is required, and the request repeats the preview's `open_events` (409 `impact_changed` if it changed);
    - start: `competition_not_active` (events start only in an Active competition).
  - **Competition cancellation** cancels each not-started event on its own record: version up, its own audit entry and `event.canceled` with `cause: competition_canceled`, the same reason and time. Completed and abandoned events stay as they are. The competition's events are row-locked while the guards are checked, so none can start meanwhile.
  - **Event lead (D-057):** `start`, `complete` and `abandon` record the instant (now by default; never in the future, with one minute allowed for clock skew), the input IANA zone (the event's zone by default), when it was recorded, by whom and the source `event_lead`. The end is on or after the start. Abandoning needs a reason. Canceling is before the start only: a reason and the time it takes effect, never an end time.
  - **Corrections:** `correct-times` changes the actual start and/or end of an event that started, with a reason; the person who recorded a time can't correct it (409 `independent_lead_required`). The source becomes `correction`; the status doesn't change; the previous times are kept in the audit entry. An In-progress event has no end to correct; a Completed event from before D-057 (no times) takes both at once.
  - **Every command** takes the `version` the caller saw (409 `version_conflict` with `current_version`), needs an `Idempotency-Key`, is audited with before and after versions, and publishes its event in the same transaction.
  - **Endpoints:** `POST /api/v1/competitions/{id}/activate/`, `complete/`, `cancel/`, `archive/` and `GET …/cancel-preview/` (`competition.manage_status`); `POST /api/v1/events/{id}/schedule/` and `cancel/` (`event.manage_status`); `POST /api/v1/events/{id}/start/`, `complete/`, `abandon/`, `correct-times/` (`event.run`). Another organization's record is 404. Responses also add the cancel reason and time, the abandon reason, and each actual time's source and zone.
  - **Permissions** (migration `0009`): `competition.manage_status`, `event.manage_status` and `event.run`, granted to competition_director and organizer_coordinator.
  - **Events** (all version 1): `competition.activated` (with the dates), `competition.completed`, `competition.canceled` (time and number of events canceled with it), `competition.archived` (outcome), `event.started`, `event.completed`, `event.abandoned`, `event.canceled` (optional `cause`), `event.times_corrected`; a Draft event moved to Scheduled publishes `event.scheduled`. Reasons stay out of payloads (free text may name people).
  - **Database rules** (migration `0008`, D-046): a cancel reason and time only on a canceled record (an archived competition keeps them); an abandon reason exactly when abandoned; each actual time has its input zone. Rows from before P5.3 pass as they are (a cancellation recorded before P5.3 has neither reason nor time).
- **Decided while building (🟡, recorded here):**
  - `event.run` stands in for the EVENT_LEAD role and goes to the organizer's leads until Developer B's role catalogue (D-062) maps it; the check that the person is the event's **assigned** lead comes with the duty roster (P12.2).
  - Canceling a competition cancels its not-started events explicitly, one by one, after the caller confirms the preview's count, instead of refusing until they are canceled by hand.
  - Starting an event needs its competition to be Active.
  - A correction needs a reason (D-057 only says corrections are audited).
  - A time up to one minute ahead of the server clock is taken as now; later ones are refused.
  - Reasons are kept on the records and in the audit trail, not in event payloads.
  - The Competitions page's status actions come with P5.7, when its list and details drawer connect to the API (they show sample data until then).
  - Not built here: venue and club leads reporting times (P12.2 event day); editing a competition's dates (P5.4 edits), so a Draft without dates can't be activated yet.

### P5.4 Services
- Each write is idempotent (`platform_core.idempotency`), version-checked (`platform_core.concurrency`), audited (P3.7) and emits an event (P4.1).
- First editable resource: add `ETag`/`If-Match` support here (D-015). Docs 02–13 expect 409 or 412 on stale edits.
- Create competition (Doc 14 §03): display name 1–120 characters, sport ID, country and IANA zone (built in P5.2). The owner always comes from the session.
- Duplicate names only warn. Sport becomes fixed once the first fixture exists.
- **Already present (from P12.1, D-047):** `competitions.services.create_competition()` and `schedule_event()` (audited, publishing `competition.created` / `event.scheduled`), plus the `ensure_*` helpers the demo seed uses.
- **Reachable over HTTP since 4fc0f2c (P5.6 first slice):** both services, behind `competition.create` and `event.create`; `schedule_event` now refuses a completed or cancelled competition (409 `competition_closed`).
- **Since P5.2:** `create_venue_record()` and `create_team()` (organizer reference records, D-055 1.4, D-062), and scheduling at a venue record.
- **Since P5.3:** the status moves and the event lead's commands (see P5.3), version-checked with the body's `version`.
- Not present: edits (with `ETag`/`If-Match`), participation (invite/accept/revoke) and link requests (tables exist since P5.2), duplicate-name warnings.
- **Unblocks:** P12.12 (readiness checklist set-up needs events created through the API).

### P5.5 Participation as the second gate
- An organization without accepted participation gets 404 on the event and everything below it.
- Linking a venue or team reference to a real organization needs an authorized representative to accept. Never merge records on name or email alone (Doc 14 §02).
- Link workflow (D-058): COMP_MANAGER proposes, the organizer's ORG_OWNER (not the proposer) approves, the candidate's ORG_OWNER accepts; linking grants no access by itself.

### P5.6 First endpoints
- **Code:** `backend/competitions/api/`, `backend/competitions/migrations/0002_permissions.py`, `backend/organizations/selectors.py`, `frontend/src/features/organizer/competitions/`
- **Tests:** `backend/competitions/tests/test_api.py`, `backend/competitions/tests/test_event_api.py`, `backend/access/tests/test_permission_matrix.py`, `frontend/e2e/organizer/competitions.spec.ts`
- **Built (2026-12-07):**
  - `GET /api/v1/competitions/` (`competition.view`): the acting organization's competitions, newest first, cursor pages.
  - `POST /api/v1/competitions/` (`competition.create`, `Idempotency-Key` required): name and sport code; the owner comes from the workspace, never the body.
  - `GET` and `POST /api/v1/competitions/{id}/events/` (`competition.view` / `event.create`): a competition's events, and scheduling one at a venue organization; another organization's competition is 404; a completed or cancelled competition answers 409 `competition_closed`.
  - The permissions are granted to competition_director and organizer_coordinator (`backend/competitions/migrations/0002_permissions.py`).
  - The Competitions page's "Create Competition" form is connected (name and sport saved; country and dates wait for C02).
  - Code: `backend/competitions/api/`, `organizations.selectors` (`acting_organization`, `organization_by_public_id`). Tests: `backend/competitions/tests/test_api.py`, `test_event_api.py`, the permission matrix, `frontend/e2e/organizer/competitions.spec.ts`.
- The rest of the original "read endpoints" scope moved on 2026-12-08: details, filters, events by date and venue choices to **P5.8**; participation endpoints to P5.4/P5.5; reference lists to P5.1; edition filters to P5.2 (if C01 keeps editions).

### P5.8 Details, filters, events by date, venue choices
- **Code:** `backend/competitions/api/`, `backend/competitions/selectors.py`, `backend/organizations/selectors.py`, `frontend/src/features/organizer/competitions/CreateDialogs.tsx`, `frontend/src/features/organizer/api/organizerApi.ts`
- **Tests:** `backend/competitions/tests/test_directory_api.py`, `backend/access/tests/test_permission_matrix.py`, `frontend/e2e/organizer/competitions.spec.ts`
- **Built (2026-12-08), step 3 of the 2026-12-08 order:**
  - `GET /api/v1/competitions/` gains filters `q` (name contains), `sport`, `status`, `region` (has an event there), and each competition now carries `event_count`, `first_event_at`, `last_event_at` (computed from its events: the page's dates until C02 adds the competition's own). The create response has the same shape.
  - `GET /api/v1/competitions/{id}/` (`competition.view`): one competition; another organization's is 404.
  - `GET /api/v1/events/?from=YYYY-MM-DD&to=YYYY-MM-DD` (`competition.view`): the organization's events across its competitions whose start, **in the event's own time zone**, falls in the range (both ends included, at most 92 days); optional `competition`, `region`, `status`; soonest first, cursor pages. A coarse UTC window keeps the `(competition, starts_at)` index useful before the exact local-date test (PostgreSQL `timezone()`).
  - `GET /api/v1/events/venue-options/` (`event.create`): active venue organizations by name, `q` searches; `id`, `name`, `country` (from the registered jurisdiction). **Assumption until C01 (D-047):** any active venue organization may host; C01 may add organizer-owned reference venues.
  - Event responses also carry the competition's name (`competition`).
  - **Frontend:** the "Create Event" form is connected. It loads its competitions and venues from the two endpoints above when it opens, collects city, country (which sets the region), IANA time zone, local date and start time, converts them to the UTC instant (refusing a local time skipped by a clock change), and sends an `Idempotency-Key`. The invented "Status" field is gone: new events are Scheduled. Centered dialogs now scroll on small screens.
  - Code: `backend/competitions/api/` (`views.py`, `serializers.py`, `urls.py`, new `event_urls.py`), `backend/competitions/selectors.py` (`visible_competitions` filters, `organizer_events`), `backend/organizations/selectors.py` (`active_venues`), `backend/config/urls.py`; frontend `features/organizer/competitions/CreateDialogs.tsx`, `api/endpoints.ts`, `api/organizerApi.ts`, `api/types.ts`, `format.ts` (`localStartToInstant`).
  - Tests: `backend/competitions/tests/test_directory_api.py` (14), the permission matrix (3 new routes), `frontend/e2e/organizer/competitions.spec.ts` (Create Event end to end, clock-change refusal, server refusal).
- **Event-Day event list (2026-12-21, D-063 step 1):** the Event-Day page lists events from `GET /api/v1/events/` (`eventsByDate`, following cursor pages), each joined with its venue readiness. An event whose venue has no checklist shows "No checklist", and nothing to review. A role that can't read the events list falls back to readiness rows, and the page says so. Cancelled events are left out. Code: `frontend/src/features/organizer/eventday/`, `api/organizerApi.ts`, `api/venuesMapping.ts`; tests: `frontend/e2e/organizer/event-day.spec.ts` (2 new).

### P5.7 Screen endpoint
- `GET /api/v1/organizer/competitions/`, one permission-filtered call that fills the page. Planned location: `backend/workspaces/organizer/competitions.py` (one file per screen).
- Connect the page: set the `competitions` entry in `frontend/src/features/organizer/api/endpoints.ts` (`createCompetition` and `createEvent` are already connected) and map fields in `organizerApi.ts`.

### What the built Competitions page needs (audit 2026-12-08)
The page was built before the API. Compared with the API today (detail in [architecture.md](../architecture.md), "What the built pages need from the backend"):

| Need | API today | Change | Work package |
|---|---|---|---|
| Directory rows: country, region, city, time zone, start and end dates, organization count, events, history | List returns name, sport, country, subdivision, zone, season, description, dates, status (P5.2), event count, first and last event start (P5.8) | Screen endpoint; organization count from participation | P5.7, P5.4 |
| Status labels and actions | ✅ The D-055 states (P5.2) and their moves (P5.3): each record lists its next `actions`; one endpoint per move, plus the cancel preview | Show the labels and buttons once the list and drawer connect | P5.7 |
| "Create Event" form | ✅ Connected (P5.8); venue records listed and added from the form (P5.2) | — | — |
| "Create Competition" fields | ✅ Sport, country, state, zone, season, description and dates saved (P5.1, P5.2) | — | — |
| Filters and counts (search, sport, status, region; upcoming, awaiting review) | Server filters exist (P5.8); the page still filters in the browser until its list connects | Totals in the screen endpoint | P5.7 |
| Recent updates | — | Read `GET activity/` (exists) | P5.7 |
| Per-competition history (details drawer) | The activity feed filters by record and returns the target (P4.6) | Subscribe the feed to `competition.created` and `event.scheduled`, then read `GET activity/?target_type=competition&target_id=…` | P5.7 |
| Participating Organizations "Add Organization" | `POST venue-records/` and `POST team-records/` (P5.2) | Connect the page; linking by consent | P5.5 |
| Overview totals (registered teams, countries) and fixtures' home and away | Team records exist (P5.2) | Counts in the Overview endpoint; fixtures in P6 | P9, P6 |

## Exit criteria

- [ ] Doc 01 T01–T08 pass:
  - model;
  - states;
  - draft and publish visibility (with P6);
  - tenancy;
  - conflicts and retries;
  - geography and daylight saving;
  - accessibility (frontend);
  - no regression in readiness or sign-in.
- [ ] A double-submitted create produces exactly one record.
- [ ] Club C gets 404 on every path.
- [ ] Directory responds in under 300 ms for 95% of requests at pilot volume (assumption: 500 competitions and 5,000 events per organization), with a constant query count.
- [ ] The Competitions & Events page renders entirely from the API.

## Frontend unlocked

- Competitions & Events: directory, details drawer, create competition, create event, planning summary.
- Overview: Upcoming Events.

## Acceptance evidence

(Filled when the phase is accepted.)

## Progress log

(One line per merged pull request.)

- 2026-12-09 · P5.6, P5.8 · PR #9 · competitions and events list, create and details; filters; events by local date; venue choices; both create forms connected.
