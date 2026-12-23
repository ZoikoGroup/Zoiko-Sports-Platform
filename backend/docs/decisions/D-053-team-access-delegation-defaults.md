# D-053 — Team & Access self-service: delegation defaults until C03

| Field | Value |
|---|---|
| Status | ♻ Superseded by D-058 |
| Date | 2026-12-15 |
| Decided by | Engineering |
| Phase | P12 (P12.16) |
| Company reference | C03 (was GP1, GP2, K7) |

## Context

The Team & Access page needs members to invite people, change roles and end access themselves
(P2.7, deferred by D-032). Doc 08's delegation rules (independent approvals, fresh sign-in for
privileged grants, scoped and temporary grants) and its 11-role catalogue wait for company decision
C03. The seed catalogue (D-039) is still in force.

## Decision

Until C03 closes:

- **Who:** inviting and withdrawing need `invitation.manage`; changing a role and ending access need
  `membership.manage`. Seeded, only the Organization access manager has them.
- **Roles that manage access stay with Zoiko:** a role granting `membership.manage` or
  `invitation.manage` is never given, changed or taken away through self-service; operators use
  `manage.py organizations`. This also keeps at least one access manager in every organization.
- **Never your own access:** nobody changes or ends their own membership (403 `own_access`).
- **Whole organization:** invitations and roles cover the whole organization; no competition, event
  or region scope and no expiry beyond the invitation's own (`INVITATION_TTL`, 7 days by default).
- **Ending access** sets the membership to revoked (kept for history); the member loses the
  workspace on their next request, and a new invitation can bring them back.
- **Stale edits:** memberships carry a `version` (D-046); a role change or removal states it and an
  older one answers 409.
- **Roles as permission groups:** the page's "Permission Groups" are the organization's roles.
- Not built: access requests and reviews (approvals), so the page's pending approvals stay empty.

## Consequences

- `organizations.services.invite_member`, `withdraw_invitation`, `change_member_role`,
  `remove_member`; endpoints under `/api/v1/invitations/` and `/api/v1/memberships/`; the screen
  `GET /api/v1/organizer/team-access/`. New event `membership.role_changed` (activity feed).
- C03 replaces these defaults: scoped grants, approvals, ownership and the 11 roles (P12.3).

**Decided (2026-12-18, D-058):** owners, ACCESS_ADMIN delegation limits, privileged grants with step-up and a second approver, scoped and temporary grants. These defaults stay until P12.3.

**Replaced (2026-12-22, P12.3):** owners and access administrators now delegate by D-058 (`organizations/policies.py`); access requests and reviews are built. Scoped and temporary grants: P12.17.
