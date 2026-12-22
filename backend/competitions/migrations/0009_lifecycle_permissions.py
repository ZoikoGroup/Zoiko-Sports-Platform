"""Lifecycle permissions in the role catalogue (P5.3).

Permissions are data (D-039). competition.manage_status moves a competition (activate, complete,
cancel, archive); event.manage_status schedules a Draft event or cancels one before it starts;
event.run is the event lead's (start, complete, abandon, correct the actual times, D-057). They go
to the organizer's leads, like the other competition permissions, until the D-062 role catalogue
maps event.run to EVENT_LEAD.
"""

import uuid

from django.db import migrations

PERMISSIONS = {
    "competition.manage_status": "Activate, complete, cancel and archive the organization's competitions.",
    "event.manage_status": "Schedule a Draft event or cancel an event before it starts.",
    "event.run": "Record an event's actual start and end, abandon it, or correct its times (event lead).",
}

GRANTS = {
    "competition_director": list(PERMISSIONS),
    "organizer_coordinator": list(PERMISSIONS),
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
        ("competitions", "0008_lifecycle"),
        ("access", "0003_integrity_rules"),
    ]

    operations = [migrations.RunPython(grant, revoke)]
