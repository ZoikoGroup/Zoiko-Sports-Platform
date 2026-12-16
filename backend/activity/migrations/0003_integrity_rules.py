"""Database-level integrity rules for the activity feed (D-046; schema audit of 2026-12-15).

Before the CHECK constraints are added, existing rows are brought into line:
- a target with only its type or only its identifier is cleared (the entry keeps its
  line and simply has no target; the application always wrote both or neither);
- a kind that is not an event type name cannot be fixed automatically: the migration
  stops and names the entries.
"""

from django.db import migrations, models
from django.db.models import Q

KIND_FORMAT = r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$"


def bring_rows_into_line(apps, schema_editor):
    ActivityEntry = apps.get_model("activity", "ActivityEntry")
    ActivityEntry.objects.filter(Q(target_type="") ^ Q(target_id="")).update(target_type="", target_id="")
    bad_kinds = list(ActivityEntry.objects.exclude(kind__regex=KIND_FORMAT).values_list("public_id", flat=True))
    if bad_kinds:
        raise RuntimeError(
            "These activity entries have a kind that is not an event type name; fix or remove them first: "
            + ", ".join(str(public_id) for public_id in bad_kinds)
        )


class Migration(migrations.Migration):

    dependencies = [
        ("activity", "0002_activity_org_target"),
    ]

    operations = [
        migrations.RunPython(bring_rows_into_line, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="activityentry",
            constraint=models.CheckConstraint(condition=Q(kind__regex=KIND_FORMAT), name="activity_kind_format"),
        ),
        migrations.AddConstraint(
            model_name="activityentry",
            constraint=models.CheckConstraint(
                condition=Q(target_type="", target_id="") | (~Q(target_type="") & ~Q(target_id="")),
                name="activity_target_complete",
            ),
        ),
    ]
