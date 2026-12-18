# D-054 — Notifications: triggers, recipients and acknowledgment defaults until C07

| Field | Value |
|---|---|
| Status | 🟡 Assumed |
| Date | 2026-12-16 |
| Decided by | Engineering |
| Phase | P7 (P7.1–P7.4) |
| Company reference | C07 (was GI2, GB3, GB6) |

## Context

Doc 04 specifies notifications and acknowledgments, but its §05 triggers, recipients and
escalation are proposals waiting for company decision C07, along with the email provider, the
sender domain and the suppression list. The readiness events (P12.1, P12.10, P12.11) already
exist, so the in-app part can be built on them now. The fixture triggers wait for P6, and the
overdue trigger waits for P12.14.

## Decision

Until C07 closes, these are the defaults (policy version `D-054.1`, recorded on every notice and
acknowledgment):

- **Triggers** (Doc 04 §05, proposed defaults, Normal priority):
  - evidence submitted for a **shared** check → the organizer's members holding `readiness.review`, no acknowledgment;
  - changes requested on a check → the venue's members holding `readiness.submit`, no acknowledgment;
  - an update request → the venue's members holding `readiness.venue_view`, **acknowledgment of receipt required**.
- **Recipients:** the active members of the organization whose role grants the rule's permission
  at the moment the event is processed. Reading needs that permission still, in that workspace.
  If nobody qualifies, a "no eligible recipient" row is kept, so the denominator never shrinks
  silently.
- **Acknowledgment:** explicit, never automatic, and bound to the notice's revision, the person,
  the organization, their role and the policy version. Confirming again returns the same receipt.
  It never changes the request or check it is about. **No due time is set**: Doc 04's due times and
  escalation (P7.5) wait for C07. A membership suspension, removal or role change revokes pending
  acknowledgments the person can no longer act on.
- **Supersession:** a newer notice from the same rule about the same thing gets the next revision. The
  older one is superseded, its pending acknowledgments close, and receipts already given are kept.
- **Text:** names only. Never the update request's message, a reviewer's note or personal data.
- **Email:** off (`NOTIFICATIONS_EMAIL_ENABLED=false`). When switched on, it goes through Django's
  configured mail backend. Access and supersession are checked again just before sending.
  Retries back off at 1 min, 5 min, 15 min, 1 h and 4 h, then the email is marked failed. Only
  the error's class is stored.
- **Not built:** reminders, escalation and preferences (P7.5), delivery webhooks and the
  suppression list (C07), fixture triggers (P6), overdue checks (P12.14), and push (P10). The bell
  polls every 60 seconds.

## Consequences

- New module `backend/notifications/`: consumer `notifications.inbox`; endpoints under
  `/api/v1/me/notifications/` and `GET /api/v1/me/badges/` (rule "context"); a frequent worker
  job `notifications.send_email` (`platform_core/jobs.py`).
- The bell in the Organizer and Venue workspaces is live.
- C07 replaces these defaults with the approved triggers, recipients, due times and provider, under a
  new policy version. Earlier receipts keep `D-054.1`.

**Update (2026-12-18):** C07 is answered in D-059. These defaults stay for the built triggers (D-054.1); D-059's policy arrives as version 2 with P6, P12.14 and P7.5.
