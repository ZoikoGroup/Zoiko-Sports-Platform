# D-062 — Engineering defaults for what the decisions leave open

| Field | Value |
|---|---|
| Status | 🟡 Assumed |
| Date | 2026-12-18 |
| Decided by | Engineering (for Security and Product sign-off) |
| Phase | P12.3, P6.1, P5.2 |
| Company reference | C03, C06 (gaps in D-055 to D-058) |

## Context

The decisions of D-055 to D-061 leave a few details to engineering. Each default below is
replaceable without changing the decided rules.

## Decision

- **Role migration (C03):** existing memberships move to the 11 roles as follows, then Security and
  Product sign the matrix: `organization_access_manager` → ACCESS_ADMIN (and ORG_OWNER for the
  organization's first access manager, so every organization keeps one owner);
  `competition_director` → COMP_MANAGER + SCHEDULE_REVIEWER + EVENT_LEAD + READINESS_REVIEWER;
  `organizer_coordinator` → COMP_MANAGER; `officials_coordinator` → EVENT_PARTICIPANT;
  `venue_manager` → VENUE_LEAD + READINESS_REVIEWER; `venue_staff` → VENUE_CONTRIBUTOR;
  `club_coordinator` → TEAM_COORDINATOR. Where one person would end up able to approve their own
  proposal, separation of duties still applies at request time.
- **Step-up for privileged grants:** re-enter the password within the last 5 minutes until customer
  MFA is decided.
- **Second approver when an organization has one owner:** privileged grants are queued for governed
  Security approval; until the staff console exists (P12.6) they are done by an operator command,
  audited.
- **Venue resources:** maintained by VENUE_LEAD; a venue without resources is one exclusive resource.
- **Teams:** a club organization holds one or more teams; organizer-scoped reference teams are
  allowed. A team, not a club, is the participant in fixtures and conflicts.

## Consequences

- P12.3 (roles), P6.1 (resources), P5.2 (teams) build on these. Changing a default is a data or
  migration change, not a redesign.
