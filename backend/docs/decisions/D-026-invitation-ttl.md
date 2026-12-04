# D-026 — Invitations expire after 7 days

| Field | Value |
|---|---|
| Status | 🟡 Assumed |
| Date | 2026-11-25 |
| Decided by | Engineering |
| Phase | P2 |
| Company reference | — |

## Context

The documents require expiring invitations without a duration.

## Decision

7 days by default, configurable 1–30 (`INVITATION_TTL_DAYS`); the operator command accepts `--expires-days`.

## Consequences

`backend/config/settings.py`; `backend/organizations/services.py`.

**Challenged (2026-12-04):** Document 08 proposes 72 hours. Only the default of
`INVITATION_TTL_DAYS` would change (it counts in days, so 72 hours = 3). This default stays until
C03 closes (D-048; conflict 13 in [specifications.md](../specifications.md)).
