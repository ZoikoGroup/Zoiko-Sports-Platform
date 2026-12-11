"""The venue's side of readiness (P12.11, D-050).

Permissions are data (D-039): a venue's manager and staff see their venue's own
readiness (every check, shared or private, and the organizers' update requests) and
submit evidence for its checks.
"""

import uuid

from django.db import migrations

PERMISSIONS = {
    "readiness.venue_view": "See your venue's own readiness checks and the organizers' update requests.",
    "readiness.submit": "Submit evidence for your venue's readiness checks.",
}
ROLES = ["venue_manager", "venue_staff"]


def grant(apps, schema_editor):
    Permission = apps.get_model("access", "Permission")
    Role = apps.get_model("access", "Role")
    RolePermission = apps.get_model("access", "RolePermission")
    for code, description in PERMISSIONS.items():
        permission, _ = Permission.objects.get_or_create(
            code=code, defaults={"description": description, "public_id": uuid.uuid4()}
        )
        for role in Role.objects.filter(code__in=ROLES):
            RolePermission.objects.get_or_create(role=role, permission=permission)


def revoke(apps, schema_editor):
    apps.get_model("access", "Permission").objects.filter(code__in=PERMISSIONS).delete()


class Migration(migrations.Migration):
    dependencies = [("readiness", "0004_setup_permission")]

    operations = [migrations.RunPython(grant, revoke)]
