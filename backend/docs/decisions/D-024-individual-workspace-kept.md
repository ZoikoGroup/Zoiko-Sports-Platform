# D-024 — The Individual workspace is kept

| Field | Value |
|---|---|
| Status | ♻ Superseded by D-058 |
| Date | 2026-11-25 |
| Decided by | Engineering |
| Phase | P2 |
| Company reference | K1 |

## Context

FSD/RBAC (Nov 5) include an Individual workspace; NAV/AUD (Nov 14) list Organizer, Venue, Club & Team and Internal Admin only.

## Decision

Keep Individual as a workspace (the FSD baseline) until Product decides.

## Consequences

`backend/organizations/selectors.py` (`INDIVIDUAL_CONTEXT`). Removing it later is a small change.

**Challenged (2026-12-04):** Document 08 proposes Individual as an account only (profile and
invitation acceptance, no workspace). This default stays until C03 closes (D-048; conflict 12 in
[specifications.md](../specifications.md)); the change lands in P12.3.

**Decided (2026-12-18, D-058):** Individual is account level only, with no workspace. The built workspace stays until P12.3 removes it with the Individual sign-in tile.

**Kept by choice (2026-12-22):** P12.3 keeps the Individual workspace and sign-in tile; they are needed later, and removing them waits for a product decision (D-058 update).
