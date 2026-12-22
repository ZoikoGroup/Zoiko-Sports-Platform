"""P5.2: venue records and reference teams over HTTP, on the golden event (D-055 1.4, D-062).

An organizer keeps records of venues and teams that are not on the platform yet. They belong to
the acting organization (never the body), are listed only to it, and a venue record can host an
event; another organization's record cannot.
"""

from uuid import uuid4

from django.test import TestCase

from access.tests.golden import Golden, build_golden
from audit.models import AuditEntry
from competitions import services
from competitions.models import Competition, Event, Team, VenueRecord
from organizations.models import Organization
from organizations.services import create_organization

RECORDS = "/api/v1/venue-records/"
TEAMS = "/api/v1/team-records/"
FIELD = {"name": "Mission Park Field", "city": "San Francisco", "country": "US", "time_zone": "America/Los_Angeles"}


class VenueRecordApiTests(TestCase):
    golden: Golden
    riverside: Organization
    cup: Competition

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()
        cls.riverside = cls.golden.organizations["riverside"]
        cls.cup = services.create_competition(
            organization=cls.riverside,
            name="Riverside Cup",
            sport="SOCCER",
            country="US",
            time_zone="America/Los_Angeles",
        )

    def post(self, actor: str, url: str, body: dict, key: str | None = None):
        headers = {"Idempotency-Key": key or str(uuid4())}
        return self.golden.client(actor).post(url, body, format="json", headers=headers)

    def test_a_director_adds_a_venue_record_for_their_organizer(self):
        """D-055 1.4: 201; owned by the acting organization, not the body; unlinked; audited."""
        other = create_organization(name="Elsewhere League", kind="organizer", verified=True)
        body = {**FIELD, "name": "  Mission Park Field ", "subdivision": "us-ca", "organization": str(other.public_id)}
        response = self.post("director", RECORDS, body)
        self.assertEqual(response.status_code, 201, response.content)
        record = response.json()
        self.assertEqual(
            (record["name"], record["city"], record["country"], record["subdivision"], record["time_zone"]),
            ("Mission Park Field", "San Francisco", "US", "US-CA", "America/Los_Angeles"),
        )
        self.assertEqual((record["linked_organization_id"], record["linked_at"]), (None, None))
        self.assertEqual(VenueRecord.objects.get(public_id=record["id"]).organization, self.riverside)
        self.assertTrue(AuditEntry.objects.filter(action="venue_record.created", target_id=record["id"]).exists())

    def test_a_retry_with_the_same_key_adds_one_record(self):
        key = str(uuid4())
        first = self.post("coordinator", RECORDS, FIELD, key)
        second = self.post("coordinator", RECORDS, FIELD, key)
        self.assertEqual(first.json()["id"], second.json()["id"])
        self.assertEqual(VenueRecord.objects.count(), 1)

    def test_invalid_input_is_refused_field_by_field(self):
        cases = {
            "name": {"name": "   "},
            "country": {"country": "ZZ"},
            "subdivision": {"subdivision": "GB-ENG"},
            "time_zone": {"time_zone": "PST"},
        }
        for field, change in cases.items():
            with self.subTest(field=field):
                response = self.post("director", RECORDS, {**FIELD, **change})
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn(field, response.json()["error"]["fields"])
        self.assertFalse(VenueRecord.objects.exists())

    def test_roles_without_event_create_are_refused(self):
        for actor in ("officials", "access_manager", "venue_staff", "club_c"):
            with self.subTest(actor=actor):
                response = self.post(actor, RECORDS, FIELD)
                self.assertEqual(response.status_code, 403, response.content)
        self.assertFalse(VenueRecord.objects.exists())

    def test_the_list_shows_only_the_organizations_own_records_by_name(self):
        """FSD T04: another organizer's records never appear; q searches the name."""
        services.create_venue_record(
            organization=self.riverside, name="Zeta Park", city="SF", country="US", time_zone="America/Los_Angeles"
        )
        services.create_venue_record(
            organization=self.riverside, name="Alpha Field", city="SF", country="US", time_zone="America/Los_Angeles"
        )
        other = create_organization(name="Elsewhere League", kind="organizer", verified=True)
        services.create_venue_record(
            organization=other, name="Elsewhere Field", city="SF", country="US", time_zone="America/Los_Angeles"
        )
        response = self.golden.client("director").get(RECORDS)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual([r["name"] for r in response.json()["results"]], ["Alpha Field", "Zeta Park"])
        searched = self.golden.client("director").get(RECORDS, {"q": "zeta"})
        self.assertEqual([r["name"] for r in searched.json()["results"]], ["Zeta Park"])
        self.assertEqual(self.golden.client("club_c").get(RECORDS).status_code, 403)

    def test_an_event_is_scheduled_at_a_venue_record(self):
        """D-055 1.4: venue_record_id instead of venue_id; the event names the record's venue."""
        record = services.create_venue_record(organization=self.riverside, **FIELD)
        body = {
            "name": "Riverside Cup: Opening Round",
            "venue_record_id": str(record.public_id),
            "city": "San Francisco",
            "country": "US",
            "time_zone": "America/Los_Angeles",
            "starts_at": "2027-03-06T19:00:00-08:00",
        }
        url = f"/api/v1/competitions/{self.cup.public_id}/events/"
        response = self.post("director", url, body)
        self.assertEqual(response.status_code, 201, response.content)
        event = response.json()
        self.assertEqual(
            (event["venue_id"], event["venue_record_id"], event["venue"]),
            (None, str(record.public_id), "Mission Park Field"),
        )
        self.assertEqual((event["actual_start_at"], event["actual_end_at"]), (None, None))

        both = self.post("director", url, {**body, "venue_id": str(self.golden.organizations["northfield"].public_id)})
        neither = self.post("director", url, {k: v for k, v in body.items() if k != "venue_record_id"})
        for response in (both, neither):
            self.assertEqual(response.status_code, 400, response.content)
            self.assertIn("venue_id", response.json()["error"]["fields"])

        other = create_organization(name="Elsewhere League", kind="organizer", verified=True)
        theirs = services.create_venue_record(organization=other, **FIELD)
        for record_id in (str(theirs.public_id), str(uuid4())):
            with self.subTest(record_id=record_id):
                refused = self.post("director", url, {**body, "venue_record_id": record_id})
                self.assertEqual(refused.status_code, 400, refused.content)
                self.assertIn("venue_record_id", refused.json()["error"]["fields"])
        self.assertEqual(Event.objects.count(), 1)


