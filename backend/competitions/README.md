# competitions

**Purpose:** competitions, their events, the venue and team records an organizer keeps, and the
tables for event participation and record linking. The model follows
[D-055](../docs/decisions/) (states, fields), D-057 (actual start and end), D-058 (linking by
consent) and D-062 (teams); its status moves are data in `lifecycle.py` (P5.3). Participation
services and the second gate come next.
**Built in:** P5.2 (started for P12.1 on D-047), P5.1, P5.3, P5.6, P5.8 ([roadmap](../docs/roadmap/P05-competitions.md)). **Owner:** Developer A.

## Models

| Model | Notes |
|---|---|
| `Competition` | `organization` (the organizer), `name` (1–120), `sport` (key of `reference.Sport`), `country` (ISO 3166-1), `subdivision` (ISO 3166-2 of that country, optional), `time_zone` (IANA), `season_label`, `description`, `start_date` / `end_date` (local days, optional in Draft), `status` (draft, active, completed, canceled, archived), `archived_from` (completed or canceled, only when archived), `cancel_reason` / `canceled_at` / `canceled_by` (P5.3), `version`. Index (organization, status) |
| `Event` | `competition`, `name`, `venue` (a venue organization) and/or `venue_record` (at least one), `city`, `country`, `region` (derived from the country's UN M49 region), `time_zone`, `starts_at` (UTC), `status` (draft, scheduled, in_progress, completed, abandoned, canceled), `actual_start_at` / `actual_end_at` each with `_recorded_at`, `_recorded_by`, `_source` (event_lead, correction) and `_zone` (the IANA zone it was entered in), `abandon_reason`, `cancel_reason` / `canceled_at` (when the cancellation took effect) / `canceled_by`, `version`. Index (competition, starts_at). `venue_name` is the venue organization's or the record's name |
| `VenueRecord` | A venue not on the platform, owned by an organizer: `name`, `city`, `country`, `subdivision`, `time_zone`, optionally `linked_organization` + `linked_at` (set together). Index (organization, name) |
| `Team` | `organization`, `name`, `sport`, `kind` (club: a club's own team; reference: an organizer's record), optional link to a verified club (reference teams only). Index (organization, name) |
| `EventParticipation` | `event`, `organization`, `status` (invited, accepted, declined, revoked) with who and when for each step; one per event and organization. Services in P5.4 |
| `LinkRequest` | `organization`, `venue_record` or `team` (exactly one), `candidate`, `status` (pending, accepted, declined, expired, withdrawn), proposer, approver (not the proposer), responder, `expires_at`; one pending request per record. Services in P5.5 |

CHECK constraints guard every value set and the D-055/D-057 rules (D-046): Active and Completed need
both dates, dates in order, an event has a venue, actual times match the state (none before In
progress, a start while In progress, both when Abandoned, both or neither when Completed), the end is
after the start, each recorded time has its recorder, source and input zone; an abandon reason exactly
when Abandoned; a cancel reason and time only when canceled (an archived competition keeps them; rows
canceled before P5.3 have neither). Every model exposes
`owner_organization_id` (the organizer) for the policy engine.

**Upgrades (D-046):** `0003`/`0004` moved sport and country to reference keys (P5.1). `0005` adds the
P5.2 tables and columns, `0006` maps the data (`planned` → draft, `cancelled` → canceled; country from
the organizer's jurisdiction or the first event; zone from the first event in that country or the
country's first zone; Active and Completed take their dates from their events; an Active competition
without events becomes Draft) and stops, listing the rows, if a name is over 120 characters, no
country or zone can be found, or a Completed competition has no events. `0007` adds the rules.
`0008` adds the P5.3 columns and rules (older rows pass as they are); `0009` grants the lifecycle
permissions.

## Lifecycle (P5.3)

`lifecycle.py` holds the moves as data, exactly D-055's pairs:

| Record | Action: from → to |
|---|---|
| Competition | `activate`: draft → active · `complete`: active → completed · `cancel`: draft, active → canceled · `archive`: completed, canceled → archived |
| Event | `schedule`: draft → scheduled · `start`: scheduled → in_progress · `complete`: in_progress → completed · `abandon`: in_progress → abandoned · `cancel`: draft, scheduled → canceled |

`lifecycle.require(kind, action, status)` refuses any other move (409 `transition_not_allowed`, with
`allowed_actions`); `allowed_actions(kind, status)` gives the next moves (the API's `actions`). The
guards are in the services and answer 409 `transition_blocked` with every unmet `reasons` code:
`sport_not_enabled`, `market_not_enabled`, `dates_required`, `events_outside_dates` (activate);
`events_not_finished` (complete); `event_in_progress` (cancel); `competition_not_active` (start).

## Public interface (other modules may use)

| Function | Kind | What it does |
|---|---|---|
| `services.create_competition(organization, name, sport, country, time_zone, subdivision=, season_label=, description=, start_date=, end_date=)` | write | A Draft; only an active organizer, an active sport key, a known country and subdivision of it, a valid IANA zone, dates in order; audited; publishes `competition.created` |
| `services.schedule_event(competition, name, city, country, time_zone, starts_at, venue=, venue_record=)` | write | Exactly one of an active venue organization or one of the organizer's venue records (a linked record also sets the venue); not under a completed, canceled or archived competition (409 `competition_closed`); the local start day in the competition's zone must be within its dates; the country needs an M49 region; audited; publishes `event.scheduled` v2 |
| `services.create_venue_record(organization, name, city, country, time_zone, subdivision=)` | write | Organizer only; audited `venue_record.created` |
| `services.create_team(organization, name, sport)` | write | A club's own team or an organizer's reference team; audited `team.created` |
| `services.activate_competition` / `complete_competition` / `archive_competition(competition, version)` | write | The moves above with their guards; version-checked, audited, each publishes its event |
| `services.cancel_competition(competition, version, reason, open_events)` | write | Refused while an event is in progress; `open_events` must equal the preview's count (409 `impact_changed`); cancels each not-started event on its own record (`event.canceled`, cause competition_canceled) |
| `services.schedule_draft_event` / `cancel_event(event, version, reason, effective_at=)` | write | Draft → Scheduled within the dates; cancel before the start with a reason and effective time (never an end) |
| `services.start_event` / `complete_event` / `abandon_event(event, version, at=, time_zone=, reason=)` | write | The event lead's record (D-057): never in the future (one minute of clock skew is taken as now), end ≥ start, input zone (the event's by default); start only in an Active competition; abandon needs a reason |
| `services.correct_event_times(event, version, reason, actual_start_at=, actual_end_at=, time_zone=)` | write | A second, independent event lead (409 `independent_lead_required` for the recorder); source `correction`; previous times in the audit entry |
| `services.ensure_competition` / `services.ensure_event` | write | Create if missing (demo data and fixtures) |
| `selectors.event_names(ids)` | read | Display names by public UUID (event consumers) |
| `selectors.visible_competitions(context, q=, sport=, status=, region=)` | read | The acting organization's own competitions, filtered, each with `event_count`, `first_event_at`, `last_event_at` |
| `selectors.visible_competition(context, id)` / `selectors.competition_events(competition)` | read | One of them (else None, so 404) / its events, soonest first |
| `selectors.organizer_events(context, date_from=, date_to=, competition_id=, region=, status=)` | read | The organization's events whose start, in the event's own time zone, falls in the date range |
| `selectors.upcoming_events(context, now=)` / `selectors.visible_event(context, id)` | read | Scheduled events not started yet / one event (else None); used by readiness set-up (P12.12) |
| `selectors.venue_records(context, q=)` / `selectors.visible_venue_record(context, id)` | read | The organization's venue records by name / one of them (else None) |
| `selectors.teams(context, q=, sport=)` / `selectors.event_participations(event)` | read | The organization's teams by name / an event's participation rows |
| `selectors.cancel_impact(competition)` | read | The cancel preview: events to cancel, events in progress that block it, finished count, `open_events` |

## Endpoints

| Method and path | Permission | What it does |
|---|---|---|
| `GET /api/v1/competitions/` | `competition.view` | The acting organization's competitions, newest first, cursor pages: every model field above plus `event_count`, `first_event_at`, `last_event_at`; filters `q`, `sport`, `status`, `region` |
| `POST /api/v1/competitions/` | `competition.create` | Creates a Draft (`name`, `sport`, `country`, `time_zone`; optional `subdivision`, `season_label`, `description`, `start_date`, `end_date`); needs an `Idempotency-Key` |
| `GET /api/v1/competitions/{id}/` | `competition.view` | One competition; another organization's is 404 |
| `GET /api/v1/events/?from=&to=` | `competition.view` | The organization's events by local start date (both included, at most 92 days); filters `competition`, `region`, `status` |
| `GET /api/v1/events/venue-options/` | `event.create` | Active venue organizations (`id`, `name`, `country`); `q` searches the name |
| `GET /api/v1/competitions/{id}/events/` | `competition.view` | The competition's events, soonest first; another organization's competition is 404 |
| `POST /api/v1/competitions/{id}/events/` | `event.create` | Schedules an event at `venue_id` or `venue_record_id` (exactly one), with `name`, `city`, `country`, `time_zone`, `starts_at` (with its offset); needs an `Idempotency-Key`; 409 `competition_closed` |
| `GET /api/v1/venue-records/` / `POST` | `competition.view` / `event.create` | The organization's venue records by name (`q`) / add one (`name`, `city`, `country`, `time_zone`, optional `subdivision`); `Idempotency-Key` |
| `GET /api/v1/team-records/` / `POST` | `competition.view` / `competition.create` | The organization's teams by name (`q`, `sport`) / add a team (`name`, `sport`); `Idempotency-Key` |
| `POST /api/v1/competitions/{id}/activate/`, `complete/`, `archive/` | `competition.manage_status` | The move, with `version`; `Idempotency-Key` |
| `GET /api/v1/competitions/{id}/cancel-preview/` / `POST …/cancel/` | `competition.manage_status` | The impact / the cancellation (`version`, `reason`, `open_events`) |
| `POST /api/v1/events/{id}/schedule/`, `cancel/` | `event.manage_status` | Draft → Scheduled (`version`) / cancel before the start (`version`, `reason`, optional `effective_at`) |
| `POST /api/v1/events/{id}/start/`, `complete/`, `abandon/`, `correct-times/` | `event.run` | The event lead's commands (`version`, optional `at` and `time_zone`; `reason` to abandon or correct; `actual_start_at` / `actual_end_at` to correct) |

The owner always comes from the verified workspace context (`organizations.selectors.acting_organization`),
never from the request body. Event responses include `competition` (its name), `venue` (the venue's
name), `venue_id` (null at an unlinked record), `venue_record_id`, `actual_start_at`, `actual_end_at`,
each time's `_source` and `_zone`, `abandon_reason`, `cancel_reason`, `canceled_at` and `actions`;
competition responses add `cancel_reason`, `canceled_at` and `actions`.
Code: `api/views.py`, `api/serializers.py`, `api/urls.py`, `api/event_urls.py` (`/api/v1/events/`),
`api/record_urls.py` (`/api/v1/venue-records/`, `/api/v1/team-records/`).

## Events, permissions, audit

- **Events published:** `competition.created.v1` (competition_id, organization_id, sport key),
  `event.scheduled.v2` (event_id, competition_id, organization_id, starts_at, optional venue_id and
  venue_record_id; v1 had no consumers; also when a Draft event is scheduled). P5.3, all v1:
  `competition.activated` (start_date, end_date), `competition.completed`, `competition.canceled`
  (canceled_at, canceled_events), `competition.archived` (outcome), `event.started`
  (actual_start_at), `event.completed` and `event.abandoned` (actual_start_at, actual_end_at),
  `event.canceled` (canceled_at, optional cause), `event.times_corrected`. Reasons stay out of
  payloads. Scope: the organizer.
- **Permissions:** `competition.view`, `competition.create`, `event.create` (`migrations/0002_permissions.py`);
  `competition.manage_status`, `event.manage_status`, `event.run` (`migrations/0009_lifecycle_permissions.py`).
  All granted to competition_director and organizer_coordinator; constants in `policies.py`. `event.run`
  stands in for EVENT_LEAD until the D-062 roles; the assigned-lead check comes with P12.2.
- **Audit:** `competition.created`, `event.scheduled`, `venue_record.created`, `team.created`; each move
  as `competition.activated` / `.completed` / `.canceled` / `.archived` and `event.scheduled` /
  `.started` / `.completed` / `.abandoned` / `.canceled` / `.times_corrected`, with before and after
  versions, the from and to status, and reasons or previous times in the details.

## Tests

| File | Covers |
|---|---|
| `tests/test_model.py` | P5.2 fields and validation, database rules for every table, venue records and teams, events at records, dates window, no readiness at an unlinked record |
| `tests/test_competitions.py` | Creation rules, reference keys, region derived from the country, UTC storage, audit and events, ensure-once |
| `tests/test_migrations.py` | The upgrade to reference keys (P5.1) and to the P5.2 model: mapping, stops on unmatched rows, reversible (through the P5.3 columns) |
| `tests/test_api.py` | Create over HTTP (every field, Draft, owner from the workspace, audit and event), idempotent retries, validation, refusals per role, list scoped to the organization |
| `tests/test_event_api.py` | Schedule over HTTP, idempotent retries, 404 for another organization's competition, venue and time validation, closed competitions, refusals, list order |
| `tests/test_records_api.py` | Venue records and teams over HTTP: owner from the workspace, idempotency, validation, refusals, scoped lists, scheduling at a record and refusing another organization's |
| `tests/test_directory_api.py` | Event count and span, filters, details, events by local day, venue choices |
| `tests/test_lifecycle.py` | The table equals D-055; every guard; cancellation cascade on each record; version conflicts; the event lead's time rules; corrections by a second lead; the database rules of 0008 |
| `tests/test_lifecycle_api.py` | The moves over HTTP: a whole lifecycle, blocked and not-allowed answers, stale versions, idempotent retries, the cancel preview, reasons, corrections, 404 and 403, `actions` in lists |

## Known gaps

- Edits with `ETag`/`If-Match` (P5.4); until then a Draft without dates can't be activated.
- The assigned event lead and venue or club leads reporting times (P12.2); `event.run` goes to the
  organizer's leads until then.
- Participation invite/accept/revoke (P5.4) and the participation gate and link requests (P5.5): the
  tables exist.
- A custom region (D-055 2.5) is not built: it is not defined yet.
- The Competitions & Events directory needs the P5.7 screen endpoint; the Event-Day page does not read
  `GET /api/v1/events/` yet.
