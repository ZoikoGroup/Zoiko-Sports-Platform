# D-059 — Notification and email policy (C07)

| Field | Value |
|---|---|
| Status | ✅ Confirmed (CTO direction; Founder/Product ratification pending; external sending waits for the IT gate) |
| Date | 2026-12-18 |
| Decided by | CTO: directive of 2026-12-17 §05 |
| Phase | P7 (P7.2, P7.5) |
| Company reference | C07 (was GI2, GB3, GB6) |

## Context

P7.1–P7.4 run on D-054's defaults with email off. The directive sets the policy and the provider.

## Decision

- **Record:** the in-app inbox is authoritative. Email is a copy, never shown as "sent" without an
  attempt and a result. Provider delivery is never a person's receipt.
- **Provider:** Amazon SES in the approved AWS region; transactional only, no marketing, no chat or
  broadcast service. Development uses the adapter, a mock and the SES simulator. External sending
  stays off until the IT gate passes: verified sender subdomain (proposed
  `notifications.zoikosports.com`), SPF, DKIM and DMARC, regional production access, bounce and
  complaint handling, a monitored reply route.
- **Triggers:**

  | Trigger | Priority and channels |
  |---|---|
  | Verification, invitation, password reset | Identity-bound single-use links; no organization in the subject; rate-limited, neutral answers |
  | Published fixture, material revision, cancellation | High: in-app + email to affected eligible coordinators; acknowledgment of the exact revision required |
  | Non-material fixture change, competition publication, information | Info: in-app only |
  | Requests, approvals, evidence submitted, corrections | Normal: in-app; email only if opted in; no acknowledgment |
  | Failed or overdue mandatory shared check | High: in-app + email to the responsible owners; no acknowledgment |
  | Critical event exception | In-app + email, plus immediate manual contact |

- **Receipt deadlines (Doc 04):** due = max(publication, min(publication + 24 h, fixture start − 6 h));
  cancellation with no future start: publication + 1 h. A reminder halfway if at least 30 minutes
  remain; at due, the organizer is told once; within 6 h of the start, escalation every 30 minutes,
  at most twice, then manual outreach. An event lead may waive only where the source policy allows,
  with a reason and audit. No response is never an acknowledgment.
- **Delivery:** one intent per source event, rule, version and recipient; access rechecked just before
  dispatch; hard bounces and complaints suppressed; capped retries with jitter; dead letters reviewed;
  SES events through an authenticated route, deduplicated by message ID. No evidence, sensitive data or
  partner detail in email.
- **Preferences:** mandatory operational and security notices cannot be switched off in-app; optional
  email preferences are honoured.

## Consequences

- D-054 stays for what is built (policy version `D-054.1`); the triggers above become policy version
  2 with P6 (fixture triggers), P12.14 (overdue) and P7.5 (deadlines, reminders, preferences).
- The SES adapter is built behind `NOTIFICATIONS_EMAIL_ENABLED`, which stays false until the IT gate.

## Update 2026-12-24 — first triggers built (P7.5 part 1)

- Policy version `D-059.2` is live for: requests and approvals in Team & Access (Normal, in-app; no
  email until opt-in preferences exist), competition activated, completed and canceled and an
  event canceled on its own (Info, in-app), and an event canceled at a venue (High, in-app and
  email to the venue; no acknowledgment yet). Readiness keeps `D-054.1`.
- Choices made while building (Developer B's defaults, agreed 2026-12-24):
  the venue's cancellation notice asks for no receipt until receipt deadlines exist; event
  started, completed and abandoned stay in the activity feed only.
- Fixture triggers, receipt deadlines, reminders, preferences and the SES adapter remain to build.

## Update 2026-12-28 — preferences built (P7.5 part 2)

- "Mandatory operational and security notices cannot be switched off in-app; optional email
  preferences are honoured" is built as categories: in-app is required for Team & Access,
  readiness and venue event changes; only Competition updates (Info) can be switched off in-app.
  Email is optional for Team & Access (off by default) and readiness (on by default, as before),
  required for receipt-needing and High notices, and not offered for Info.
- Choices (Developer B's defaults, agreed 2026-12-28): per person in every workspace, not per
  workspace; they affect future notices only.
