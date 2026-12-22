# D-049 — Readiness checklist set-up on a suggested list, before templates are decided

| Field | Value |
|---|---|
| Status | ♻ Superseded by D-056 |
| Date | 2026-12-10 |
| Decided by | Project lead (Engineering defaults) |
| Phase | P12 (P12.12) |
| Company reference | C06 (Doc 03 D03-2) |

## Context

Outside the demo seed nothing gave an event's venue a readiness checklist, so on a real
database the Venues & Readiness page stayed empty. C06 (who defines checklists, the standard
items, versioned templates, what the venue shares) is not decided yet.

## Decision

Until C06 closes, the organizer sets up the checklist of an upcoming event's venue from one
suggested list of twelve venue-safety items (three safety-critical), which it can untick, mark
critical or add to (1–100 unique titles), with one optional due time before the event starts.
Every check it sets up is shared with the organizer. One checklist per event and venue: a
second set-up returns the existing one unchanged. Permission `readiness.setup`, granted to
competition_director and organizer_coordinator.

## Consequences

- Code: `readiness/services.py` (`SUGGESTED_CHECKS`, `set_up_readiness`),
  `readiness/selectors.py` (`setup_candidates`), `readiness/api/views.py`
  (`GET /api/v1/venue-readiness/setup-options/`, `POST /api/v1/venue-readiness/`),
  `readiness/migrations/0004_setup_permission.py`, and the Set Up Readiness dialog
  (`frontend/src/features/organizer/venues/SetUpReadinessDialog.tsx`).
- When C06 decides templates (per sport, event or venue; versions pinned to the assignment; due
  rules; evidence policy), `SUGGESTED_CHECKS` becomes template data and P12.15 adds the version
  to each readiness record. Checklists already set up keep their checks.
- Private checks stay the venue's to add once it has its own workspace (P12.11, P12.5).

**Decided (2026-12-18, D-056):** organizer-owned versioned templates with the four pilot shared checks; the venue keeps its private checks. The suggested list stays until P12.12 and P12.15 add templates.
