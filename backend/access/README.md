# access

**Purpose:** the role and permission catalogue (stored as data) and the policy engine that
answers "may this actor do this to that?" for every module.
**Built in:** P3 ([roadmap](../docs/roadmap/P03-permissions-audit.md)). **Owner:** Developer A.

## Models

| Model | Notes |
|---|---|
| `Permission` | One action code, `<resource>.<verb>` (e.g. `activity.view`) |
| `Role` | `code` (what memberships store), `name`, `organization_kinds` (empty = any kind), `is_assignable` (false for legacy roles kept from before the catalogue) |
| `RolePermission` | Which permissions a role grants |
| `ParticipationProfile` | The capacity an organization takes part in another's event with (club, venue, officials); used from P5 |
| `SharedField` | A field of another organization's record a profile may see; nothing is shared unless listed |

Doc 08's 11 roles (D-058) come from migration `0004_doc08_roles`: `org_owner`, `access_admin`,
`org_viewer` and `event_participant` (any kind); `comp_manager`, `schedule_reviewer`, `event_lead`
(organizer); `readiness_reviewer` (organizer, venue); `venue_lead`, `venue_contributor` (venue);
`team_coordinator` (club). `0005_retire_seed_roles` keeps the 7 seed roles of D-039 as
`is_assignable = False` with no permissions; `organizations/migrations/0007_doc08_role_mapping.py`
moves members to the new roles (D-062). A member may hold several roles; their permissions are the
union. Who may give which role (owners, access administrators, privileged roles needing a second
owner) is `organizations/policies.py` (D-058, P12.3). Permission migrations from here on grant to the new codes. Earlier phases add their permissions in their own data migrations:
`readiness.view` and `readiness.request_update` (competition director, organizer coordinator) come
from `readiness/migrations/0002_permissions.py` (P12.1, D-047); `readiness.review` from
`readiness/migrations/0003_review_permission.py` (P12.10); `readiness.setup` (competition director,
organizer coordinator) from `readiness/migrations/0004_setup_permission.py` (P12.12, D-049);
`readiness.venue_view` and `readiness.submit` (venue manager, venue staff) from
`readiness/migrations/0005_venue_permissions.py` (P12.11, D-050). The P5.3 lifecycle permissions
come from `competitions/migrations/0009_lifecycle_permissions.py`; `0006_lifecycle_permissions`
gives `competition.manage_status` and `event.manage_status` to `comp_manager` and `event.run` to
`event_lead` (D-057), and takes them from the retired seed roles.

## Public interface (other modules may use)

| Function | Kind | What it does |
|---|---|---|
| `selectors.can(context, permission, resource=None)` | read | The policy decision (membership → participation → role → profile) |
| `selectors.is_visible(context, resource)` | read | Owner or participant: may it know the record exists? |
| `selectors.visible_fields(context, type, resource, fields)` | read | Field-level visibility (owner: all; participant: shared fields only) |
| `selectors.scope_to_context(queryset, context, owner_field=…)` | read | Rows the context may see; every list, count, search and export starts here |
| `selectors.permissions_for(context)`, `permissions_for_roles(codes)`, `role_permissions(code)` | read | Permission codes of the context's roles, of several roles (their union) or of one role (memoised per request, one query for all uncached roles) |
| `selectors.assignable_role(code, kind)`, `assignable_roles(kind)`, `role_names(codes)` | read | The catalogue |
| `selectors.roles_granting(permission)` | read | Role codes that grant a permission (notifications: whose role covers the work) |
| `services.register_participation_gate(gate)` | write | P5 plugs event participation into the engine here |
| `services.grant_permission(role, permission)`, `revoke_permission(…)` | write | Catalogue changes (audited) |

Views don't call the engine directly: they use `platform_core.authorization`
(`RequirePermission("activity.view")`, `allowed_actions()`, `deny(visible=…)`), which
`access.apps` plugs this engine into. Without it, everything is denied.

## Endpoints

None of its own. Its rules protect every other module's endpoints.

## Events, permissions, audit

- **Events:** none.
- **Audit:** `access.permission_granted`, `access.permission_revoked`.

## Operator command

`python manage.py access roles` lists the catalogue; `access grant <role> <permission>` and
`access revoke <role> <permission>` change it (audited; applies on members' next request).

## Tests

| File | Covers |
|---|---|
| `tests/test_policy.py` | Decision order, legacy roles, participation gates, field visibility, scoping, 404/403, memo, catalogue rules, operator command |
| `tests/test_permission_matrix.py` | Every role × every API endpoint on the golden event (fails if an endpoint is missing); Club C sees nothing else |
| `tests/golden.py` | The golden-event fixture used by several modules' tests |

## Known gaps

- The role-to-permission matrix awaits Security and Product sign-off (D-058); grants cover the whole
  organization until scoped and temporary grants (P12.17).
- No participation gate is registered until P5 (event participation), so other organizations'
  records are invisible by design.
