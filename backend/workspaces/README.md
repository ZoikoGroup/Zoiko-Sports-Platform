# workspaces

**Purpose:** screen endpoints: one read per frontend page (`/api/v1/organizer/<page>/`), shaped
for that page and built only from other modules' selectors. Owns no tables and no writes.
**Built in:** P12.1 (first page); later pages in P5–P9 ([architecture](../docs/architecture.md)). **Owner:** the page's owner.

## Models

None.

## Public interface (other modules may use)

None: other modules never depend on screen endpoints.

## Endpoints

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/organizer/venues/` | Venues & Readiness (`organizer/venues.py`): `{"generated_at", "summary": {"total", "ready", "pending_review", "needs_attention"}, "venues": [...], "venues_total", "attention": [...], "activity": [...], "regions": [...], "competitions": [...]}`. Needs `readiness.view` |
| `GET /api/v1/organizer/team-access/` | Team & Access (`organizer/team_access.py`, P12.16): `{"generated_at", "organization", "summary": {"members", "pending_invitations", "reviews_due" (null), "groups"}, "members": [...], "requests": [] , "groups": [...], "assignable_roles": [...]}`; each member row has `version`, `is_you` and `manageable`. Needs `membership.view` |
| `GET /api/v1/venue/readiness/` | The venue's Venue Readiness page (`venue/readiness.py`, P12.11): `{"generated_at", "venue", "summary", "events": [...], "events_total", "requests": [...]}`; every check counts, private ones included. Needs `readiness.venue_view` |
| `GET /api/v1/venue/readiness/{id}/` | One event's checklist for the venue: the event's fields plus `check_list` (every check, with `shared`, `note`, `due_at`, `can_submit`) and `requests` (messages included). Another venue's record 404. Needs `readiness.venue_view` |

## Events, permissions, audit

- **Events:** none published or consumed.
- **Permissions:** each endpoint requires the permission of the data it shows (`readiness.view`, `membership.view`).
- **Audit:** reads are not audited.

## Tests

| File | Covers |
|---|---|
| `tests/test_module.py` | The venues screen: full shape, attention items, who may read it |
| `organizations/tests/test_team.py` (`TeamScreenTests`) | The Team & Access screen: shape, groups, what each role may change |
| `readiness/tests/test_readiness.py` (`VenueSideApiTests`) | The venue's screens and evidence submission |

## Known gaps

- Overview, Action Centre, Competitions and Fixtures screens arrive with their phases (P5–P9).
