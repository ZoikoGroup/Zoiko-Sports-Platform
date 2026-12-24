# organizations

**Purpose:** organizations, memberships and invitations, and the rule for which workspace
contexts a person may act in right now.
**Built in:** P2 ([roadmap](../docs/roadmap/P02-identity.md)); Team & Access in P12.16 ([roadmap](../docs/roadmap/P12-remaining-modules.md), D-053); delegation, access requests and ownership in P12.3 (D-058). **Owner:** Developer A.

## Models

| Model | Notes |
|---|---|
| `Organization` | Kind organizer / venue / club; status pending → active → suspended; `verified_at`. New organizations start pending (D-025) |
| `Membership` | User × organization with a primary `role` from the access catalogue (stored by its code), status active / suspended / revoked, optional validity window, `version` (raised by every change; Team & Access edits state it, D-046) |
| `MembershipRole` | Every role a membership holds, primary included (D-058); permissions are their union. One row per membership and role |
| Database rules | Allowed kinds and statuses; an active organization is verified; a validity window ends after it starts; invitation emails are lower case; accepted or revoked invitations record when (D-046) |
| `Invitation` | Organization, email, optional `name` (how the inviter named the person), primary role, `token_hash` (SHA-256; the token itself is never stored), status pending / accepted / revoked, `expires_at` (72 hours by default, `INVITATION_TTL_HOURS`). At most one pending invitation per organization and email |
| `InvitationRole` | Every role an invitation gives, primary included (backfilled from `Invitation.role`) |
| `AccessRequest` | A decision waiting for approval (D-058): kind role change / invitation / access request / ownership transfer; status awaiting nominee / pending / approved / declined / canceled (an open one past `expires_at`, 72 hours, reads as expired); requester, member concerned or invited address, `base_version`, reason, decider and note. Database rules: one open request per member and kind, one open invitation request per address |
| `AccessRequestRole` | The roles a request names, primary first |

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
| `services.invite_member`, `withdraw_invitation`, `resend_invitation`, `change_member_role`, `remove_member` | write | Team & Access self-service by the delegation rules of D-058; a privileged grant from an owner returns an `AccessRequest` instead |
| `services.request_access`, `start_ownership_transfer`, `accept_ownership`, `approve_request`, `decline_request`, `cancel_request` | write | Access requests and ownership transfer (D-058); `approve_request(operator=True)` is Zoiko's decision when there is no second owner (D-062) |
| `services.grantor_of`, `grantable_roles`, `may_manage`, `is_privileged`, `may_decide` | read | What a member may give or decide (rules in `policies.py`) |
| `selectors.open_requests(organization, viewer)` | read | Open, unexpired requests, oldest first, with what the viewer may do |
| `selectors.team(organization, viewer)` | read | Members (active or suspended) by name, then open invitations, as `TeamEntry` rows |

A context exists only while the account is active, the membership is active and inside its
validity window, and the organization is active. The Individual workspace needs an individual
profile (D-024).

## Endpoints

| Endpoint | Purpose |
|---|---|
| `POST /api/v1/invitations/preview/` | Anonymous preview: organization, role, masked email, state |
| `POST /api/v1/invitations/accept/` | Signed-in user accepts; the new context becomes active |
| `POST /api/v1/invitations/` | Invite someone to the acting organization (`invitation.manage`, Idempotency-Key): `{email, role or roles, name?, message?}`; `message` goes into the email only. 201 with the team row, or 202 with an access request (privileged role) |
| `POST /api/v1/invitations/{id}/revoke/` | Withdraw a pending invitation (`invitation.manage`); 204, 404 for anything else |
| `POST /api/v1/invitations/{id}/resend/` | A new link with the same roles and a full 72 hours; the earlier link stops working (`invitation.manage`); 201 |
| `PATCH /api/v1/memberships/{id}/` | Change a member's roles (`membership.manage`): `{role, version}` or `{roles: [...], version}`; the first is the primary. 200, or 202 with an access request |
| `POST /api/v1/memberships/{id}/remove/` | End a member's access (`membership.manage`): `{version}`; status becomes revoked |
| `POST /api/v1/memberships/{id}/transfer-ownership/` | An owner nominates a member (`membership.manage`, step-up); 201 with the request |
| `POST /api/v1/access-requests/` | A member asks for roles: `{roles, reason?}`; 201 |
| `POST /api/v1/access-requests/{id}/approve/`, `decline/`, `cancel/`, `accept/` | Decide (`{note?}`), withdraw your own, or accept as the ownership nominee; any member of the acting organization, the service decides who may |

