# organizations

**Purpose:** organizations, memberships and invitations, and the rule for which workspace
contexts a person may act in right now.
**Built in:** P2 ([roadmap](../docs/roadmap/P02-identity.md)); Team & Access in P12.16 ([roadmap](../docs/roadmap/P12-remaining-modules.md), D-053). **Owner:** Developer A.

## Models

| Model | Notes |
|---|---|
| `Organization` | Kind organizer / venue / club; status pending → active → suspended; `verified_at`. New organizations start pending (D-025) |
| `Membership` | User × organization with a primary `role` from the access catalogue (stored by its code), status active / suspended / revoked, optional validity window, `version` (raised by every change; Team & Access edits state it, D-046) |
| `MembershipRole` | Every role a membership holds, primary included (D-058); permissions are their union. One row per membership and role |
| Database rules | Allowed kinds and statuses; an active organization is verified; a validity window ends after it starts; invitation emails are lower case; accepted or revoked invitations record when (D-046) |
| `Invitation` | Organization, email, optional `name` (how the inviter named the person), role, `token_hash` (SHA-256; the token itself is never stored), status pending / accepted / revoked, `expires_at`. At most one pending invitation per organization and email |

## Public interface (other modules may use)

| Function | Kind | What it does |
|---|---|---|
| `selectors.eligible_contexts(user)` | read | Every context the user may act in now, in sign-in tile order |
| `selectors.find_context(user, context_id)` | read | One context if still eligible, else `None` (one query at most) |
| `selectors.active_memberships(user)` | read | Memberships that currently grant a workspace |
| `selectors.members_with_roles(organization_id, roles)` | read | Internal IDs of active accounts whose membership grants a workspace now with one of these roles (notifications: who to tell) |
| `selectors.current_roles(user_id, organization_id)` | read | The roles an account holds in that organization now, primary first; empty without a membership (notifications re-check before sending) |
| `selectors.held_roles(membership)` | read | (code, name) of every role a membership holds, primary first |
| `selectors.invitation_for_token(token)` | read | The invitation an emailed token belongs to |
| `selectors.organization_names(ids)` | read | Display names by public UUID (event consumers) |
| `selectors.acting_organization(context)` | read | The organization a workspace context acts for (None for Individual) |
| `selectors.organization_by_public_id(id)` | read | Any organization by public UUID (callers' services check kind and status) |
| `selectors.active_venues(search)` | read | Active venue organizations, the choices for hosting an event (`GET /api/v1/events/venue-options/`, P5.8) |
| `services.create_organization`, `ensure_organization` | write | Create (pending, or verified for the demo seed) |
| `services.verify_organization`, `suspend_organization`, `reinstate_organization` | write | Organization status changes |
| `services.grant_membership`, `set_membership_status` | write | Add a member with one or more roles; suspend or revoke one |
| `services.add_member_role` | write | Add one role to an existing membership (operators naming an owner) |
| `services.create_invitation`, `revoke_invitation`, `accept_invitation` | write | The invitation lifecycle (D-026, D-027, D-028) |
| `services.invite_member`, `withdraw_invitation`, `change_member_role`, `remove_member` | write | Team & Access self-service with the delegation defaults of D-053 |
| `services.manages_access(roles)`, `delegable_roles(organization)` | read | Whether any of the roles decides who has access; the roles self-service may give |
| `selectors.team(organization, viewer)` | read | Members (active or suspended) by name, then open invitations, as `TeamEntry` rows |

A context exists only while the account is active, the membership is active and inside its
validity window, and the organization is active. The Individual workspace needs an individual
profile (D-024).

## Endpoints

| Endpoint | Purpose |
|---|---|
| `POST /api/v1/invitations/preview/` | Anonymous preview: organization, role, masked email, state |
| `POST /api/v1/invitations/accept/` | Signed-in user accepts; the new context becomes active |
| `POST /api/v1/invitations/` | Invite someone to the acting organization (`invitation.manage`, Idempotency-Key): `{email, role, name?, message?}`; `message` goes into the email only. 201 with the team row |
| `POST /api/v1/invitations/{id}/revoke/` | Withdraw a pending invitation (`invitation.manage`); 204, 404 for anything else |
| `PATCH /api/v1/memberships/{id}/` | Change a member's roles (`membership.manage`): `{role, version}` or `{roles: [...], version}`; the first is the primary |
| `POST /api/v1/memberships/{id}/remove/` | End a member's access (`membership.manage`): `{version}`; status becomes revoked |

Team & Access refusals (D-053): a role that manages access (400 on `role`), your own membership
(403 `own_access`), a member whose role manages access (403 `protected_member`), an active member's
address (409 `already_member`), a stale `version` (409 `version_conflict`). The page reads
everything through `GET /api/v1/organizer/team-access/` (workspaces).

The emailed link is `<FRONTEND_URL>/invitations/accept#token=…`: the token travels in the URL
fragment, which browsers never send to servers.

## Operator command (until Internal Administration, P12.6)

`python manage.py organizations <action>`: `list`, `create` (`--verified`), `verify`, `suspend`,
`reinstate`, `invite` (`--email`, `--role`, `--expires-days 1–30`), `revoke-invitation`,
`remove-member` (`--suspend`), `grant-owner <organization-id> --email` (an organization the role
mapping left without an owner, D-062). The token is never printed by the command itself.

## Events, permissions, audit

- **Events published** (`events.py`, scope: the organization concerned): `organization.status_changed`,
  `invitation.created`, `invitation.revoked`, `invitation.accepted`, `membership.granted`,
  `membership.status_changed`, `membership.role_changed`. Consumer: `activity.feed`.
- **Permissions:** `invitation.manage` (invite, withdraw), `membership.manage` (change role, end access).
- **Audit:** `organization.created` / `verified` / `suspended` / `reinstated`, `membership.granted` /
  `status_changed` / `role_changed`, `invitation.created` / `revoked` / `accepted` / `accept_refused`.

## Tests

| File | Covers |
|---|---|
| `tests/test_contexts.py` | Context resolution rules |
| `tests/test_identity_api.py` | Sign-in resolution, switching, revocation on the next request |
| `tests/test_invitations.py` | Issue, preview, accept, expiry, mismatch, concurrency |
| `tests/test_commands.py` | The operator command |
| `tests/test_migrations.py` | Upgrade from the pre-P2 schema |
| `tests/test_team.py` | Team & Access: the screen, invite (email, retries, refusals), withdraw, role change, removal, versions |

## Known gaps

- Doc 08's 11 roles are in (D-058, D-062; several roles per member). Team & Access still invites with
  one role and follows D-053 for the rest of step 2: no access requests or reviews, no
  competition or event scope, no temporary grants; roles that manage access are given only by
  operators. Invitations still last 7 days (D-026); D-058 sets 72 hours.
- Organizations have no `version` column yet: added with the first API that edits them (D-046).
