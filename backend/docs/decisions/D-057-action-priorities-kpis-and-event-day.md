# D-057 — Action priorities, KPIs, event day, actual event end and duty roster (C08)

| Field | Value |
|---|---|
| Status | ✅ Confirmed (CTO direction; Founder/Product ratification pending) |
| Date | 2026-12-18 |
| Decided by | CTO: decision response of 2026-12-15 §4; directive of 2026-12-17 §04 |
| Phase | P8, P9, P12.2, P5.3 |
| Company reference | C08 (was GB4, K6) |

## Context

P8, P9 and P12.2 waited for the priority rules, KPI formulas and event-day policy. The directive
also answered who records an event's actual start and end, and where the duty roster lives.

## Decision

- **Priority (C08 4.1, 4.2):** Doc 05 as written. Critical only for an explicit approved critical
  exception; High = failed shared mandatory check, overdue mandatory obligation, outstanding material
  fixture acknowledgment, or a blocking dependency due within 6 h; Normal = other actionable
  obligations; Info = notifications only. Highest matching rule wins. Sort: priority, overdue first,
  earliest due (none last), created time, stable ID. Deadlines come from the source; none is
  invented. No manual priority overrides; corrections are authorized and audited.
- **Reminders:** non-receipt obligations remind at due − 2 h where feasible, notify once at due,
  follow up once at + 2 h. Receipt obligations follow D-059. An unassigned or revoked assignee routes
  at once to the duty owner. Sending stops on closure, supersession or revocation.
- **KPIs (4.3, 4.4):** Doc 06 K01–K05 exactly, on one server UTC snapshot and one scope; window
  `[T, T + 7 days)` for K01 only. No denominator → N/A, source unavailable → Unknown, stale → time
  and warning; never a fake 100% or 0. Registered teams, revenue, audience and undefined figures are
  hidden. Worked example to pass: K01–K05 = 2, 5, 1, 4/6, 1/2.
- **Event day (4.5):** Doc 07 lifecycle with Doc 05 severity. The organizer's named event lead is the
  primary duty owner, a named deputy the backup; venue and club leads handle their own work. Response
  targets: Critical ≤ 5 min with immediate manual contact; High ≤ 15 min; Normal ≤ 60 min or the
  earlier source deadline; Info no action. A missed target escalates to the deputy, never to
  Critical automatically. No medical or minors' case data.
- **Actual start and end (directive §04):** recorded by the assigned EVENT_LEAD on Scheduled → In
  progress and In progress → Completed / Abandoned (UTC instant, input zone, recorded time, actor,
  source, expected version). No future start; end ≥ start and ≤ now; abandonment needs a reason.
  Canceled is pre-start only, with its effective time, never a fabricated end. A correction needs a
  second, independent event lead; otherwise it is blocked. Venue and club leads may report times but
  never change the event's status.
- **Duty roster (directive §04):** event-scoped duty assignments on the event (Doc 07), versioned,
  no HR module: event, duty type (organizer primary or deputy, venue, each team), organization,
  member, coverage window (UTC), verified contact reference, fallback owner, status, version, assigned
  by and at. Primary and deputy are different people. A gap or revocation opens a coverage action.

## Consequences

- P8.5 implements the priority and reminder rules; P9.1–P9.2 the KPIs; P12.2 sessions, exceptions,
  targets and the duty roster; P5.3 the event lead's start, end and correction commands.
- Overview cards without a definition are removed from the page, not shown as zero.
- The readiness History rule of D-056 depends on the actual end recorded here.
