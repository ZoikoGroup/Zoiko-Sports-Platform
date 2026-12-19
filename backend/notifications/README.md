# notifications

**Purpose:** in-app notices built from events, each person's inbox and read state, explicit
acknowledgments with receipts, the bell's counts, and email copies (off until IT verifies the SES domain, D-059).
**Built in:** P7.1–P7.4 ([roadmap](../docs/roadmap/P07-notifications.md)), on the defaults of
[D-054](../docs/decisions/D-054-notification-defaults.md). **Specified by:** Doc 04. **Owner:** Developer B.

## Models

| Model | Notes |
|---|---|
| `Notice` | One per source event and rule (`unique_notice_per_event_rule`): `rule`, `policy_version`, `priority`, `state` (active / superseded / retracted / expired), `organization_id` (the workspace told, public UUID), `source_type` / `source_id` with `revision` (1, 2, … per source and rule), `target_type` / `target_id` (where opening it leads), `title` and `body` (fixed text, names only), `requires_acknowledgment` |
| `Recipient` | One person's copy and read time; `permission` is what they needed to be told, and still need to read it. `user` null = "no eligible recipient" (one per notice at most) |
| `Acknowledgment` | Only when the rule asks: pending → acknowledged, or waived / superseded / revoked, with `revision`, `policy_version`, `role`, `acknowledged_at` and `reason`. Its public ID is the receipt ID. `due_at` stays null under D-054; overdue is derived |
| `EmailDelivery` | The email copy: pending → submitted, retry → … → failed, or canceled; `attempts`, `next_attempt_at`, the error class only |

Database rules (D-046): CHECK constraints for every state and priority, `notice_revision_valid`,
`notice_title_valid`, the acknowledged and submitted states need their times.

## Rules (`rules.py`, D-054)

| Rule | Event | Told | Permission | Acknowledgment |
|---|---|---|---|---|
| `readiness.evidence_submitted` | `readiness.check_submitted` (shared checks) | organizer | `readiness.review` | no |
| `readiness.changes_requested` | `readiness.check_reviewed` (changes requested) | venue | `readiness.submit` | no |
| `readiness.update_requested` | `readiness.update_requested` | venue | `readiness.venue_view` | yes (receipt) |

## Public interface (other modules may use)

| Function | Kind | What it does |
|---|---|---|
| `selectors.inbox(user, context, view="all")` | read | The person's notifications in the current workspace, newest first (`unread`, `acknowledgment` views) |
| `selectors.badges(user, context)` | read | `{unread, needs_acknowledgment}` in one query |
| `selectors.unreached(organization_id)` | read | "No eligible recipient" rows of an organization |
| `services.acknowledge(recipient, revision=, actor=, context=)` | write | Records the receipt (audited `notification.acknowledged`) |

## Endpoints (rule "context": signed in, acting in a workspace)

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/me/notifications/?view=all\|unread\|acknowledgment` | The inbox, cursor-paginated; never marks anything read |
| `GET /api/v1/me/notifications/{id}/` | One notification |
| `POST /api/v1/me/notifications/{id}/read/`, `…/unread/` | Read state |
| `POST /api/v1/me/notifications/read-all/` `{as_of}` | Everything up to the watermark; later arrivals stay unread |
| `POST /api/v1/me/notifications/{id}/acknowledge/` `{revision}` | Needs `Idempotency-Key`; 200 with the receipt (the same one again on repeat); 409 `acknowledgment_not_required`, `revision_mismatch`, `notice_superseded`, `acknowledgment_closed` |
| `GET /api/v1/me/badges/` | The bell's counts; weak `ETag`, 304 when unchanged |

Someone else's notification, another workspace's, or one whose permission the person lost answers 404.

## Events

- **Consumes** (consumer `notifications.inbox`): `readiness.check_submitted`, `readiness.check_reviewed`,
  `readiness.update_requested`; `membership.status_changed` and `membership.role_changed` revoke
  pending acknowledgments and cancel unsent emails the person can no longer act on.
- **Publishes:** none.

## Background job

`notifications.send_email` (`platform_core/jobs.py`) runs on every outbox worker loop and returns at
once while `NOTIFICATIONS_EMAIL_ENABLED` is off (default). Settings: `NOTIFICATIONS_EMAIL_ENABLED`,
`NOTIFICATIONS_EMAIL_BATCH` (50).

## Tests

`tests/test_notifications.py` (Doc 04 N01–N05, N07, N09, N10; N06 waits for P7.5, N08 is the
browser tests): rules and recipients, private text never copied, replay, unreached rows, supersession
and late events, inbox, read state, watermark, ETag, scope and role changes, acknowledgment receipts
and refusals, email send, retry, failure and cancel, the worker job. `tests/test_module.py`.
Browser: `frontend/e2e/notifications.spec.ts`, `frontend/e2e/organizer/shell.spec.ts`.

## Known gaps

- Reminders, escalation and preferences (P7.5), delivery webhooks, suppression list and the SES adapter (D-059, step 7 of D-063).
- Fixture, decision and overdue triggers come with P6 and P12.14; push with P10.
