# P7 — Notifications and acknowledgments

| Phase | Status | Owner | Needs | Decisions | Unlocks |
|---|---|---|---|---|---|
| P7 | 🔄 In progress | B | P4 (before P6 under D-051) | C07 (answered: D-059); D-054 | Notifications bell |

**Objective:** a delivered message is never treated as a confirmed one.

**Layer:** L4. **Track:** platform (B).

**Entry criteria:** P4 merged. Under D-051 P7 is step 4, after Team & Access (P12.3, step 3) and before P6 (step 5): invitation notices come first; fixture and Action Center events plug in as those modules land.

**Specified by:**
- Doc 04, Notifications & Acknowledgments:
  - inbox and bell; recipient status WF-04F; preferences WF-04G;
  - triggers and escalation thresholds §05, state model §06, backend contract §07;
  - delivery reliability and tests N01–N10 §08.
- Doc 16 §04: the email provider proposal.

Older sources: FSD §17, T14–T16; HO T05/T07/T08.

**Company decisions (answered 2026-12-17, recorded 2026-12-18):**
- **C07 → D-059:** the in-app inbox is authoritative; Amazon SES (transactional only) behind the existing adapter, with external sending off until IT verifies the sender domain (SPF, DKIM, DMARC), SES production access and bounce and complaint handling.
- Triggers: fixture published, material revision or cancellation → High, in-app + email, acknowledgment of the exact revision; requests, approvals, evidence and corrections → Normal, in-app (email opt-in); failed or overdue mandatory shared check → High, in-app + email; competition publication and information → Info, in-app only.
- Receipt due = max(publication, min(publication + 24 h, start − 6 h)); cancellation + 1 h; halfway reminder if ≥ 30 min remain; organizer told once at due; within 6 h of start, escalation every 30 min, at most twice, then manual.
- A new revision needs a new acknowledgment; earlier receipts are kept but never carried forward (Doc 04, Doc 06 K05).
- Built defaults (D-054, policy `D-054.1`) stay for the readiness triggers; D-059 becomes policy version 2 with P6, P12.14 and P7.5 (step 7 of D-063).

## Work packages (in order)

| ID | Work package | Status | Owner | Depends on | PR / commit |
|---|---|---|---|---|---|
| P7.1 | Tables: notice, recipient, delivery attempt, acknowledgment | ✅ Done | B | P4 | PR #12 |
| P7.2 | Sending pipeline: event → notices; access re-checked before sending; inbox; email adapter | ✅ Done | B | P7.1, P6.1 | PR #12 (readiness triggers; fixture triggers come with P6.1) |
| P7.3 | Read versus acknowledged kept separate; acknowledgment tied to a person and a version | ✅ Done | B | P7.1 | PR #12 |
| P7.4 | Badge and unread-count endpoints for cheap polling | ✅ Done | B | P7.1 | PR #12 |
| P7.5 | Reminders, escalation and notification preferences | 🔄 In progress (part 1 D-059 triggers, 2026-12-24; part 2 preferences, 2026-12-28) | B | P7.2, P7.3, P6.2; D-059 | |

### What is built (2026-12-16, D-054; merged in PR #12)

- **Code:** `backend/notifications/`, `backend/platform_core/jobs.py`, `backend/outbox/worker.py`, `backend/organizations/selectors.py`, `backend/access/selectors.py`, `backend/readiness/selectors.py`, `frontend/src/features/notifications/`
- **Tests:** `backend/notifications/tests/test_notifications.py`, `backend/notifications/tests/test_module.py`, `backend/access/tests/test_permission_matrix.py`, `frontend/e2e/notifications.spec.ts`, `frontend/e2e/organizer/shell.spec.ts`
- Built ahead of C07 on D-054's defaults; the module's README lists models, rules, endpoints and events.
- Readiness triggers: evidence submitted (organizer), changes requested and update requests (venue; the
  update request asks for a receipt). Fixture triggers wait for P6.1, overdue checks for P12.14.
- The table plan below was simplified: `DeliveryAttempt` is one `EmailDelivery` row per recipient with an attempt
  counter (the provider ID and webhooks come with C07); the obligation is `Acknowledgment`, whose ID is the receipt.
- Email: adapter on Django's mail backend, off by default (`NOTIFICATIONS_EMAIL_ENABLED`), run by the
  worker's frequent jobs (`platform_core/jobs.py`).
