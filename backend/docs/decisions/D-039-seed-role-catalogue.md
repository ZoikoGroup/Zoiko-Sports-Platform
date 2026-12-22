# D-039 — Seed role catalogue and permissions

| Field | Value |
|---|---|
| Status | ♻ Superseded by D-058 |
| Date | 2026-11-26 |
| Decided by | Engineering |
| Phase | P3 |
| Company reference | GP1, GP2 |

## Context

Roles and permissions must be data before any business endpoint exists, but the company has not signed off the role catalogue (GP1) or delegation rules (GP2).

## Decision

Seed the roles the documents name: competition_director, organizer_coordinator, officials_coordinator (organizer); venue_manager, venue_staff (venue); club_coordinator (club); organization_access_manager (any kind). Leads see organization, members, activity and the audit trail; access managers also manage members and invitations; staff roles see organization and activity. Roles already used by existing members but not in the catalogue are kept as non-assignable legacy roles with no permissions.

## Consequences

`backend/access/migrations/0002_seed_catalogue.py`; `backend/organizations/migrations/0003_roles_from_catalogue.py`. Changing it is a data change (`manage.py access grant|revoke` or a migration), not a code change.

**Challenged (2026-12-04):** Document 08 proposes 11 customer roles with delegation limits
(owner, access admin, viewer, competition manager, schedule reviewer, event lead, venue lead,
venue contributor, readiness reviewer, team coordinator, event participant). Document 14 asks
Security to adopt them (C03). The seed stays until C03 closes. P12.3 then migrates existing
memberships to the new codes (D-048; conflict 11 in [specifications.md](../specifications.md)).

**Decided (2026-12-18, D-058):** Doc 08's 11 roles. The seed stays until P12.3 migrates every membership with the mapping of D-062.
