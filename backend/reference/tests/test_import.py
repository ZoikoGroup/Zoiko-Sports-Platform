"""P5.1: the reference datasets load completely, record their versions and never lose a code (D-055)."""

import json
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.apps import apps
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from reference import importer, selectors
from reference.models import Country, ReferenceImport, Region, Sport, Status, Subdivision

NOW = datetime(2027, 1, 5, 12, 0, tzinfo=UTC)
DOC14_KEYS = [
    "BASKETBALL",
    "SOCCER",
    "AM_FOOTBALL",
    "BASEBALL",
    "SOFTBALL",
    "ICE_HOCKEY",
    "FIELD_HOCKEY",
    "VOLLEYBALL",
    "TENNIS",
    "CRICKET",
    "RUGBY_UNION",
    "RUGBY_LEAGUE",
    "LACROSSE",
    "GOLF",
    "ATHLETICS",
    "SWIMMING",
    "NETBALL",
    "HANDBALL",
    "BADMINTON",
    "TABLE_TENNIS",
    "PICKLEBALL",
    "FUTSAL",
    "CYCLING",
    "WRESTLING",
]


class LoadedDataTests(TestCase):
    """What the data migration loaded (reference 0002)."""

    def test_exactly_doc_14s_24_sports_with_the_pilot_sports_enabled(self):
        self.assertEqual(sorted(Sport.objects.values_list("key", flat=True)), sorted(DOC14_KEYS))
        self.assertEqual(
            sorted(Sport.objects.filter(enabled=True).values_list("key", flat=True)), ["BASKETBALL", "SOCCER"]
        )
        self.assertEqual(Sport.objects.get(pk="ATHLETICS").label, "Track and field")
        self.assertEqual(Sport.objects.get(pk="SOCCER").aliases, ["Association football"])
        self.assertEqual(Sport.objects.get(pk="TENNIS").participant_model, "individual")

    def test_every_iso_country_with_its_m49_place(self):
        self.assertEqual(Country.objects.count(), 249)
        us = Country.objects.get(pk="US")
        self.assertEqual((us.alpha3, us.numeric, us.region_id, us.sub_region_id), ("USA", "840", "019", "021"))
        self.assertTrue(us.enabled)
        self.assertEqual(list(Country.objects.filter(enabled=True).values_list("code", flat=True)), ["US"])
        # Leading zeros are kept in M49 codes.
        self.assertEqual((Country.objects.get(pk="AU").numeric, Country.objects.get(pk="AU").region_id), ("036", "009"))
        self.assertEqual(Region.objects.get(pk="019").name, "Americas")
        self.assertEqual(Region.objects.get(pk="419").parent_id, "019")
        # M49 gives Antarctica no region and does not list Taiwan: neither gets a guessed one.
        for code in ("AQ", "TW"):
            country = Country.objects.get(pk=code)
            self.assertEqual((country.region_id, country.operating_region), (None, ""))

    def test_the_operating_region_follows_m49(self):
        expected = {
            "US": "north_america",
            "CA": "north_america",
            "MX": "north_america",
            "CU": "north_america",
            "AR": "south_america",
            "ES": "europe",
            "NG": "africa",
            "JP": "asia",
            "IN": "asia",
            "AU": "oceania",
        }
        actual = dict(Country.objects.filter(pk__in=expected).values_list("code", "operating_region"))
        self.assertEqual(actual, expected)
        self.assertEqual(Country.objects.exclude(operating_region="").count(), 247)

    def test_us_subdivisions_include_california(self):
        self.assertEqual(Subdivision.objects.filter(country_id="US").count(), 57)
        california = Subdivision.objects.get(pk="US-CA")
        self.assertEqual((california.name, california.category), ("California", "state"))
        self.assertEqual(Subdivision.objects.filter(category="outlying_area").count(), 6)

    def test_each_dataset_records_its_version_and_checksum(self):
        for dataset, version, rows in [
            ("sports", "doc14-v1.0", 24),
            ("countries", "2026-12-19", 249),
            ("subdivisions-us", "2026-12-19", 57),
        ]:
            with self.subTest(dataset=dataset):
                record = ReferenceImport.objects.get(dataset=dataset)
                _, checksum = importer.read(dataset)
                self.assertEqual((record.version, record.checksum, record.record_count), (version, checksum, rows))

    def test_time_zones_come_from_iana(self):
        us = selectors.time_zones_for("us")
        self.assertIn("America/Los_Angeles", us)
        self.assertEqual(us[0], "America/New_York")
        self.assertIn("Antarctica/Casey", selectors.time_zones_for("AQ"))
        self.assertEqual(selectors.time_zones_for("ZZ"), [])
        names = [name for name, _ in selectors.time_zones()]
        self.assertIn("UTC", names)
        self.assertNotIn("US/Eastern", names)
        self.assertRegex(selectors.time_zone_version(), r"^20\d\d[a-z]$")


