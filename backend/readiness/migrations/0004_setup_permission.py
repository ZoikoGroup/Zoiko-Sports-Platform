"""The organizer sets up an event venue's readiness checklist (P12.12, D-049).

Permissions are data (D-039): the organizer's leads, who already see and review
readiness, may also give an upcoming event's venue its checklist.
"""

import uuid

from django.db import migrations

CODE = "readiness.setup"
DESCRIPTION = "Set up the readiness checklist of an upcoming event's venue."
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
    dependencies = [("readiness", "0003_review_permission")]

    operations = [migrations.RunPython(grant, revoke)]