Delegation (D-058, `policies.py`): an owner gives any offered role but `org_owner`; an access
administrator gives only `org_viewer`, `comp_manager`, `venue_contributor`, `team_coordinator`,
`event_participant` and changes only members whose roles all lie within them. A privileged role
(`access_admin`, `schedule_reviewer`, `readiness_reviewer`, `venue_lead`, `event_lead`) given by an
owner needs the password within 5 minutes (`POST /api/v1/me/step-up/`) and becomes a request a
second owner approves; ownership moves only by transfer. Refusals: a role you can't give (400 on
`roles`), your own membership (403 `own_access`), a member beyond your reach (403
`protected_member`), no recent password (403 `step_up_required`), the last owner (409 `last_owner`),
an active member's address (409 `already_member`), an open request already (409 `request_pending`),
a stale `version` (409 `version_conflict`). Requests: never decided by the requester or the member
concerned (403 `not_approver`); a closed or lapsed one answers 409 `request_closed` /
`request_expired`; one whose member changed since is canceled on approval with the reason in
`decision_note`. On acceptance an invitation's inviter, if a member, must still be allowed to give
its roles. The page reads everything through `GET /api/v1/organizer/team-access/` (workspaces).

The emailed link is `<FRONTEND_URL>/invitations/accept#token=…`: the token travels in the URL
fragment, which browsers never send to servers.

## Operator command (until Internal Administration, P12.6)

`python manage.py organizations <action>`: `list`, `create` (`--verified`), `verify`, `suspend`,
`reinstate`, `invite` (`--email`, `--role`, `--expires-hours 1–720`), `revoke-invitation`,
`remove-member` (`--suspend`), `grant-owner <organization-id> --email` (an organization the role
mapping left without an owner, D-062), `list-requests <organization-id>`, `approve-request` /
`decline-request <request-id> [--note]` (Zoiko's decision when no second owner can approve, D-062).
The token is never printed by the command itself.

## Events, permissions, audit

- **Events published** (`events.py`, scope: the organization concerned): `organization.status_changed`,
  `invitation.created`, `invitation.revoked`, `invitation.accepted`, `membership.granted`,
  `membership.status_changed`, `membership.role_changed`, `access_request.created`,
  `access_request.decided`. Consumer: `activity.feed`.
- **Permissions:** `invitation.manage` (invite, withdraw, resend), `membership.manage` (change role,
  end access, transfer ownership); access requests need only membership of the acting organization.
- **Audit:** `organization.created` / `verified` / `suspended` / `reinstated`, `membership.granted` /
  `status_changed` / `role_changed`, `invitation.created` / `revoked` / `accepted` / `accept_refused`,
  `access_request.created` / `nominee_accepted` / `approved` / `declined` / `canceled`; step-up as
  `account.step_up` / `step_up_failed` (accounts).

## Tests

| File | Covers |
|---|---|
| `tests/test_contexts.py` | Context resolution rules |
| `tests/test_identity_api.py` | Sign-in resolution, switching, revocation on the next request |
| `tests/test_invitations.py` | Issue, preview, accept, expiry, mismatch, concurrency |
| `tests/test_commands.py` | The operator command |
| `tests/test_migrations.py` | Upgrade from the pre-P2 schema |
| `tests/test_team.py` | Team & Access: the screen, invite (email, retries, refusals), withdraw, role change, removal, versions |
| `tests/test_delegation.py` | Step-up, privileged grants and the second owner, invitations with several roles and resend, access requests, ownership transfer, owner rules |

## Known gaps

- Grants cover the whole organization: competition, event, venue or team scope and temporary
  grants are deferred to P12.17.
- The Individual workspace is kept by choice (D-024, D-058 update).
- Organizations have no `version` column yet: added with the first API that edits them (D-046).
