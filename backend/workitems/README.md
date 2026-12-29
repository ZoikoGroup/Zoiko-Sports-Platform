# workitems

**Purpose:** the Action Centre's engine: one store of "what needs someone's attention", with a stable
identity per source, Doc 05 states and the D-057 order; and the job that announces overdue readiness
checks (`readiness.check_overdue`).
**Built in:** P8.1 and P12.14 ([P08 roadmap](../docs/roadmap/P08-action-centre.md),
[P12 roadmap](../docs/roadmap/P12-remaining-modules.md)), on [D-057](../docs/decisions/D-057-action-priorities-kpis-and-event-day.md).
**Specified by:** Doc 05 §05–§06. **Owner:** Developer B.

## Models

| Model | Notes |
|---|---|
| `WorkItem` | One obligation. Identity `(source_type, source_id, revision, kind, generation)` (`unique_work_item_identity`): a replay never opens it twice. `organization_id` (accountable organization, public UUID), `kind` (Doc 05 §06 plus `access_decision`), `title` and `context` (fixed text, names only), `permission` (who may act) and optional `assignee`, `due_at` (from the source only), `priority` with `priority_rule` and `policy_version`, `status`, `target_type` / `target_id`, `closed_at` and `close_reason` |
| `OverdueAnnouncement` | `readiness.check_overdue` was published for this check and due time; unique per `(check_id, due_at)` |

Statuses: open = `unassigned`, `assigned`, `waiting`; closed = `resolved`, `canceled`, `superseded`,
`revoked`, `waived`. Overdue (open and due before now) is computed, never stored.

Database rules (D-046): CHECK constraints for kind, priority and status, a title and a permission are
required, revision and generation ≥ 1, closed exactly when `closed_at` is set, assigned needs an
assignee. Indexes: (assignee, status, due_at) and (organization_id, kind); the identity constraint
also serves lookups by source.

## Public interface (other modules may use)

| Function | Kind | What it does |
|---|---|---|
| `services.open_item(ItemSpec(...))` | write | The item for this source identity, created if new: `(item, created)`. Validates kind, title, context and permission (400). Priority starts Normal, rule `normal.actionable`, policy `D-057.1` |
| `services.close_items(source_type, source_id, outcome, reason=, kinds=)` | write | Closes the source's open items with a closed status; returns how many. Items close only when their source moves on |
| `selectors.visible_items(context, user)` | read | The context organization's items whose permission the person's roles grant there, plus those assigned to them |
| `selectors.open_items(context, user, now=)` | read | Open ones in D-057 order (priority, overdue first, earliest due with none last, oldest, ID), annotated `overdue` |
| `selectors.is_overdue(item, now=)` | read | Open and due before now |

## Endpoints

None yet: the Action Centre endpoint and the shell count come with P8.4.

## Events

- **Consumes:** none yet (sources plug in with P8.2).
- **Publishes:** `readiness.check_overdue` (defined in `readiness/events.py`, the readiness module owns
  the fact) from `overdue.py`: once per check and due time, scope the venue, with `shared` and
  `critical` so a consumer acting for the organizer can leave private checks out.

## Background work

- Job `workitems.announce_overdue` (`platform_core/jobs.py`): on the worker's frequent loop, scanning
  at most once a minute per process. It reads open checks due in the last 7 days
  (`readiness.selectors.overdue_checks`), skips those already announced, and stores the marker and
  publishes in one transaction; a racing worker fails on the unique marker and skips. At most 500 a
  scan; the rest follow on the next. Canceled events are skipped. Housekeeping (every few hours) would
  have announced hours late, so this deviates from the roadmap's first sketch.
- Housekeeping `workitems.purge_overdue_markers`: markers whose due time is over 30 days old.

## Tests

- `tests/test_store.py`: replay returns the same item, new revision / generation / kind is a new
  item, the database refuses a duplicate identity, invalid specs, closing follows the source,
  visibility by permission and assignment, D-057 order and computed overdue.
- `tests/test_overdue.py`: announced once, nothing before due, nothing when submitted before due, a
  new due time is announced again, private checks marked not shared, old due times and canceled
  events left alone, bounded batches, the job's once-a-minute scan, marker purge, and two workers
  racing on PostgreSQL (exactly one event).
- `tests/test_module.py`.

## Known gaps

- Sources (P8.2), totals (P8.3), the Action Centre endpoint and badge (P8.4), priority rules,
  escalation, reminders and reassignment (P8.5).
- Nothing consumes `readiness.check_overdue` yet (P8.2 and P7.5 part 3).
