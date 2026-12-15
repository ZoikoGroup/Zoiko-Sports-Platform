# activity

**Purpose:** the activity feed: short, readable lines built from events ("Casey Club joined
Club A as Club coordinator."), visible only to the organization they concern.
**Built in:** P4, filters P4.6 ([roadmap](../docs/roadmap/P04-event-backbone.md)). **Owner:** Developer B.

## Models

| Model | Notes |
|---|---|
| `ActivityEntry` | `event_id` (unique: a replayed event never makes a second entry), `organization_id` (visibility scope, public UUID), `occurred_at`, `kind` (event type), `summary`, `target_type` / `target_id` (the record the event is about; index `activity_org_target` for one record's history) |

## Public interface (other modules may use)

| Function | Kind | What it does |
|---|---|---|
| `selectors.feed_for(context, kinds=(), target=None)` | read | Entries the context may see, newest first (scoped through `access`); optionally only some kinds (a family such as `invitation`, or a full type) or one record, `(type, id)` |
| `selectors.latest_for(context, limit=3)` | read | For the "Recent Updates" sections of screen endpoints (from P5) |

## Endpoints

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/activity/` | The acting organization's feed, cursor-paginated. Needs a workspace whose role grants `activity.view` (403 otherwise; 403 `context_required` without a workspace) |

Filters (anything else is a 400 `validation_error`):

- `kind`, repeatable: a family (`invitation`, `membership`, `organization`, `readiness`) matches
  every type in it; a full type (`invitation.accepted`) only itself. Only events the feed reads
  are accepted.
- `target_type` and `target_id`, always together: one record's history, e.g.
  `?target_type=invitation&target_id=<public id>`.

Example entry: `{"id": "…", "occurred_at": "2026-11-26T10:15:00Z", "kind": "invitation.accepted",
"summary": "Casey Club joined Club A as Club coordinator.", "target": {"type": "invitation", "id": "…"}}`
(`target` is null when the event names no record).

## Events

- **Consumes** (consumer `activity.feed`): `organization.status_changed`, `invitation.created`,
  `invitation.revoked`, `invitation.accepted`, `membership.granted`, `membership.status_changed`,
  `membership.role_changed` (Team & Access, P12.16), `readiness.update_requested` and `readiness.check_reviewed` (lines in the venue's feed, P12.1).
- Names are looked up when the event is processed; payloads carry IDs only.

## Tests

`tests/test_activity.py`: every event becomes a readable line, replays never duplicate, unknown
people, unscoped events, the endpoint (pages, refusals), invitation → worker → feed end to end, and
the filters (kind by family or type, one record's history, other organizations, refused values).
`tests/test_migrations.py`: upgrading old rows to the database rules below.

Database rules (D-046): `activity_kind_format` requires the kind to be an event name.
`activity_target_complete` requires a target to have both a type and an identifier, or neither.

## Known gaps

- From P5, entries about an event will also be visible to the organizations taking part in it.
- The frontend's "Recent Updates" cards connect through the screen endpoints (P5, P9).
- The feed does not subscribe to `competition.created` or `event.scheduled` yet, so a
  competition's history (P5.7) stays empty until it does.