- The bell in the Organizer and Venue top bars: counts polled every 60 seconds while visible, tabs
  All / Unread / Needs acknowledgment, load more, mark all read (watermark), open → mark read and go to the record,
  inline "Confirm receipt" with the receipt shown.
- Doc 04 tests covered: N01, N02, N03, N04, N05 (retry, failure, cancel; no webhooks yet), N07, N09, N10.
  Still open: N06 (P7.5) and the full N08 accessibility review.

### P7.1 Tables
- **Code:** `backend/notifications/models.py`, `backend/notifications/migrations/0001_initial.py`
- **Tests:** `backend/notifications/tests/test_notifications.py`, `backend/notifications/tests/test_module.py`
- `Notice`: source event, source revision, rule and its version, priority, expiry. One per source event and rule.
- `Recipient`: inbox row and read time.
- `DeliveryAttempt`: channel, attempt number, state, next retry, provider ID, cleaned error.
- `AcknowledgmentObligation`: exact revision, required assignment, deadline, state, receipt. One receipt per obligation.
- States (Doc 04 §06), each kept separately:
  - notice: Active → Superseded / Retracted / Expired;
  - read: Unread ↔ Read;
  - delivery: Pending → Queued → Submitted → Delivered, plus Temporary failure → Retry, Permanent failure, Suppressed, Canceled;
  - acknowledgment: Pending → Acknowledged / Waived / Superseded / Revoked. Overdue is computed, not stored.

### P7.2 Sending pipeline
- **Code:** `backend/notifications/rules.py`, `backend/notifications/services.py`, `backend/notifications/email.py`, `backend/platform_core/jobs.py`, `backend/outbox/worker.py`
- **Tests:** `backend/notifications/tests/test_notifications.py`, `backend/access/tests/test_permission_matrix.py`
- Consumes `fixture.schedule_published` (format owned by `scheduling/events.py`). Recipients are the organizations currently participating in the event; each one's access is re-checked just before sending.
- Doc 04 §05 triggers: fixture published or materially changed; change request submitted; decision recorded; evidence submitted or correction requested; mandatory check failed or overdue; venue update request or response; competition published. Readiness events already exist (`readiness.*`, P12.1).
- Email goes through an adapter behind a switch that is off by default. The plan recommends django-anymail once the provider is chosen.
- Webhooks must be signed and protected against replay. Retries use backoff (proposed 1 min, 5 min, 15 min, 1 h, 4 h). A bounce suppresses email but never the in-app obligation.
- No private checklist notes or personal data in email; no tracking pixels.

### P7.3 Read versus acknowledged
- **Code:** `backend/notifications/services.py`, `backend/notifications/api/views.py`, `frontend/src/features/notifications/NotificationBell.tsx`
- **Tests:** `backend/notifications/tests/test_notifications.py`, `frontend/e2e/notifications.spec.ts`
- Acknowledging is idempotent and never automatic; a provider's "delivered" status never sets "acknowledged".
- An unregistered venue or club reference has no inbox. It shows as "no eligible recipient", and the acknowledgment denominator never shrinks silently.

### P7.4 Badges
- **Code:** `backend/notifications/selectors.py`, `backend/notifications/api/badge_urls.py`, `frontend/src/features/notifications/useBadges.ts`
- **Tests:** `backend/notifications/tests/test_notifications.py`, `frontend/e2e/notifications.spec.ts`, `frontend/e2e/organizer/shell.spec.ts`
- Built: `GET /api/v1/me/notifications/`, `GET …/{id}/`, `POST …/{id}/read/`, `…/unread/`, `…/read-all/`, `POST …/{id}/acknowledge/`, `GET /api/v1/me/badges/` (weak ETag; unchanged counts answer 304).
- Mark-all-read uses a watermark, so notices that arrive afterwards stay unread (N07).

