"""Retire the 7 seed roles of D-039 once every member holds Doc 08's roles (P12.3, D-058).

They stay in the catalogue for history (audit entries, used invitations name them), are no
longer offered, and grant nothing. Reversing restores them as they were before.
"""

from django.db import migrations

VIEW = ["activity.view", "membership.view", "organization.view"]
READINESS = ["readiness.request_update", "readiness.review", "readiness.setup", "readiness.view"]
COMPETITIONS = ["competition.create", "competition.view", "event.create"]
VENUE = ["readiness.submit", "readiness.venue_view"]

# The seed roles' permissions just before this migration (for reversing).
SEED_ROLES = {
    "competition_director": [*VIEW, "audit.view", *COMPETITIONS, *READINESS],
    "organizer_coordinator": [*VIEW, *COMPETITIONS, *READINESS],
    "officials_coordinator": ["activity.view", "organization.view"],
    "venue_manager": [*VIEW, "audit.view", *VENUE],
    "venue_staff": ["activity.view", "organization.view", *VENUE],
    "club_coordinator": [*VIEW, "audit.view"],
    "organization_access_manager": [*VIEW, "audit.view", "invitation.manage", "membership.manage"],
}


def retire(apps, schema_editor):
    Role = apps.get_model("access", "Role")
    RolePermission = apps.get_model("access", "RolePermission")
    Role.objects.filter(code__in=SEED_ROLES).update(is_assignable=False)
    RolePermission.objects.filter(role__code__in=SEED_ROLES).delete()


def restore(apps, schema_editor):
    Permission = apps.get_model("access", "Permission")
    Role = apps.get_model("access", "Role")
    RolePermission = apps.get_model("access", "RolePermission")
    for role in Role.objects.filter(code__in=SEED_ROLES):
        role.is_assignable = True
        role.save(update_fields=["is_assignable"])
        for permission in Permission.objects.filter(code__in=SEED_ROLES[role.code]):
            RolePermission.objects.get_or_create(role=role, permission=permission)


class Migration(migrations.Migration):
    dependencies = [
        ("access", "0004_doc08_roles"),
        ("organizations", "0007_doc08_role_mapping"),
    ]

    operations = [migrations.RunPython(retire, restore)]
