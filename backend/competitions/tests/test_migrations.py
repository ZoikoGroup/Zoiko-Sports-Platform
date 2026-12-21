"""P5.1, D-046: upgrading existing competitions and events onto the reference data (0003, 0004)."""

from datetime import UTC, date, datetime

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

BEFORE = [("competitions", "0002_permissions"), ("reference", "0002_load_reference_data")]
VALUES = [("competitions", "0003_reference_values"), ("reference", "0002_load_reference_data")]


class UpgradeTestCase(TransactionTestCase):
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


class ReferenceUpgradeTests(UpgradeTestCase):
    def old_rows(self, apps, *, sports, events=()):
        Organization = apps.get_model("organizations", "Organization")
        Competition = apps.get_model("competitions", "Competition")
        Event = apps.get_model("competitions", "Event")
        organizer = Organization.objects.create(name="Upgrade League", kind="organizer", jurisdiction="US-CA")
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
        organizer = Organization.objects.create(name="Reverse League", kind="organizer", jurisdiction="US")
        Competition.objects.create(
            organization=organizer,
            name="Reverse Cup",
            sport_id="ICE_HOCKEY",
            country_id="US",
            time_zone="America/Los_Angeles",
        )
        apps = self.migrate(BEFORE)
        self.assertEqual(apps.get_model("competitions", "Competition").objects.get().sport, "ice_hockey")


P51 = [("competitions", "0004_reference_keys"), ("reference", "0002_load_reference_data")]
P52_VALUES = [("competitions", "0006_competition_values"), ("reference", "0002_load_reference_data")]


