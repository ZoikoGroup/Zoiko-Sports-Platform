"""The P5.3 lifecycle permissions on Doc 08's roles (P12.3, D-058, D-057, D-062).

competitions migration 0009 gave competition.manage_status, event.manage_status and event.run to
the seed roles competition_director and organizer_coordinator, which access migration 0005 retires.
Here they move to the Doc 08 catalogue: COMP_MANAGER moves competitions and events through their
statuses; EVENT_LEAD records an event's actual start and end, abandons it or corrects its times
(D-057: "recorded by the assigned EVENT_LEAD"). A former competition director holds both roles
(D-062), so keeps every lifecycle command; a former coordinator (COMP_MANAGER) no longer runs
events on the day. The retired seed roles grant nothing, whichever of 0005 and competitions 0009
ran first.
"""

from django.db import migrations

GRANTS = {
    "comp_manager": ["competition.manage_status", "event.manage_status"],
    "event_lead": ["event.run"],
}
PERMISSIONS = sorted({code for codes in GRANTS.values() for code in codes})
SEED_ROLES = ["competition_director", "organizer_coordinator"]


def grant(apps, schema_editor):
    Permission = apps.get_model("access", "Permission")
    Role = apps.get_model("access", "Role")
    RolePermission = apps.get_model("access", "RolePermission")
    for role_code, codes in GRANTS.items():
        role = Role.objects.get(code=role_code)
        for code in codes:
            RolePermission.objects.get_or_create(role=role, permission=Permission.objects.get(code=code))
    RolePermission.objects.filter(role__code__in=SEED_ROLES, permission__code__in=PERMISSIONS).delete()


def revoke(apps, schema_editor):
    RolePermission = apps.get_model("access", "RolePermission")
    for role_code, codes in GRANTS.items():
        RolePermission.objects.filter(role__code=role_code, permission__code__in=codes).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("access", "0005_retire_seed_roles"),
        ("competitions", "0009_lifecycle_permissions"),
    ]

    operations = [migrations.RunPython(grant, revoke)]