class TeamRecordApiTests(TestCase):
    golden: Golden

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()

    def post(self, actor: str, body: dict, key: str | None = None):
        headers = {"Idempotency-Key": key or str(uuid4())}
        return self.golden.client(actor).post(TEAMS, body, format="json", headers=headers)

    def test_a_director_adds_a_reference_team(self):
        """D-062: an organizer's team is a reference team, unlinked, owned by the acting organization."""
        response = self.post("director", {"name": " Harbour City FC U18 ", "sport": "soccer"})
        self.assertEqual(response.status_code, 201, response.content)
        team = response.json()
        self.assertEqual(
            (team["name"], team["sport"], team["kind"], team["linked_organization_id"]),
            ("Harbour City FC U18", "SOCCER", "reference", None),
        )
        self.assertEqual(Team.objects.get(public_id=team["id"]).organization, self.golden.organizations["riverside"])
        self.assertTrue(AuditEntry.objects.filter(action="team.created", target_id=team["id"]).exists())

    def test_a_retry_with_the_same_key_adds_one_team(self):
        key = str(uuid4())
        first = self.post("coordinator", {"name": "Bay Rovers", "sport": "SOCCER"}, key)
        second = self.post("coordinator", {"name": "Bay Rovers", "sport": "SOCCER"}, key)
        self.assertEqual(first.json()["id"], second.json()["id"])
        self.assertEqual(Team.objects.count(), 1)

    def test_invalid_input_and_roles_without_the_permission_are_refused(self):
        for field, body in {
            "name": {"name": " ", "sport": "SOCCER"},
            "sport": {"name": "X", "sport": "QUIDDITCH"},
        }.items():
            with self.subTest(field=field):
                response = self.post("director", body)
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn(field, response.json()["error"]["fields"])
        for actor in ("officials", "access_manager", "venue_staff", "club_c"):
            with self.subTest(actor=actor):
                self.assertEqual(self.post(actor, {"name": "Y", "sport": "SOCCER"}).status_code, 403)
        self.assertFalse(Team.objects.exists())

    def test_the_list_shows_only_the_organizations_own_teams(self):
        riverside = self.golden.organizations["riverside"]
        services.create_team(organization=riverside, name="Bay Rovers", sport="SOCCER")
        services.create_team(organization=riverside, name="Aces XI", sport="CRICKET")
        other = create_organization(name="Elsewhere League", kind="organizer", verified=True)
        services.create_team(organization=other, name="Elsewhere United", sport="SOCCER")
        response = self.golden.client("director").get(TEAMS)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual([t["name"] for t in response.json()["results"]], ["Aces XI", "Bay Rovers"])
        by_sport = self.golden.client("director").get(TEAMS, {"sport": "soccer"})
        self.assertEqual([t["name"] for t in by_sport.json()["results"]], ["Bay Rovers"])
        self.assertEqual(self.golden.client("club_c").get(TEAMS).status_code, 403)
