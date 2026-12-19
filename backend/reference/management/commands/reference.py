"""Inspect and load the reference data (sports, countries, M49 regions, subdivisions; P5.1).

python manage.py reference status              each dataset's version, checksum and row counts
python manage.py reference import --dry-run    what loading reference/data/ would change (rolled back)
python manage.py reference import              load it; a file already imported is skipped

New dataset versions normally ship with a data migration that runs the same import, so every
environment gets them on `migrate`; the command is for checking and for an operator's re-run.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from reference import importer
from reference.models import Country, Dataset, ReferenceImport, Sport, Status, Subdivision


class Command(BaseCommand):
    help = "Show the reference datasets, or import reference/data/."

    def add_arguments(self, parser: CommandParser) -> None:
        commands = parser.add_subparsers(dest="action", required=True)
        commands.add_parser("status", help="Each dataset's latest import and the table counts.")
        command = commands.add_parser("import", help="Load reference/data/ into the tables.")
        command.add_argument("--dry-run", action="store_true", help="Report the changes, then roll them back.")

    def handle(self, *args: Any, **options: Any) -> None:
        if options["action"] == "status":
            self._status()
            return
        try:
            results = importer.import_all(importer.current_tables(), dry_run=options["dry_run"])
        except importer.ReferenceDataError as exc:
            raise CommandError(str(exc)) from exc
        prefix = "Would import" if options["dry_run"] else "Imported"
        for result in results:
            if result.skipped:
                self.stdout.write(f"{result.dataset} {result.version}: unchanged ({result.checksum[:12]}).")
            else:
                self.stdout.write(
                    f"{prefix} {result.dataset} {result.version} ({result.checksum[:12]}): {result.records} rows, "
                    f"{result.added} added, {result.changed} changed, {result.retired} retired."
                )

    def _status(self) -> None:
        for dataset in Dataset.values:
            latest = ReferenceImport.objects.filter(dataset=dataset).order_by("-imported_at", "-id").first()
            if latest is None:
                self.stdout.write(f"{dataset}: never imported.")
                continue
            self.stdout.write(
                f"{dataset} {latest.version}: {latest.record_count} rows, sha256 {latest.checksum}, "
                f"imported {latest.imported_at:%Y-%m-%d %H:%M} UTC."
            )
        for label, model in (("sports", Sport), ("countries", Country), ("subdivisions", Subdivision)):
            active = model.objects.filter(status=Status.ACTIVE).count()
            retired = model.objects.filter(status=Status.RETIRED).count()
            self.stdout.write(f"{label}: {active} active, {retired} retired.")
        enabled_sports = ", ".join(Sport.objects.filter(enabled=True).order_by("key").values_list("key", flat=True))
        markets = ", ".join(Country.objects.filter(enabled=True).order_by("code").values_list("code", flat=True))
        self.stdout.write(f"Enabled sports: {enabled_sports or 'none'}. Enabled markets: {markets or 'none'}.")
