# P7 — Notifications and acknowledgments

| Phase | Status | Owner | Needs | Decisions | Unlocks |
|---|---|---|---|---|---|
| P7 | ⬜ Pending | B | P6 (core: P4 + P6 event formats, see D-035) | C07 (was GI2, GB3, GB6) | Notifications bell |

**Objective:** a delivered message is never treated as a confirmed one.

**Layer:** L4. **Track:** platform (B).

**Entry criteria:** P6 merged (approved roadmap). D-035 proposes building P7.1–P7.4 during P6, against the event formats P6 publishes first, and connecting them when P6 merges. Until D-035 is confirmed, wait for P6.

**Specified by:**
- Doc 04, Notifications & Acknowledgments:
  - inbox and bell; recipient status WF-04F; preferences WF-04G;
  - triggers and escalation thresholds §05, state model §06, backend contract §07;
  - delivery reliability and tests N01–N10 §08.
- Doc 16 §04: the email provider proposal.

Older sources: FSD §17, T14–T16; HO T05/T07/T08.

**Company decisions needed:**
- **C07 (IT + Product):**
  - the email provider (Doc 16 proposes Amazon SES if AWS is chosen);
  - the sender domain with SPF, DKIM and DMARC;
  - delivery webhooks and the suppression list;
  - the recipient, acknowledgment and escalation policy.
- Until then: in-app notices only; email behind an adapter with its switch off, and the console backend locally.
- A new revision needs a new acknowledgment; earlier receipts are kept but never carried forward (Doc 04, Doc 06 K05). This replaces the open question GB6.

## Work packages (in order)

| ID | Work package | Status | Owner | Depends on | PR / commit |
|---|---|---|---|---|---|
| P7.1 | Tables: notice, recipient, delivery attempt, acknowledgment | ⬜ Pending | B | P4 | |
| P7.2 | Sending pipeline: event → notices; access re-checked before sending; inbox; email adapter | ⬜ Pending | B | P7.1, P6.1 | |
| P7.3 | Read versus acknowledged kept separate; acknowledgment tied to a person and a version | ⬜ Pending | B | P7.1 | |
| P7.4 | Badge and unread-count endpoints for cheap polling | ⬜ Pending | B | P7.1 | |
| P7.5 | Reminders, escalation and notification preferences | ⬜ Pending | B | P7.2, P7.3; C07 | |

### P7.1 Tables
- Planned code: new module `backend/notifications/`.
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
- Consumes `fixture.schedule_published` (format owned by `scheduling/events.py`). Recipients are the organizations currently participating in the event; each one's access is re-checked just before sending.
- Doc 04 §05 triggers: fixture published or materially changed; change request submitted; decision recorded; evidence submitted or correction requested; mandatory check failed or overdue; venue update request or response; competition published. Readiness events already exist (`readiness.*`, P12.1).
- Email goes through an adapter behind a switch that is off by default. The plan recommends django-anymail once the provider is chosen.
- Webhooks must be signed and protected against replay. Retries use backoff (proposed 1 min, 5 min, 15 min, 1 h, 4 h). A bounce suppresses email but never the in-app obligation.
- No private checklist notes or personal data in email; no tracking pixels.

### P7.3 Read versus acknowledged
- Acknowledging is idempotent and never automatic; a provider's "delivered" status never sets "acknowledged".
- An unregistered venue or club reference has no inbox. It shows as "no eligible recipient", and the acknowledgment denominator never shrinks silently.

### P7.4 Badges
- `GET /api/v1/me/notifications/`, `POST …/{id}/read`, `POST …/{id}/acknowledge`, `GET /api/v1/me/badges/`. Unchanged responses come back empty (conditional requests).
- Mark-all-read uses a watermark, so notices that arrive afterwards stay unread (N07).

### P7.5 Reminders, escalation and preferences
- **Why:** Doc 04 §05 defines deadlines and escalation steps that no current work package covers.
- Acknowledgment due time: the earlier of publication + 24 h or the fixture start − 6 h, and never in the past. For a cancellation with no future start, 1 h.
- High-priority notices get a reminder halfway to the due time when at least 30 minutes remain. At the due time, the organizer coordinator is told once.
- Within 6 h of the start, the duty lead is told every 30 minutes, at most twice; after that, outreach is manual.
- Nothing is sent after supersession, resolution or revocation.
- Preferences: required operational notices are always on in-app; optional notices can be switched on or off per channel. A change affects future notices only.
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
- [ ] A recipient revoked after the message is queued receives nothing.
- [ ] Replaying an event creates no duplicate notices.

## Frontend unlocked

- The notifications bell in the Organizer shell.
- The real recipient list in the fixture drawer.
- Notification preferences (linked from Settings, Doc 13).

## Acceptance evidence

(Filled when the phase is accepted.)

## Progress log

(One line per merged pull request.)
