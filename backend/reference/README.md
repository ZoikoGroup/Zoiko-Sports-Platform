# reference

**Purpose:** the reference data every other module chooses from: sports, countries (ISO 3166-1),
US subdivisions (ISO 3166-2), regions (UN M49) and time zones (IANA). Read-only for users; changed
only by importing a new version of a data file.
**Built in:** P5.1 ([roadmap](../docs/roadmap/P05-competitions.md)). **Owner:** Developer A.
**Decided by:** [D-055](../docs/decisions/D-055-competition-model-and-reference-data.md) (24 sport keys, ISO/M49, US first), Doc 14 §04–§05.

## Data files (`data/`)

| File | Content | Source |
|---|---|---|
| `sports.json` | The 24 keys of Doc 14 V1.0: label, aliases, participant model (team, individual); BASKETBALL and SOCCER `enabled` | Doc 14 §05, D-055 |
| `countries.json` | 29 M49 regions (code, name, level, parent) and 249 countries (alpha-2, alpha-3, numeric, name, region, sub-region, intermediate region); US `enabled` for live creation | UN M49 overview (English), retrieved 2026-12-19; TW added without a region |
| `subdivisions-us.json` | 57 ISO 3166-2:US codes: 50 states, US-DC, 6 outlying areas | ISO 3166-2:US |

Each file carries a `version` and a `source`. Time zones are not a file: they come from the
installed `tzdata` package (its version is reported) and its `zone.tab`, limited to the zones the
platform accepts (`platform_core` `supported_time_zones()`).

## Models

| Model | Notes |
|---|---|
| `Sport` | `key` (primary key, never reused), `label`, `aliases`, `participant_model`, `status` (active, retired), `enabled`, `effective_from`, `source_version`, `retired_at` |
| `Region` | M49 `code` (primary key), `name`, `level` (region, sub-region, intermediate), `parent` |
| `Country` | `code` (alpha-2, primary key), `alpha3` (unique), `numeric`, `name`, `region` / `sub_region` / `intermediate_region`, `operating_region` (the workspace region, empty when M49 gives none), `status`, `enabled`, `source_version`, `retired_at` |
| `Subdivision` | `code` (e.g. US-CA, primary key), `country`, `name`, `category` (state, district, outlying area), `status` |
| `ReferenceImport` | One row per applied file: `dataset`, `version`, `source`, `checksum` (SHA-256), `record_count`, `added`, `changed`, `retired`, `imported_at` |

CHECK constraints guard code formats, statuses and retirement (a retired row has `retired_at`
and is never `enabled`). `operating_region` uses the same six values as the event region:
Africa 002, Asia 142, Europe 150, Oceania 009, and the Americas 019 split into South America (005)
and North America (the rest, including Central America and the Caribbean).

## Imports

- `python manage.py reference status`: the version, checksum and time of each dataset's last import.
- `python manage.py reference import [--dry-run]`: applies the files in `data/` in one transaction.
  A file whose checksum equals its last import is skipped. Rows are upserted by code; a code missing
  from the new file is **retired**, never deleted, so history keeps resolving. A bad file (missing
  fields, unknown parent, duplicate code) stops the import and changes nothing.
- Migration `0002_load_reference_data` runs the same import, so every database has the data.

## Public interface (other modules may use)

| Function | What it gives |
|---|---|
| `selectors.sports(include_retired=False)` / `selectors.sport(key)` / `selectors.active_sport(key)` | Sports by label / one by key (any case) / one only if active |
| `selectors.countries(include_retired=False)` / `selectors.country(code)` / `selectors.active_country(code)` | Countries by name / one by code (any case) / one only if active |
| `selectors.sport_enabled(key)` / `selectors.market_enabled(code)` | Whether a competition may be activated with this sport / in this country: active and `enabled` (P5.3) |
| `selectors.subdivisions(country)` | A country's subdivisions by name |
| `selectors.time_zones_for(code)` / `selectors.time_zones()` | A country's IANA zones in IANA's order / every accepted zone with its countries |
| `selectors.sports_version()` / `selectors.countries_version()` / `selectors.time_zone_version()` | The version each list answers with |

A country is a selection aid only: it never decides a time zone, and a region filter never grants access.

## Endpoints

All need a signed-in user with a workspace context (any workspace), answer `{"version", "results"}`
and send `Cache-Control: private, max-age=300`. `?include_retired=true` adds retired rows.

| Method and path | What it gives |
|---|---|
| `GET /api/v1/reference/sports/` | `key`, `label`, `aliases`, `participant_model`, `status`, `enabled`, `effective_from` |
| `GET /api/v1/reference/countries/` | `code`, `alpha3`, `name`, `region` / `sub_region` / `intermediate_region` (code and name), `operating_region`, `time_zones`, `status`, `enabled` |
| `GET /api/v1/reference/countries/{code}/` | One country with its `subdivisions`; 404 for an unknown code |
| `GET /api/v1/reference/time-zones/?country=` | IANA zones with their countries; `country` (2 letters) keeps that country's zones |

## Used by

- `competitions`: `Competition.sport` and `Event.country` are foreign keys here; an event's region is
  the country's `operating_region` (P5.1).
- Frontend: the Create Competition and Create Event forms.

## Tests

| File | Covers |
|---|---|
| `tests/test_import.py` | The loaded data (24 sports, 249 countries, M49 regions, 57 US subdivisions, operating regions), idempotent re-import, retirement, dry run, refused files, the command |
| `tests/test_api.py` | Access (any workspace; 401 signed out), caching header, each list, retired rows, details with subdivisions, 404, time zones per country, refused filters |
| `tests/test_module.py` | The module layout and boundaries |

## Known gaps

- Subdivisions for other countries, sport families, disciplines and allowed formats (with P6).
- "Enabled" is checked when a competition is activated (P5.3: 409 `transition_blocked` with
  `sport_not_enabled` or `market_not_enabled`), not at creation.
