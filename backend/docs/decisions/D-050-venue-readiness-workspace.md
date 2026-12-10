# D-050 — The venue reads its own readiness and submits evidence, before C06

| Field | Value |
|---|---|
| Status | 🟡 Assumed |
| Date | 2026-12-10 |
| Decided by | Project lead (Engineering defaults) |
| Phase | P12 (P12.11, P12.5 readiness part) |
| Company reference | C06 (Doc 03 WF-03E–G), Doc 09 |

## Context

Organizers could set up a checklist (P12.12) and review evidence (P12.10), but a venue had
no screen: evidence was submitted only by commands, and update requests were written but read
nowhere. C06 (states, request lifecycle) and C03 (what venues may see) are not decided.

## Decision

A venue reads the readiness of the events it hosts (not cancelled): every check, shared and
private, the organizer's reason when changes were requested, and every update request about
them, message included. It submits evidence as a title (files wait for P12.8); a submitted
check can get more evidence until the organizer accepts it. Permissions
`readiness.venue_view` and `readiness.submit`, granted to venue_manager and venue_staff.
Visibility is "readiness whose venue is my organization", not the P5.5 participation gate.
Venues sign in to a Venue Workspace with one page (Venue Readiness); the venue does not add
or edit checks yet.

## Consequences

- Code: `readiness/selectors.py` (`own_readiness`, `own_check`, `venue_board`, `venue_detail`),
  `readiness/api/views.py` (`POST /api/v1/readiness-checks/{id}/evidence/`),
  `workspaces/venue/readiness.py` (`GET /api/v1/venue/readiness/`, `GET /api/v1/venue/readiness/{id}/`),
  `readiness/migrations/0005_venue_permissions.py`, `frontend/src/features/venue/`.
- When C06 decides the request lifecycle (acknowledge, respond, close) and the check states,
  P12.15 extends these reads; when P5.5 lands, visibility may move to the participation gate.
- The rest of Doc 09's venue workspace (assigned events, calendar, allocation responses) stays in P12.5.
