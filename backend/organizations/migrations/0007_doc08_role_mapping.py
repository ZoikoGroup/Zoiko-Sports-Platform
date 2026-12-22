"""Every membership moves from the 7 seed roles to Doc 08's roles (P12.3, D-058, D-062).

- Each membership, whatever its status, gets the new roles of D-062's mapping as
  MembershipRole rows; its primary role (`Membership.role`) is the first of them, and its
  version goes up so an edit based on an older read answers 409.
- In each organization, the earliest active organization access manager also becomes its
  owner (org_owner), so the organization keeps one. An organization without an access
  manager gets no owner here; an operator names one (`manage.py organizations grant-owner`).
- A role outside the mapping (a legacy role such as "coach") is kept as the member's only role.
- Pending invitations move to the primary new role; used and withdrawn ones keep their history.

Reversing is best effort, for development databases: each membership gets back one seed
role derived from its roles.
"""

from django.db import migrations

# D-062. The first role is the primary role.
MAPPING = {
    "organization_access_manager": ["access_admin"],
    "competition_director": ["comp_manager", "schedule_reviewer", "event_lead", "readiness_reviewer"],
    "organizer_coordinator": ["comp_manager"],
    "officials_coordinator": ["event_participant"],
    "venue_manager": ["venue_lead", "readiness_reviewer"],
    "venue_staff": ["venue_contributor"],
    "club_coordinator": ["team_coordinator"],
}
OWNER = "org_owner"
ACCESS_MANAGER = "organization_access_manager"

# Reverse: the seed role for a set of new roles, else for the organization's kind.
REVERSE = {
    "org_owner": "organization_access_manager",
    "access_admin": "organization_access_manager",
    "event_participant": "officials_coordinator",
    "venue_lead": "venue_manager",
    "venue_contributor": "venue_staff",
    "team_coordinator": "club_coordinator",
}
REVERSE_BY_KIND = {"organizer": "organizer_coordinator", "venue": "venue_staff", "club": "club_coordinator"}
NEW_CODES = {*REVERSE, "org_viewer", "comp_manager", "schedule_reviewer", "event_lead", "readiness_reviewer"}


def forward(apps, schema_editor):
    Membership = apps.get_model("organizations", "Membership")
    MembershipRole = apps.get_model("organizations", "MembershipRole")
    Invitation = apps.get_model("organizations", "Invitation")

    owners: dict[int, int] = {}  # organization pk -> membership pk of its first access manager
    managers = Membership.objects.filter(role_id=ACCESS_MANAGER, status="active").order_by("created_at", "pk")
    for membership in managers:
        owners.setdefault(membership.organization_id, membership.pk)

    rows = []
    for membership in Membership.objects.order_by("pk"):
        roles = list(MAPPING.get(membership.role_id, [membership.role_id]))
        if owners.get(membership.organization_id) == membership.pk:
            roles.append(OWNER)
        rows += [MembershipRole(membership_id=membership.pk, role_id=code) for code in roles]
        if roles[0] != membership.role_id:
            membership.role_id = roles[0]
            membership.version += 1
            membership.save(update_fields=["role", "version"])
    MembershipRole.objects.bulk_create(rows)

    for invitation in Invitation.objects.filter(status="pending", role_id__in=MAPPING):
        invitation.role_id = MAPPING[invitation.role_id][0]
        invitation.save(update_fields=["role"])


def _seed_role(roles: set[str], kind: str) -> str:
    if "comp_manager" in roles:
        return "competition_director" if "schedule_reviewer" in roles else "organizer_coordinator"
    if "venue_lead" in roles:
        return "venue_manager"
    for code in ("access_admin", "org_owner", "event_participant", "venue_contributor", "team_coordinator"):
        if code in roles:
            return REVERSE[code]
    return REVERSE_BY_KIND[kind]


def backward(apps, schema_editor):
    Membership = apps.get_model("organizations", "Membership")
    MembershipRole = apps.get_model("organizations", "MembershipRole")
    Invitation = apps.get_model("organizations", "Invitation")

    for membership in Membership.objects.select_related("organization"):
        roles = set(MembershipRole.objects.filter(membership_id=membership.pk).values_list("role_id", flat=True))
        roles.add(membership.role_id)
        if not roles & NEW_CODES:
            continue
        membership.role_id = _seed_role(roles, membership.organization.kind)
        membership.version += 1
        membership.save(update_fields=["role", "version"])
    MembershipRole.objects.all().delete()

    for invitation in Invitation.objects.filter(role_id__in=NEW_CODES).select_related("organization"):
        invitation.role_id = _seed_role({invitation.role_id}, invitation.organization.kind)
        invitation.save(update_fields=["role"])


class Migration(migrations.Migration):
    dependencies = [("organizations", "0006_membership_roles")]

    operations = [migrations.RunPython(forward, backward)]
