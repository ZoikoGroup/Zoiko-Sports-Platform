# competitions

**Purpose:** competitions and their events. Today a provisional subset of P5.2, built for venue
readiness on the defaults of [D-047](../docs/decisions/D-047-venue-readiness-defaults.md).
**Built in:** P5.2, started for P12.1 ([roadmap](../docs/roadmap/P05-competitions.md)). **Owner:** Developer A.

## Models

| Model | Notes |
|---|---|
| `Competition` | `organization` (the organizer that owns it), `name`, `sport` (code), `status` (planned, active, completed, cancelled), `version`. Index (organization, status) |
| `Event` | `competition`, `name`, `venue` (a venue organization), `city`, `country` (ISO 3166-1, upper case), `region` (six regions), `time_zone` (IANA), `starts_at` (UTC), `status` (scheduled, completed, cancelled), `version`. Index (competition, starts_at) |

CHECK constraints guard status, region, country and sport values (D-046). Both models expose
`owner_organization_id` (the organizer) for the policy engine.

## Public interface (other modules may use)

| Function | Kind | What it does |
|---|---|---|
| `services.create_competition(organization, name, sport)` | write | Only an active organizer; audited; publishes `competition.created` |
| `services.schedule_event(competition, name, venue, city, country, region, time_zone, starts_at)` | write | Only an active venue hosts; validates country, region, IANA zone and an aware start; audited; publishes `event.scheduled` |
| `services.ensure_competition` / `services.ensure_event` | write | Create if missing (demo data and fixtures) |
| `selectors.event_names(ids)` | read | Display names by public UUID (event consumers) |
| `selectors.visible_competitions(context)` | read | The acting organization's own competitions (`scope_to_context`) |
| `selectors.visible_competition(context, id)` / `selectors.competition_events(competition)` | read | One of them (else None, so 404) / its events, soonest first |

## Endpoints

| Method and path | Permission | What it does |
|---|---|---|
| `GET /api/v1/competitions/` | `competition.view` | The acting organization's competitions, newest first, cursor pages (`id`, `name`, `sport`, `status`, `version`, `created_at`) |
| `POST /api/v1/competitions/` | `competition.create` | Creates a competition (`name`, `sport` code) owned by the acting organizer; needs an `Idempotency-Key`; 201 with the competition |
| `GET /api/v1/competitions/{id}/events/` | `competition.view` | The competition's events, soonest first, cursor pages; another organization's competition is 404 |
| `POST /api/v1/competitions/{id}/events/` | `event.create` | Schedules an event at a venue organization (`name`, `venue_id`, `city`, `country`, `region`, `time_zone`, `starts_at` with its offset); needs an `Idempotency-Key`; 409 `competition_closed` for a completed or cancelled competition |

The owner always comes from the verified workspace context (`organizations.selectors.acting_organization`),
never from the request body. Code: `api/views.py`, `api/serializers.py`, `api/urls.py`.

## Events, permissions, audit

- **Events published:** `competition.created.v1` (competition_id, organization_id, sport),
  `event.scheduled.v1` (event_id, competition_id, organization_id, venue_id, starts_at). Scope: the organizer.
- **Permissions:** `competition.view`, `competition.create`, `event.create`, granted to competition_director and
  organizer_coordinator (`migrations/0002_permissions.py`; constants in `policies.py`).
- **Audit:** `competition.created`, `event.scheduled`.

## Tests

| File | Covers |
|---|---|
| `tests/test_competitions.py` | Creation rules, validation field by field, UTC storage, database constraints, audit and events, ensure-once |
| `tests/test_api.py` | Create over HTTP (201, owner from the workspace, audit and event), idempotent retries, validation, refusals per role, list scoped to the organization |
| `tests/test_event_api.py` | Schedule an event over HTTP (UTC storage, audit and event), idempotent retries, 404 for another organization's competition, venue and time validation, closed competitions, refusals per role, list order |

## Known gaps

- Editing and cancelling, competition dates and country (C02), event participation
  (invited clubs), lifecycle transitions as data and the participation gate: the rest of P5, after C01
  and C02.
- The Competitions & Events page: "Create Competition" is connected (name and sport are saved; its
  country and dates wait for C02). Its directory needs the P5.7 screen endpoint, and "Create Event"
  needs a form that collects a venue organization, a start time and time zone, city, country and region.
