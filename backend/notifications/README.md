# notifications

**Purpose:** in-app notices built from events, each person's inbox and read state, explicit
acknowledgments with receipts, the bell's counts, each person's notification preferences, and email
copies (off until IT verifies the SES domain, D-059).
**Built in:** P7.1–P7.4 ([roadmap](../docs/roadmap/P07-notifications.md)) on the defaults of
[D-054](../docs/decisions/D-054-notification-defaults.md); P7.5 parts 1 and 2 (D-059 triggers and
preferences, [D-059](../docs/decisions/D-059-notification-and-email-policy.md)). **Specified by:** Doc 04.
**Owner:** Developer B.

## Models

| Model | Notes |
|---|---|
| `Notice` | One per source event and rule (`unique_notice_per_event_rule`): `rule`, `policy_version` (`D-054.1` or `D-059.2`), `priority`, `state` (active / superseded / retracted / expired), `organization_id` (the workspace told, public UUID), `source_type` / `source_id` with `revision` (1, 2, … per source and rule), `target_type` / `target_id` (where opening it leads), `title` and `body` (fixed text, names only), `requires_acknowledgment` |
| `Recipient` | One person's copy and read time; `permission` is what they needed to be told, and still need to read it. `user` null = "no eligible recipient" (one per notice at most) |
| `Acknowledgment` | Only when the rule asks: pending → acknowledged, or waived / superseded / revoked, with `revision`, `policy_version`, `role`, `acknowledged_at` and `reason`. Its public ID is the receipt ID. `due_at` stays null until receipt deadlines (P7.5 part 3); overdue is derived |
| `EmailDelivery` | The email copy: pending → submitted, retry → … → failed, or canceled; `attempts`, `next_attempt_at`, the error class only |
| `NotificationPreference` | A person's choice for one category and channel (`in_app`, `email`); unique per person, category and channel. No row = the category's default |

Database rules (D-046): CHECK constraints for every state, priority and channel, `notice_revision_valid`,
`notice_title_valid`, `notification_preference_category_set`, the acknowledged and submitted states
need their times.

## Rules (`rules.py`) and categories (`preferences.py`)

`rules.py` holds the full table (event, who is told, permission, priority, category, receipt):
readiness (D-054), Team & Access requests and their outcomes, competition activated / completed /
canceled, an event canceled (organizer Info, venue High). Who acted is never told of their own
action; a decided request retracts its "waits for you" notices.

| Category | In-app | Email |
|---|---|---|
| `team_access` | always | optional, off by default |
| `readiness` | always | optional, on by default |
| `readiness_updates` | always | always |
| `competition_updates` | optional, on by default | not offered |
| `venue_events` | always | always |

A choice is the person's own, in every workspace, and affects only notices built after it. Opting out
is not "no eligible recipient": when everyone opted out, no notice is built.

## Public interface (other modules may use)

| Function | Kind | What it does |
|---|---|---|
| `selectors.inbox(user, context, view="all")` | read | The person's notifications in the current workspace, newest first (`unread`, `acknowledgment` views) |
| `selectors.badges(user, context)` | read | `{unread, needs_acknowledgment}` in one query |
| `selectors.unreached(organization_id)` | read | "No eligible recipient" rows of an organization |
| `selectors.preference_settings(user)` | read | Every category with the person's choice per channel and what is locked |
| `services.acknowledge(recipient, revision=, actor=, context=)` | write | Records the receipt (audited `notification.acknowledged`) |
| `services.set_preferences(user, changes)` | write | Saves choices; locked channels refused (400); audited `notification.preferences_changed` when something changed |

## Endpoints

Inbox endpoints use rule "context" (signed in, acting in a workspace); preferences use "signed_in".

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/me/notifications/?view=all\|unread\|acknowledgment` | The inbox, cursor-paginated; never marks anything read |
| `GET /api/v1/me/notifications/{id}/` | One notification |
| `POST /api/v1/me/notifications/{id}/read/`, `…/unread/` | Read state |
| `POST /api/v1/me/notifications/read-all/` `{as_of}` | Everything up to the watermark; later arrivals stay unread |
| `POST /api/v1/me/notifications/{id}/acknowledge/` `{revision}` | Needs `Idempotency-Key`; 200 with the receipt (the same one again on repeat); 409 `acknowledgment_not_required`, `revision_mismatch`, `notice_superseded`, `acknowledgment_closed` |
| `GET /api/v1/me/badges/` | The bell's counts; weak `ETag`, 304 when unchanged |
| `GET`, `PUT /api/v1/me/notification-preferences/` | The person's choices; `PUT {preferences: [{category, channel, enabled}]}` answers with all of them; `email_available` says whether platform email is on |

Someone else's notification, another workspace's, or one whose permission the person lost answers 404.

## Events

- **Consumes** (consumer `notifications.inbox`): `readiness.check_submitted`, `readiness.check_reviewed`,
  `readiness.update_requested`, `access_request.created`, `access_request.decided`,
  `competition.activated`, `competition.completed`, `competition.canceled`, `event.canceled`;
  `membership.status_changed` and `membership.role_changed` revoke pending acknowledgments and cancel
  unsent emails the person can no longer act on.
- **Publishes:** none.

## Background job

`notifications.send_email` (`platform_core/jobs.py`) runs on every outbox worker loop and returns at
once while `NOTIFICATIONS_EMAIL_ENABLED` is off (default). Settings: `NOTIFICATIONS_EMAIL_ENABLED`,
`NOTIFICATIONS_EMAIL_BATCH` (50).

## Tests

- `tests/test_notifications.py` (Doc 04 N01–N05, N07, N09, N10; N06 waits for P7.5 part 3, N08 is the
  browser tests): rules and recipients, private text never copied, replay, unreached rows,
  supersession and late events, inbox, read state, watermark, ETag, scope and role changes,
  acknowledgment receipts and refusals, email send, retry, failure and cancel, the worker job.
- `tests/test_policy_v2.py`: the D-059 triggers (who is told, never the actor, retraction, unreached
  when no second owner, venue High with email, one notice for a canceled competition).
- `tests/test_preferences.py`: defaults, saving and audit, locked refusals, future-only effect,
  everyone opted out, email only for those who chose it.
- `tests/test_module.py`. Browser: `frontend/e2e/notifications.spec.ts`, `frontend/e2e/organizer/shell.spec.ts`.

## Known gaps

- Receipt deadlines, reminders and escalation (P7.5 part 3); delivery webhooks, suppression list and
  the SES adapter (D-059).
- Fixture triggers come with P6; push with P10. `readiness.check_overdue` is published since P12.14
  (workitems) but has no notice rule yet (P7.5 part 3).
