"""Loads the first versions of the reference datasets (P5.1, D-055).

Runs reference.importer with this migration's historical models, so every environment has the
sports, countries, M49 regions and US subdivisions after `migrate`. Later dataset versions ship
with their own data migration calling the same importer.
"""

from django.db import migrations


def load(apps, schema_editor):
    from reference.importer import Tables, import_all

    import_all(
        Tables(
            sport=apps.get_model("reference", "Sport"),
            region=apps.get_model("reference", "Region"),
            country=apps.get_model("reference", "Country"),
            subdivision=apps.get_model("reference", "Subdivision"),
            reference_import=apps.get_model("reference", "ReferenceImport"),
        )
    )


class Migration(migrations.Migration):
    dependencies = [("reference", "0001_initial")]

    # Rows are never deleted (retired codes keep old records readable); reversing leaves them for
    # 0001's reversal to drop with the tables.
    operations = [migrations.RunPython(load, migrations.RunPython.noop)]