class CompetitionModelUpgradeTests(UpgradeTestCase):
    """P5.2, D-046, D-055: existing competitions and events move to the decided model (0005-0007)."""

    def organizer(self, apps, jurisdiction="US-CA"):
        Organization = apps.get_model("organizations", "Organization")
        return Organization.objects.create(
            name=f"League {jurisdiction or 'none'}", kind="organizer", jurisdiction=jurisdiction
        )

    def competition(self, apps, organizer, name, status, events=()):
        Organization = apps.get_model("organizations", "Organization")
        Competition = apps.get_model("competitions", "Competition")
        Event = apps.get_model("competitions", "Event")
        venue, _ = Organization.objects.get_or_create(name="Upgrade Ground", kind="venue")
        competition = Competition.objects.create(organization=organizer, name=name, sport_id="SOCCER", status=status)
        for n, (country, region, zone, starts_at, event_status) in enumerate(events):
            Event.objects.create(
                competition=competition,
                name=f"{name} {n}",
                venue=venue,
                city="Somewhere",
                country_id=country,
                region=region,
                time_zone=zone,
                starts_at=starts_at,
                status=event_status,
            )
        return competition

    def test_states_country_zone_and_dates_are_mapped(self):
        apps = self.migrate(P51)
        riverside = self.organizer(apps)
        self.competition(apps, riverside, "Planned Cup", "planned")
        self.competition(
            apps,
            riverside,
            "Active Cup",
            "active",
            events=[
                ("GB", "europe", "Europe/London", datetime(2027, 3, 6, 20, 0, tzinfo=UTC), "cancelled"),
                ("US", "north_america", "America/Los_Angeles", datetime(2027, 3, 10, 3, 0, tzinfo=UTC), "scheduled"),
            ],
        )
        self.competition(apps, riverside, "Empty Cup", "active")
        self.competition(apps, riverside, "Called Off Cup", "cancelled")
        abroad = self.organizer(apps, jurisdiction="")
        self.competition(
            apps,
            abroad,
            "Abroad Cup",
            "completed",
            events=[("GB", "europe", "Europe/London", datetime(2027, 3, 6, 23, 30, tzinfo=UTC), "completed")],
        )

        apps = self.migrate(self.latest())
        Competition = apps.get_model("competitions", "Competition")
        rows = {
            c.name: (c.status, c.country_id, c.subdivision_id, c.time_zone, c.start_date, c.end_date)
            for c in Competition.objects.all()
        }
        self.assertEqual(
            rows,
            {
                # No event in the US: the country's first IANA zone.
                "Planned Cup": ("draft", "US", "US-CA", "America/New_York", None, None),
                # The zone of its first US event; its dates are its events' local days in that zone.
                "Active Cup": ("active", "US", "US-CA", "America/Los_Angeles", date(2027, 3, 6), date(2027, 3, 9)),
                # Active needs dates; without events it has none, so it becomes a draft.
                "Empty Cup": ("draft", "US", "US-CA", "America/New_York", None, None),
                "Called Off Cup": ("canceled", "US", "US-CA", "America/New_York", None, None),
                # No registered country: its first event's country and zone.
                "Abroad Cup": ("completed", "GB", None, "Europe/London", date(2027, 3, 6), date(2027, 3, 6)),
            },
        )
        Event = apps.get_model("competitions", "Event")
        self.assertEqual(sorted(Event.objects.values_list("status", flat=True)), ["canceled", "completed", "scheduled"])

    def test_rows_that_cannot_be_mapped_stop_the_upgrade(self):
        apps = self.migrate(P51)
        riverside = self.organizer(apps)
        done = self.competition(apps, riverside, "Done Cup", "completed")
        long = self.competition(apps, riverside, "L" * 121, "planned")
        nowhere = self.competition(apps, self.organizer(apps, jurisdiction=""), "Nowhere Cup", "planned")
        with self.assertRaises(RuntimeError) as raised:
            self.migrate(P52_VALUES)
        message = str(raised.exception)
        self.assertIn(f"competition {done.public_id}: completed, but it has no events", message)
        self.assertIn(f"competition {long.public_id}: name longer than 120 characters", message)
        self.assertIn(f"competition {nowhere.public_id}: no country", message)
        # The operator's fix; then the upgrade runs.
        apps.get_model("competitions", "Competition").objects.all().delete()
        self.migrate(self.latest())

    def test_the_upgrade_can_be_reversed_unless_an_event_is_at_a_venue_record(self):
        apps = self.migrate(self.latest())
        Competition = apps.get_model("competitions", "Competition")
        Event = apps.get_model("competitions", "Event")
        VenueRecord = apps.get_model("competitions", "VenueRecord")
        riverside = self.organizer(apps)
        base = {"organization": riverside, "sport_id": "SOCCER", "country_id": "US", "time_zone": "America/Los_Angeles"}
        draft = Competition.objects.create(name="Draft Cup", status="draft", **base)
        Competition.objects.create(name="Off Cup", status="canceled", **base)
        Competition.objects.create(
            name="Old Cup",
            status="archived",
            archived_from="completed",
            **{**base, "start_date": date(2026, 1, 1), "end_date": date(2026, 1, 2)},
        )
        record = VenueRecord.objects.create(
            organization=riverside, name="Field", city="SF", country_id="US", time_zone="America/Los_Angeles"
        )
        at_record = Event.objects.create(
            competition=draft,
            name="At a record",
            venue_record=record,
            city="SF",
            country_id="US",
            region="north_america",
            time_zone="America/Los_Angeles",
            starts_at=datetime(2027, 3, 6, tzinfo=UTC),
            status="canceled",
        )
        with self.assertRaisesMessage(RuntimeError, str(at_record.public_id)):
            self.migrate([("competitions", "0005_competition_model")])
        # The later migrations were reversed before 0006 stopped; fix the row with the tables as they are now.
        apps = self.migrate([("competitions", "0007_competition_rules")])
        apps.get_model("competitions", "Event").objects.filter(pk=at_record.pk).delete()
        apps = self.migrate(P51)
        states = dict(apps.get_model("competitions", "Competition").objects.values_list("name", "status"))
        self.assertEqual(states, {"Draft Cup": "planned", "Off Cup": "cancelled", "Old Cup": "completed"})
        # A completed competition without events cannot go forward again: the cleanup's upgrade would stop.
        apps.get_model("competitions", "Competition").objects.all().delete()
