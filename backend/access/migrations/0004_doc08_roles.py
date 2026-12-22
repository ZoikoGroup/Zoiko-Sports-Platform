"""Doc 08's 11 customer roles (P12.3, D-058, D-062).

The codes are lower-case (the catalogue's code rule, D-046); Doc 08's names are their
upper-case aliases: org_owner is ORG_OWNER. A member may hold several roles and gets the
union of their permissions (organizations migration 0006).

The permissions are the ones that exist so far. Later work packages add their own
(fixture.*, event lifecycle commands …) in their own data migrations. The role-to-permission
matrix is signed by Security and Product before release (D-058).

The 7 seed roles of D-039 stay until organizations migration 0007 has moved every member;
access migration 0005 then retires them.
"""

import uuid

from django.db import migrations

VIEW = ["organization.view", "membership.view", "activity.view"]
ACCESS = ["audit.view", "membership.manage", "invitation.manage"]
ANY_KIND: list[str] = []

# code: (name, description, organization kinds (empty = any), permissions)
ROLES = {
    "org_owner": (
        "Organization owner",
        "Doc 08 ORG_OWNER. Owns the organization: grants and removes its roles; there is always at least one.",
        ANY_KIND,
        [*VIEW, *ACCESS],
    ),
    "access_admin": (
        "Access administrator",
        "Doc 08 ACCESS_ADMIN. Invites people and gives the roles its owner lets it delegate.",
        ANY_KIND,
        [*VIEW, *ACCESS],
    ),
    "org_viewer": (
        "Organization viewer",
        "Doc 08 ORG_VIEWER. Sees the organization, its members and its activity; changes nothing.",
        ANY_KIND,
        VIEW,
    ),
    "comp_manager": (
        "Competition manager",
        "Doc 08 COMP_MANAGER. Creates and runs competitions and events, sets up and follows venue readiness.",
        ["organizer"],
        [
            *VIEW,
            "competition.view",
            "competition.create",
            "event.create",
            "readiness.view",
            "readiness.setup",
            "readiness.request_update",
        ],
    ),
    "schedule_reviewer": (
        "Schedule reviewer",
        "Doc 08 SCHEDULE_REVIEWER. Approves schedules and fixture changes (fixtures from P6).",
        ["organizer"],
        [*VIEW, "competition.view"],
    ),
    "event_lead": (
        "Event lead",
        "Doc 08 EVENT_LEAD. Leads an event on the day: records its actual start and end (from P5.3).",
        ["organizer"],
        [*VIEW, "audit.view", "competition.view", "readiness.view"],
    ),
    "readiness_reviewer": (
        "Readiness reviewer",
        "Doc 08 READINESS_REVIEWER. Accepts readiness evidence or sends it back with a reason.",
        ["organizer", "venue"],
        ["readiness.view", "readiness.review"],
    ),
    "venue_lead": (
        "Venue lead",
        "Doc 08 VENUE_LEAD. Leads the venue's operations and readiness.",
        ["venue"],
        [*VIEW, "audit.view", "readiness.venue_view", "readiness.submit"],
    ),
    "venue_contributor": (
        "Venue contributor",
        "Doc 08 VENUE_CONTRIBUTOR. Works at the venue and submits readiness evidence.",
        ["venue"],
        ["organization.view", "activity.view", "readiness.venue_view", "readiness.submit"],
    ),
    "team_coordinator": (
        "Team coordinator",
        "Doc 08 TEAM_COORDINATOR. Leads the club's teams and their participation in events.",
        ["club"],
        [*VIEW, "audit.view"],
    ),
    "event_participant": (
        "Event participant",
        "Doc 08 EVENT_PARTICIPANT. Takes part in an event (officials and other participants).",
        ANY_KIND,
        ["organization.view", "activity.view"],
    ),
}


def seed(apps, schema_editor):
    Permission = apps.get_model("access", "Permission")
    Role = apps.get_model("access", "Role")
    RolePermission = apps.get_model("access", "RolePermission")
    for code, (name, description, kinds, granted) in ROLES.items():
        role, _ = Role.objects.update_or_create(
            code=code,
            defaults={"name": name, "description": description, "organization_kinds": kinds, "is_assignable": True},
            create_defaults={
                "name": name,
                "description": description,
                "organization_kinds": kinds,
                "is_assignable": True,
                "public_id": uuid.uuid4(),
            },
        )
        for permission_code in granted:
            permission = Permission.objects.get(code=permission_code)
            RolePermission.objects.get_or_create(role=role, permission=permission)


def unseed(apps, schema_editor):
    apps.get_model("access", "RolePermission").objects.filter(role__code__in=ROLES).delete()
    apps.get_model("access", "Role").objects.filter(code__in=ROLES).delete()


class Migration(migrations.Migration):
    # The permissions granted here are created by these modules' own migrations.
    dependencies = [
        ("access", "0003_integrity_rules"),
        ("competitions", "0002_permissions"),
        ("readiness", "0005_venue_permissions"),
    ]

    operations = [migrations.RunPython(seed, unseed)]