### P7.5 Reminders, escalation and preferences
- **Why:** Doc 04 §05 defines deadlines and escalation steps that no current work package covers.
- **Part 1, built 2026-12-24 (policy `D-059.2`):** D-059's triggers for the sources that exist now, in
  `backend/notifications/rules.py` (the table there is the reference):
  - Team & Access (P12.3): a privileged grant or invitation, a member's role request and an
    ownership transfer tell whoever may decide (the same rule as the Approve button); the nominee
    hears of a nomination; whoever asked hears the outcome. Normal, in-app, no email until
    preferences (part 2). Whoever acted is never told of their own action; once a request is
    decided or withdrawn its "waits for you" notices are retracted (no longer unread).
  - Competitions (P5.3): activated, completed, canceled, and an event canceled on its own → Info,
    in-app, to the organizer's `competition.view` holders. An event canceled → **High** with an
    email copy to the hosting venue (no receipt: receipt deadlines come with part 3).
  - Not notified: event started, completed, abandoned, times corrected; archived competitions.
  - Engine: rules may name their people, look up the organization, choose their target, email
    and policy version; readiness rules and their notices keep `D-054.1`.
  - Tests: `backend/notifications/tests/test_policy_v2.py`; `frontend/e2e/notifications.spec.ts`
    (a role request opens in Team & Access from the bell).
- **Part 2, built 2026-12-28 (Doc 04 WF-04G):** notification preferences in
  `backend/notifications/preferences.py`. Each rule has a category; per category and channel a
  person's choice is required (locked on), optional (on or off by default) or not offered:
  Team & Access email optional (off), Readiness email optional (on), Competition updates in-app
  optional (on); everything else always on. Choices are the person's own in every workspace and
  affect future notices only; opting out is not "unreached". `GET`/`PUT
  /api/v1/me/notification-preferences/` (audited `notification.preferences_changed`); the bell's
  "Notification settings" dialog in the Organizer and Venue workspaces. Tests:
  `backend/notifications/tests/test_preferences.py`, `frontend/e2e/notifications.spec.ts`.
- **Still to do:** part 3 receipt deadlines, reminders and escalation (Phase 8), the SES adapter
  (Phase 9); fixture triggers when P6 lands. Settings (P12.7) links to the preferences dialog.
- Acknowledgment due time: the earlier of publication + 24 h or the fixture start − 6 h, and never in the past. For a cancellation with no future start, 1 h.
- High-priority notices get a reminder halfway to the due time when at least 30 minutes remain. At the due time, the organizer coordinator is told once.
- Within 6 h of the start, the duty lead is told every 30 minutes, at most twice; after that, outreach is manual.
- Nothing is sent after supersession, resolution or revocation.
- Preferences: required operational notices are always on in-app; optional notices can be switched on or off per channel. A change affects future notices only.
- **Sources ready (P5.3, the wave 1 hand-off from Developer A, in PR #14):** `competition.activated`, `.completed`, `.canceled`, `.archived`; `event.started`, `.completed`, `.abandoned`, `.canceled` (with `cause` when its competition was canceled), `.times_corrected` ([contracts/events.md](../contracts/events.md)). Payloads carry IDs and UTC times only; read reasons through `competitions.selectors`.
- **Accepted when:** Doc 04 N06 passes. Timing is computed in UTC; cooldown, expiry, waiver, role changes and duplicate suppression all hold.

## Exit criteria

- [ ] Doc 04 N01–N10 pass:
  - one inbox entry per recipient on replay;
  - scope;
  - read is not acknowledgment;
  - supersession;
  - provider failure;
  - escalation;
  - counts;
  - accessibility (frontend);
  - acknowledging never approves or closes the source;
  - a full trace from event to receipt.
- [ ] FSD T14, T15 and T16 pass.
- [x] A recipient revoked after the message is queued receives nothing (email canceled, acknowledgment revoked; 2026-12-16).
- [x] Replaying an event creates no duplicate notices (2026-12-16).

## Frontend unlocked

- The notifications bell in the Organizer shell.
- The real recipient list in the fixture drawer.
- Notification preferences (linked from Settings, Doc 13).

## Acceptance evidence

(Filled when the phase is accepted.)

- 2026-12-16, P7.1–P7.4 (PR #12): backend `scripts/ci.sh` **480 tests OK** (1 skipped), **97% coverage**
  (notifications: services 97%, selectors 94%, models 95%, email 93%), OpenAPI zero warnings (43 paths);
  browser tests for the bell on 3 viewports **47 passed, 1 skipped**; GitHub checks green before merge.

## Progress log

(One line per merged pull request.)

- 2026-12-16 · P7.1–P7.4 · PR #12 · notifications core: notices from readiness events, inbox, read versus acknowledged, email behind a switch (off), unread badge; the bell in the Organizer and Venue workspaces (D-054).
