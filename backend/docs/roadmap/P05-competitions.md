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
| P5.2 | Competition, event and event-participation tables | 🔄 In progress | A | P5.1; C01 | PR #7 (subset) |
| P5.3 | Lifecycle transitions defined as data (allowed from/to pairs) | ⬜ Pending | A | P5.2; C01 | |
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
- Planned code: `backend/competitions/`.
- `Competition`: owner organization, name, sport, country, subdivision, IANA zone, season label, description, local start and end dates, status, version (D-055). No edition table.
- `Event`: competition, name, IANA zone, scheduled start, actual start and end with recorder and source (D-057), status.
- `EventParticipation`: invited, accepted, revoked.
- Reference-only venues and teams (organizer-scoped), and `Team` under a club organization (D-062); link requests (D-058).
- Indexes: (owner organization, status), (competition, start).
- **Started for P12.1 (D-047):** `Competition` (organizer, name, sport, status, version) and `Event` (venue organization, city, country, region, IANA zone, start, status, version) exist in `backend/competitions/`, with `create_competition` / `schedule_event` services, audit entries and events. Since P5.1 the sport and country are reference keys and the region is derived from the country.
- Still to do:
  - `EventParticipation`;
  - competition dates, format and countries;
  - venue and team reference records (organizer-scoped, optionally linked to a verified organization);
  - moving the D-047 defaults to the C01 decision. Change existing values only with an upgrade migration (D-046).

### P5.3 Lifecycle as data
- One table of allowed transitions; services refuse anything else with a clear error code.
- Guards from Doc 01 §03:
  - activating needs a valid sport, dates and an enabled market;
  - closing or completing needs every child in a final state;
  - cancelling needs a reason and an impact preview;
  - cancelling is blocked while a child is in progress.
- A parent's cancellation never silently rewrites its children (Doc 14 §02 invariant).
- The decided lifecycles of D-055; the event lead's start, complete, abandon and correction commands
  of D-057 (no future start; end ≥ start and ≤ now; correction by a second, independent event lead).

### P5.4 Services
- Each write is idempotent (`platform_core.idempotency`), version-checked (`platform_core.concurrency`), audited (P3.7) and emits an event (P4.1).
- First editable resource: add `ETag`/`If-Match` support here (D-015). Docs 02–13 expect 409 or 412 on stale edits.
- Create competition (Doc 14 §03): display name 1–120 characters, sport ID, plus country and IANA zone if C02 adopts Doc 14. The owner always comes from the session.
- Duplicate names only warn. Sport becomes fixed once the first fixture exists.
- **Already present (from P12.1, D-047):** `competitions.services.create_competition()` and `schedule_event()` (audited, publishing `competition.created` / `event.scheduled`), plus the `ensure_*` helpers the demo seed uses.
- **Reachable over HTTP since 4fc0f2c (P5.6 first slice):** both services, behind `competition.create` and `event.create`; `schedule_event` now refuses a completed or cancelled competition (409 `competition_closed`).
- Not present: edits (with `ETag`/`If-Match`), transitions, cancellation, participation (invite/accept/revoke), reference records, duplicate-name warnings.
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
- **Next (not in P5.8):** connect the Event-Day page to `GET /api/v1/events/` so it lists events that have no readiness set up. Its panels are built around readiness rows, so they need a "readiness not set up" state; the entry `eventsByDate` in `endpoints.ts` is ready for it.

### P5.7 Screen endpoint
- `GET /api/v1/organizer/competitions/`, one permission-filtered call that fills the page. Planned location: `backend/workspaces/organizer/competitions.py` (one file per screen).
- Connect the page: set the `competitions` entry in `frontend/src/features/organizer/api/endpoints.ts` (`createCompetition` and `createEvent` are already connected) and map fields in `organizerApi.ts`.

### What the built Competitions page needs (audit 2026-12-08)
The page was built before the API. Compared with the API today (detail in [architecture.md](../architecture.md), "What the built pages need from the backend"):

| Need | API today | Change | Work package |
|---|---|---|---|
| Directory rows: country, region, city, time zone, start and end dates, organization count, events, history | List returns id, name, sport, status, version, created date, event count, first and last event start (P5.8) | Screen endpoint; `Competition` gains country and dates (C02); organization count from participation | P5.7, P5.2 |
| Status labels | Backend `planned/active/completed/cancelled`; events `scheduled/completed/cancelled` | Follow C01's lifecycle; until then map in `organizerApi.ts` (conflict 19) | P5.3 |
| "Create Event" form | ✅ Connected (P5.8): venue choices from `GET events/venue-options/`, local date, time and zone sent as an instant, `Idempotency-Key` | Reference venues after C01 | P5.2 (C01) |
| "Create Competition" sport and country choices | ✅ From the reference API (P5.1): sport keys sent; country and dates shown but not saved | Save country, zone and dates with the `Competition` fields | P5.2, P5.4 |
| Filters and counts (search, sport, status, region; upcoming, awaiting review) | Server filters exist (P5.8); the page still filters in the browser until its list connects | Totals in the screen endpoint | P5.7 |
| Recent updates | — | Read `GET activity/` (exists) | P5.7 |
| Per-competition history (details drawer) | The activity feed filters by record and returns the target (P4.6) | Subscribe the feed to `competition.created` and `event.scheduled`, then read `GET activity/?target_type=competition&target_id=…` | P5.7 |
| Participating Organizations "Add Organization" | — | Create an organizer-owned reference organization (venue or team), later linkable to a verified one | P5.2, P5.4 (C01) |
| Overview totals (registered teams, countries) and fixtures' home and away | No team record exists | Team reference records | P5.2 |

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
