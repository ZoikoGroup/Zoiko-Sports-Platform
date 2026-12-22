# D-056 — Fixture approvals, conflicts and readiness rules (C06)

| Field | Value |
|---|---|
| Status | ✅ Confirmed (CTO direction; Founder/Product ratification pending) |
| Date | 2026-12-18 |
| Decided by | CTO: decision response of 2026-12-15, §3 and §6 |
| Phase | P6 (P6.1–P6.6), P12 (P12.9, P12.12, P12.15) |
| Company reference | C06 (was K4, K5, D08; conflicts 8–10 in [specifications.md](../specifications.md)) |

## Context

P6 had no approval matrix or conflict rule, and readiness ran on 4 check states and a fixed
suggested list (D-047, D-049). The CTO answered both on 2026-12-15.

## Decision

**Fixtures**
- **Publication (3.1):** independent organizer approval of the exact proposal version for the first
  publication and every material change (time, date, duration, venue or resource, entrants,
  postponement, cancellation, anything that changes obligations). The proposer never approves their
  own proposal, even through a second role or account. The published revision stays authoritative
  until the new one is published atomically.
- **Venue confirmation (3.2):** required for the first allocation and any change to the occupied
  interval, resource or venue. A known conflict blocks it. For a reference-only venue (synthetic only)
  the organizer records the external representative, evidence and exact allocation, validated by an
  independent reviewer; never shown as the venue's own answer.
- **Club consultation (3.3):** every affected club is consulted on first publication and material
  changes. A response is optional; the attempt, deadline and outcome are mandatory. Deadline = the
  earlier of sent + 24 h or proposed start − 6 h, never before sent. Silence is not consent. A
  missed urgent deadline needs direct contact where feasible, a logged reason and independent approval.
- **Conflicts (3.4):** block overlapping allocations of the same exclusive venue resource, or of the
  same participant team (two separate hard rules). Default 15-minute venue turnover after each
  fixture, configurable per venue or resource, never below 0. Half-open intervals `[start, end)`.
  Multi-court venues use court or field resource IDs; an unknown subdivision makes the whole venue
  one resource. Drafts reserve nothing.
- **Publication guard:** in one transaction, check the current proposal version, parent states,
  exact approval, venue response, documented consultation, active participants, verified allocation
  and current conflicts; recheck on commit (PostgreSQL exclusion constraints or equivalent locking).
  Publish the immutable revision, audit entry and outbox event together; notify only after commit.
  A material edit invalidates earlier approvals, confirmations and consultations.

**Readiness**
- **Ownership (3.5):** the organizer owns versioned event or sport templates and the mandatory
  shared requirements; the venue owns its private checks. A venue may share an optional private
  check; it can never make a required shared check private or remove it. Venue-only details never
  enter organizer counts, exports or search.
- **Pilot minimum shared checks:** venue allocation confirmed (before publication, linked to the
  allocation confirmation); playing surface and equipment (60 min before the first affected fixture);
  access and staffing plan (60 min before); event communications and handover (30 min before). Not a
  safety certification; leads may add mandatory local checks before assignment. A changed start
  recalculates due times.
- **States (3.6):** Not started → In progress → Submitted → Accepted or Changes requested; Changes
  requested → In progress → Submitted; Not applicable only with approval and template permission;
  Accepted may reopen on a material change (history kept). A separate result Pass / Fail /
  Not assessed; only a current passing submission can be accepted. Shared checks are reviewed by an
  organizer reviewer, private ones by a venue reviewer; nobody reviews their own submission.
- **Finished events (6.1):** an event leaves the active readiness view 24 hours after its confirmed
  terminal time (actual end, or cancellation effective time), server UTC. A missing actual end keeps
  it visible and flagged. Then it moves to a History view; open obligations stay in the Action Center.
  Terminal events leave the K04 denominator at once.

## Consequences

- P6.6 (venue and club responses) is part of the publication guard, so it is built with P6.1–P6.5,
  not later.
- Replaces D-049 (twelve suggested items) and the readiness parts of D-047 (4 states). Built
  checklists keep their checks; P12.15 migrates states and adds templates and results, P12.12 gains
  templates, P12.9 uses terminal time + 24 h (needs D-057's actual end).
- File evidence only when D-060's storage gates pass; otherwise structured observations.
