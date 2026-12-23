# D-026 — Invitations expire after 7 days

| Field | Value |
|---|---|
| Status | ♻ Superseded by D-058 |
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

**Decided (2026-12-18, D-058):** invitations expire 72 hours after issue, and a resend revokes the earlier token. The 7-day default stays until P12.3 changes the setting to hours.

**Built (2026-12-22, P12.3):** `INVITATION_TTL_HOURS` (default 72, 1–720) replaces `INVITATION_TTL_DAYS`; the operator command takes `--expires-hours`; `POST /api/v1/invitations/{id}/resend/` revokes the earlier link. Pending 7-day invitations keep their expiry.