class ImportTests(TestCase):
    def tables(self) -> importer.Tables:
        return importer.current_tables()

    def test_importing_the_same_files_again_changes_nothing(self):
        results = importer.import_all(self.tables(), now=NOW)
        self.assertTrue(all(result.skipped for result in results))
        self.assertEqual(ReferenceImport.objects.count(), 3)

    def test_a_code_dropped_from_a_new_version_is_retired_not_deleted(self):
        data, _ = importer.read("sports")
        data["version"] = "doc14-v1.1"
        data["sports"] = [row for row in data["sports"] if row["key"] != "WRESTLING"]
        with self.data_files(sports=data):
            results = importer.import_all(self.tables(), now=NOW)
        sports = next(result for result in results if result.dataset == "sports")
        self.assertEqual((sports.added, sports.changed, sports.retired), (0, 24 - 1, 1))
        wrestling = Sport.objects.get(pk="WRESTLING")
        self.assertEqual((wrestling.status, wrestling.retired_at, wrestling.enabled), (Status.RETIRED, NOW, False))
        self.assertIsNone(selectors.active_sport("wrestling"))
        self.assertEqual(selectors.sport("wrestling"), wrestling)  # still resolves for old records
        self.assertEqual(selectors.sports().count(), 23)
        self.assertEqual(selectors.sports(include_retired=True).count(), 24)
        self.assertEqual(ReferenceImport.objects.filter(dataset="sports").count(), 2)
        self.assertEqual(selectors.sports_version(), "doc14-v1.1")

    def test_a_dry_run_reports_and_rolls_back(self):
        data, _ = importer.read("sports")
        data["sports"][0]["label"] = "Hoops"
        with self.data_files(sports=data):
            results = importer.import_all(self.tables(), dry_run=True, now=NOW)
        self.assertEqual(next(r for r in results if r.dataset == "sports").changed, 1)
        self.assertEqual(Sport.objects.get(pk="BASKETBALL").label, "Basketball")
        self.assertEqual(ReferenceImport.objects.count(), 3)

    def test_a_bad_file_stops_the_import_before_anything_is_written(self):
        sports, _ = importer.read("sports")
        countries, _ = importer.read("countries")
        cases = {
            "lower-case key": {"sports": {**sports, "sports": [{**sports["sports"][0], "key": "basketball"}]}},
            "unknown enabled sport": {"sports": {**sports, "enabled": ["QUIDDITCH"]}},
            "unknown region": {
                "countries": {**countries, "countries": [{**countries["countries"][0], "region": "999"}]}
            },
            "unknown market": {"countries": {**countries, "enabled_for_live_creation": ["ZZ"]}},
        }
        for case, files in cases.items():
            with self.subTest(case=case), self.data_files(**files), self.assertRaises(importer.ReferenceDataError):
                importer.import_all(self.tables(), now=NOW)
        self.assertEqual(Sport.objects.get(pk="BASKETBALL").status, Status.ACTIVE)
        self.assertEqual(ReferenceImport.objects.count(), 3)

    def test_the_command_reports_status_and_imports(self):
        out = StringIO()
        call_command("reference", "status", stdout=out)
        self.assertIn("sports doc14-v1.0: 24 rows", out.getvalue())
        self.assertIn("Enabled sports: BASKETBALL, SOCCER. Enabled markets: US.", out.getvalue())
        out = StringIO()
        call_command("reference", "import", "--dry-run", stdout=out)
        self.assertIn("sports doc14-v1.0: unchanged", out.getvalue())
        bad, _ = importer.read("sports")
        with self.data_files(sports={**bad, "enabled": ["QUIDDITCH"]}), self.assertRaises(CommandError):
            call_command("reference", "import", stdout=StringIO())

    def test_the_migration_and_the_command_use_the_same_tables(self):
        self.assertIs(apps.get_model("reference", "Sport"), self.tables().sport)

    # --- helpers -------------------------------------------------------------------------

    def data_files(self, **overrides: dict):
        """Point the importer at a copy of the data files with some datasets replaced."""
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for dataset, name in importer.FILES.items():
            content = overrides.get(dataset.replace("-", "_")) or importer.read(dataset)[0]
            Path(folder.name, name).write_text(json.dumps(content), encoding="utf-8")
        return patch.object(importer, "DATA_DIR", Path(folder.name))
