"""The organizer's review of venue readiness checks (P12.10).

Permissions are data (D-039): the organizer's leads, who already see readiness and
ask venues for updates, may also accept a submitted check or send it back.
"""

import uuid

from django.db import migrations

CODE = "readiness.review"
DESCRIPTION = "Accept a venue's submitted readiness check, or send it back with a reason."
ROLES = ["competition_director", "organizer_coordinator"]


def grant(apps, schema_editor):
    Permission = apps.get_model("access", "Permission")
    Role = apps.get_model("access", "Role")
    RolePermission = apps.get_model("access", "RolePermission")
    permission, _ = Permission.objects.get_or_create(
        code=CODE, defaults={"description": DESCRIPTION, "public_id": uuid.uuid4()}
    )
    for role in Role.objects.filter(code__in=ROLES):
        RolePermission.objects.get_or_create(role=role, permission=permission)


def revoke(apps, schema_editor):
    apps.get_model("access", "Permission").objects.filter(code=CODE).delete()


class Migration(migrations.Migration):
    dependencies = [("readiness", "0002_permissions")]

    operations = [migrations.RunPython(grant, revoke)]
