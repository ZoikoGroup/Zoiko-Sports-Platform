"""P5.1, D-046: upgrading existing competitions and events onto the reference data (0003, 0004)."""

from datetime import UTC, datetime

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

BEFORE = [("competitions", "0002_permissions"), ("reference", "0002_load_reference_data")]
VALUES = [("competitions", "0003_reference_values"), ("reference", "0002_load_reference_data")]


class ReferenceUpgradeTests(TransactionTestCase):
    # Restore the migrated data (role catalogue, reference data) that TransactionTestCase's flush removes.
    serialized_rollback = True

    def setUp(self):
        self.addCleanup(lambda: self.migrate(self.latest()))

    def migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps

    def latest(self):
        return MigrationExecutor(connection).loader.graph.leaf_nodes()

    def old_rows(self, apps, *, sports, events=()):
        Organization = apps.get_model("organizations", "Organization")
        Competition = apps.get_model("competitions", "Competition")
        Event = apps.get_model("competitions", "Event")
        organizer = Organization.objects.create(name="Upgrade League", kind="organizer")
        venue = Organization.objects.create(name="Upgrade Ground", kind="venue")
        competitions = [Competition.objects.create(organization=organizer, name=f"{s} Cup", sport=s) for s in sports]
        for country, region in events:
            Event.objects.create(
                competition=competitions[0],
                name=f"Round {country}",
                venue=venue,
                city="Somewhere",
                country=country,
                region=region,
                time_zone="UTC",
                starts_at=datetime(2027, 3, 6, tzinfo=UTC),
            )
        return competitions

    def test_old_codes_become_keys_and_regions_follow_the_country(self):
        apps = self.migrate(BEFORE)
        self.old_rows(
            apps, sports=["football", "ice_hockey", "cricket"], events=[("IN", "europe"), ("US", "north_america")]
        )

        apps = self.migrate(self.latest())
        Competition = apps.get_model("competitions", "Competition")
        Event = apps.get_model("competitions", "Event")
        self.assertEqual(
            sorted(Competition.objects.values_list("sport_id", flat=True)), ["CRICKET", "ICE_HOCKEY", "SOCCER"]
        )
        self.assertEqual(dict(Event.objects.values_list("country_id", "region")), {"IN": "asia", "US": "north_america"})

    def test_unknown_values_stop_the_upgrade_and_name_the_rows(self):
        apps = self.migrate(BEFORE)
        cups = self.old_rows(apps, sports=["quidditch"], events=[("UK", "europe"), ("AQ", "oceania")])
        with self.assertRaisesMessage(RuntimeError, "sport 'quidditch'") as raised:
            self.migrate(VALUES)
        message = str(raised.exception)
        self.assertIn(str(cups[0].public_id), message)
        self.assertIn("country 'UK' is not an ISO 3166-1 code", message)
        self.assertIn("country 'AQ' has no M49 region", message)
        # The operator's fix; then the upgrade runs.
        apps.get_model("competitions", "Event").objects.all().delete()
        apps.get_model("competitions", "Competition").objects.update(sport="soccer")
        apps = self.migrate(self.latest())
        self.assertEqual(apps.get_model("competitions", "Competition").objects.get().sport_id, "SOCCER")

    def test_the_upgrade_can_be_reversed(self):
        apps = self.migrate(self.latest())
        Competition = apps.get_model("competitions", "Competition")
        Organization = apps.get_model("organizations", "Organization")
        organizer = Organization.objects.create(name="Reverse League", kind="organizer")
        Competition.objects.create(organization=organizer, name="Reverse Cup", sport_id="ICE_HOCKEY")
        apps = self.migrate(BEFORE)
        self.assertEqual(apps.get_model("competitions", "Competition").objects.get().sport, "ice_hockey")
