# competitions

**Purpose:** competitions and their events. Today a provisional subset of P5.2, built for venue
readiness on the defaults of [D-047](../docs/decisions/D-047-venue-readiness-defaults.md).
**Built in:** P5.2, started for P12.1 ([roadmap](../docs/roadmap/P05-competitions.md)). **Owner:** Developer A.

## Models

| Model | Notes |
|---|---|
| `Competition` | `organization` (the organizer that owns it), `name`, `sport` (key of `reference.Sport`, e.g. SOCCER), `status` (planned, active, completed, cancelled), `version`. Index (organization, status) |
| `Event` | `competition`, `name`, `venue` (a venue organization), `city`, `country` (key of `reference.Country`, ISO 3166-1), `region` (six regions, derived from the country's UN M49 region), `time_zone` (IANA), `starts_at` (UTC), `status` (scheduled, completed, cancelled), `version`. Index (competition, starts_at) |

Foreign keys to the `reference` tables guard sport and country (P5.1); CHECK constraints guard status
and region (D-046). Migration `0003_reference_values` moved old values to reference keys (`football` →
SOCCER) and stops, listing the rows, if a value has no match. Both models expose
`owner_organization_id` (the organizer) for the policy engine.

## Public interface (other modules may use)

| Function | Kind | What it does |
|---|---|---|
| `services.create_competition(organization, name, sport)` | write | Only an active organizer and an active sport key (any case); audited; publishes `competition.created` |
| `services.schedule_event(competition, name, venue, city, country, time_zone, starts_at)` | write | Only an active venue hosts; the country must be active with a UN M49 region, which sets the event's region; validates the IANA zone and an aware start; audited; publishes `event.scheduled` |
| `services.ensure_competition` / `services.ensure_event` | write | Create if missing (demo data and fixtures) |
| `selectors.event_names(ids)` | read | Display names by public UUID (event consumers) |
| `selectors.visible_competitions(context, q=, sport=, status=, region=)` | read | The acting organization's own competitions (`scope_to_context`), filtered, each with `event_count`, `first_event_at`, `last_event_at` |
| `selectors.visible_competition(context, id)` / `selectors.competition_events(competition)` | read | One of them (else None, so 404) / its events, soonest first |
| `selectors.organizer_events(context, date_from=, date_to=, competition_id=, region=, status=)` | read | The organization's events whose start, in the event's own time zone, falls in the date range |
| `selectors.upcoming_events(context, now=)` / `selectors.visible_event(context, id)` | read | The organization's scheduled events not started yet, soonest first, with venues / one of its events (else None, so 404); used by readiness set-up (P12.12) |

## Endpoints

| Method and path | Permission | What it does |
|---|---|---|
| `GET /api/v1/competitions/` | `competition.view` | The acting organization's competitions, newest first, cursor pages (`id`, `name`, `sport`, `status`, `version`, `created_at`, `event_count`, `first_event_at`, `last_event_at`); filters `q`, `sport`, `status`, `region` |
| `POST /api/v1/competitions/` | `competition.create` | Creates a competition (`name`, `sport` key from `GET /api/v1/reference/sports/`) owned by the acting organizer; needs an `Idempotency-Key`; 201 with the competition |
| `GET /api/v1/competitions/{id}/` | `competition.view` | One competition, same fields; another organization's is 404 |
| `GET /api/v1/events/?from=&to=` | `competition.view` | The organization's events across competitions by local start date (both included, at most 92 days); filters `competition`, `region`, `status`; soonest first |
| `GET /api/v1/events/venue-options/` | `event.create` | Active venue organizations (`id`, `name`, `country`) that can host an event; `q` searches the name. Any active venue until P5.2 adds reference venues (D-055) |
| `GET /api/v1/competitions/{id}/events/` | `competition.view` | The competition's events, soonest first, cursor pages; another organization's competition is 404 |
| `POST /api/v1/competitions/{id}/events/` | `event.create` | Schedules an event at a venue organization (`name`, `venue_id`, `city`, `country`, `time_zone`, `starts_at` with its offset; the region is derived from the country); needs an `Idempotency-Key`; 409 `competition_closed` for a completed or cancelled competition |

The owner always comes from the verified workspace context (`organizations.selectors.acting_organization`),
never from the request body. Event responses include the competition's name (`competition`).
Code: `api/views.py`, `api/serializers.py`, `api/urls.py`, `api/event_urls.py` (the `/api/v1/events/` routes).

## Events, permissions, audit

- **Events published:** `competition.created.v1` (competition_id, organization_id, sport key),
  `event.scheduled.v1` (event_id, competition_id, organization_id, venue_id, starts_at). Scope: the organizer.
- **Permissions:** `competition.view`, `competition.create`, `event.create`, granted to competition_director and
  organizer_coordinator (`migrations/0002_permissions.py`; constants in `policies.py`).
- **Audit:** `competition.created`, `event.scheduled`.

## Tests

| File | Covers |
|---|---|
| `tests/test_competitions.py` | Creation rules, sport keys and countries from the reference data, region derived from the country, validation field by field, UTC storage, database constraints, audit and events, ensure-once |
| `tests/test_migrations.py` | The upgrade to reference keys: old values mapped, an unmatched value stops it, reversible |
| `tests/test_api.py` | Create over HTTP (201, owner from the workspace, audit and event), idempotent retries, validation, refusals per role, list scoped to the organization |
| `tests/test_event_api.py` | Schedule an event over HTTP (UTC storage, audit and event), idempotent retries, 404 for another organization's competition, venue and time validation, closed competitions, refusals per role, list order |
| `tests/test_directory_api.py` | Event count and span, filters and refused filters, details (404 for another organization's), events by the event's own local day across competitions, range rules, venue choices (active venues only, search, refusals) |

## Known gaps

- Editing and cancelling, competition dates and country, event participation (invited clubs),
  lifecycle transitions as data, actual start and end, and the participation gate: the rest of P5,
  decided by D-055 and D-057 (steps 3 and 4 of D-063).
- The Competitions & Events page: "Create Competition" and "Create Event" are connected (P5.6, P5.8;
  sports and countries from the reference API since P5.1;
  the competition's country and dates come with P5.2, D-055). Its directory needs the P5.7 screen endpoint.
- The Event-Day page does not read `GET /api/v1/events/` yet (next step after P5.8).
