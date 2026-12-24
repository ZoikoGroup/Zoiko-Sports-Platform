# D-058 — Role catalogue, delegation, linking and 72-hour invitations (C03)

| Field | Value |
|---|---|
| Status | ✅ Confirmed (CTO direction; Founder/Product ratification pending) |
| Date | 2026-12-18 |
| Decided by | CTO: directive of 2026-12-17 §02–§03, §09 |
| Phase | P12 (P12.3), P2, P3, P5.5 |
| Company reference | C03 (was GP1, GP2, K1, K7; conflicts 11–13 in [specifications.md](../specifications.md)) |

## Context

The code runs 7 seed roles (D-039), 7-day invitations (D-026), an Individual workspace (D-024) and
interim self-service rules (D-053). The directive adopts Doc 08.

## Decision

- **Roles:** Doc 08's 11 customer roles as stable aliases mapped to the existing data-driven roles
  and permissions (no new permission engine): ORG_OWNER, ACCESS_ADMIN, ORG_VIEWER (organizer, venue,
  club); COMP_MANAGER, SCHEDULE_REVIEWER, EVENT_LEAD (organizer); VENUE_LEAD, VENUE_CONTRIBUTOR
  (venue); READINESS_REVIEWER (organizer or venue); TEAM_COORDINATOR (club); EVENT_PARTICIPANT (all,
  event-scoped). Every operation, including list, count, search, export and stream, maps to a
  permission; an unknown action or scope is denied. Role names are never authorization by themselves.
- **Separation of duties:** across all of one person's memberships and accounts. No self-approval,
  no self-review, no self-grant; no bypass by owner, staff or API client.
- **Who grants what:** an owner grants and removes eligible roles in their organization, never
  self-elevates, never removes the last active owner. Privileged grants (access admin, schedule
  reviewer, readiness reviewer, venue lead, event lead) need step-up and a second authorized owner or
  governed Security approval. ACCESS_ADMIN delegates only viewer, competition manager, venue
  contributor, team coordinator and event participant, within its scope, never to itself.
  Operational leads assign work to members who already hold a role; they never create grants.
- **Ownership:** first owner by verified enrollment with independent verification; transfer to a
  verified nominee with acceptance and independent review, atomic; the last-owner rule always holds.
- **Linking a reference record (§03):** COMP_MANAGER proposes; the organizer's ORG_OWNER (not the
  proposer) approves; the candidate organization's ORG_OWNER accepts. Pending → accepted / declined /
  expired, rechecked atomically. Linking grants no membership or event access; a separate scoped
  share does. Disputes go to governed Security or Support review; staff never link alone.
- **Invitations:** expire **72 hours** after issue (UTC); single use, hashed, verified matching email,
  inviter and scope rechecked on acceptance; a resend revokes the earlier token; rate-limited.
  Temporary event grants expire no later than actual event close + 7 days.
- **Individual (§09):** account level only (profile, security, accepting invitations, switching into a
  membership). No workspace, no dashboard, no staff realm access.
- **Staff realm:** Doc 12's 5 staff roles, separate identity, MFA, case-based read grants of at most
  60 minutes with independent approval; no impersonation and no customer decision writes.

## Consequences

- Supersedes D-039 (7 seed roles), D-026 (7 days), D-024 (Individual workspace) and D-053 (interim
  delegation) once P12.3 lands. Until then the built behaviour stays; P12.3 migrates every membership
  with the mapping of D-062.
- The sign-in tile for Individual disappears (D-052 keeps the matching rule for the other tiles).
- Security + Product sign the role-to-permission matrix before release (directive §01); the
  permission matrix test grows to the 11 roles.
- Fixes S8: the frontend gates workspaces on permissions, not organization kind.

**Update (2026-12-22, P12.3 part 2):** built as decided: the delegation rules, step-up, second-owner
approval of privileged grants (Zoiko decides when there is no second owner, D-062), access requests,
ownership transfer with nominee acceptance, invitations with several roles, 72-hour invitations and
resend. Two deviations, by choice of the developer team (Developer B, 2026-12-22):

- **Individual kept by choice:** the Individual workspace and its sign-in tile stay; "account only"
  waits for a product decision. D-024's behaviour remains in force until then.
- **Scoped and temporary grants deferred** to P12.17 (⏸): every grant still covers the whole
  organization.

Pending 7-day invitations issued before the change keep their expiry; new ones last 72 hours.
