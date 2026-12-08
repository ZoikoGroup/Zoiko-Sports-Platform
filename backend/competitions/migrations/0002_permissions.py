"""Competition permissions in the role catalogue (P5.6).

Permissions are data (D-039): each phase adds its own in a data migration. The
organizer's leads list and create competitions; the final role catalogue is C03.
"""

import uuid

from django.db import migrations

PERMISSIONS = {
    "competition.view": "List the organization's competitions.",
    "competition.create": "Create a competition for the organization.",
    "event.create": "Schedule an event of one of the organization's competitions at a venue.",
}

GRANTS = {
    "competition_director": ["competition.view", "competition.create", "event.create"],
    "organizer_coordinator": ["competition.view", "competition.create", "event.create"],
}


def grant(apps, schema_editor):
    Permission = apps.get_model("access", "Permission")
    Role = apps.get_model("access", "Role")
    RolePermission = apps.get_model("access", "RolePermission")
    permissions = {}
    for code, description in PERMISSIONS.items():
        permissions[code], _ = Permission.objects.get_or_create(
            code=code, defaults={"description": description, "public_id": uuid.uuid4()}
        )
    for role_code, codes in GRANTS.items():
        role = Role.objects.filter(code=role_code).first()
        if role is None:  # a catalogue that no longer has this role
            continue
        for code in codes:
            RolePermission.objects.get_or_create(role=role, permission=permissions[code])


def revoke(apps, schema_editor):
    apps.get_model("access", "Permission").objects.filter(code__in=PERMISSIONS).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("competitions", "0001_initial"),
        ("access", "0003_integrity_rules"),
    ]

    operations = [migrations.RunPython(grant, revoke)]
