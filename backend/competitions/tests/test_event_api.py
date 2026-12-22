"""P5.6 (first slice): schedule and list a competition's events over HTTP, on the golden event.

The competition must belong to the acting organization (404 otherwise); the venue must be an
active venue organization; the start needs its UTC offset; a finished competition takes no events.
"""

from uuid import uuid4

from django.test import TestCase

from access.tests.golden import Golden, build_golden
from audit.models import AuditEntry
from competitions import services
from competitions.models import Competition, Event
from organizations.models import Organization
from organizations.services import create_organization
from outbox.models import OutboxEvent


def url(competition: Competition | str) -> str:
    competition_id = competition if isinstance(competition, str) else competition.public_id
    return f"/api/v1/competitions/{competition_id}/events/"


class EventApiTests(TestCase):
    golden: Golden
    riverside: Organization
    northfield: Organization
    cup: Competition

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()
        cls.riverside = cls.golden.organizations["riverside"]
        cls.northfield = cls.golden.organizations["northfield"]
        cls.cup = services.create_competition(
            organization=cls.riverside,
            name="Riverside Cup",
            sport="SOCCER",
            country="US",
            time_zone="America/Los_Angeles",
        )

    def body(self, **changes) -> dict:
        return {
            "name": "Riverside Cup: Opening Round",
            "venue_id": str(self.northfield.public_id),
            "city": "Sacramento",
            "country": "US",
            "time_zone": "America/Los_Angeles",
            "starts_at": "2027-03-06T19:00:00-08:00",
            **changes,
        }

    def post(self, actor: str, competition, body: dict, key: str | None = None):
        headers = {"Idempotency-Key": key or str(uuid4())}
        return self.golden.client(actor).post(url(competition), body, format="json", headers=headers)

    def test_a_director_schedules_an_event_at_a_venue(self):
        """P5.6: 201; stored in UTC with its zone; audited; publishes event.scheduled."""
        response = self.post("director", self.cup, self.body())
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body["competition_id"], str(self.cup.public_id))
        self.assertEqual((body["venue_id"], body["venue"]), (str(self.northfield.public_id), "Northfield Arena"))
        self.assertEqual(body["starts_at"], "2027-03-07T03:00:00Z")
        self.assertEqual((body["time_zone"], body["status"]), ("America/Los_Angeles", "scheduled"))
        self.assertTrue(AuditEntry.objects.filter(action="event.scheduled", target_id=body["id"]).exists())
        self.assertTrue(OutboxEvent.objects.filter(type="event.scheduled", aggregate_id=body["id"]).exists())

    def test_a_retry_with_the_same_key_schedules_one_event(self):
        key = str(uuid4())
        first = self.post("coordinator", self.cup, self.body(), key)
        second = self.post("coordinator", self.cup, self.body(), key)
        self.assertEqual(first.json()["id"], second.json()["id"])
        self.assertEqual(Event.objects.filter(competition=self.cup).count(), 1)

    def test_another_organizations_competition_is_not_found(self):
        """P5.6 / FSD T04: 404, never 403, for a competition the organization does not own."""
        other = create_organization(name="Elsewhere League", kind="organizer", verified=True)
        theirs = services.create_competition(
            organization=other, name="Elsewhere Cup", sport="SOCCER", country="US", time_zone="America/Los_Angeles"
        )
        self.assertEqual(self.post("director", theirs, self.body()).status_code, 404)
        self.assertEqual(self.golden.client("director").get(url(theirs)).status_code, 404)
        self.assertEqual(self.post("director", str(uuid4()), self.body()).status_code, 404)
        self.assertFalse(Event.objects.filter(competition=theirs).exists())

    def test_the_venue_must_be_an_active_venue_organization(self):
        club = self.golden.organizations["club_a"]
        for venue_id in (str(club.public_id), str(uuid4())):
            with self.subTest(venue_id=venue_id):
                response = self.post("director", self.cup, self.body(venue_id=venue_id))
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn("venue", str(response.json()["error"]["fields"]))

    def test_invalid_time_and_place_are_refused_field_by_field(self):
        cases = {
            "starts_at": {"starts_at": "2027-03-06T19:00:00"},
            "time_zone": {"time_zone": "PST"},
            "country": {"country": "usa"},
        }
        for field, change in cases.items():
            with self.subTest(field=field):
                response = self.post("director", self.cup, self.body(**change))
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn(field, response.json()["error"]["fields"])
        self.assertFalse(Event.objects.filter(competition=self.cup).exists())

    def test_a_completed_or_cancelled_competition_takes_no_new_events(self):
        """Doc 14 §02: nothing new under a finished or cancelled parent."""
        Competition.objects.filter(pk=self.cup.pk).update(status=Competition.Status.CANCELED)
        response = self.post("director", self.cup, self.body())
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "competition_closed")

    def test_roles_without_the_permission_are_refused(self):
        for actor in ("officials", "venue_staff", "club_c"):
            with self.subTest(actor=actor):
                response = self.post(actor, self.cup, self.body())
                self.assertEqual(response.status_code, 403, response.content)
        self.assertFalse(Event.objects.filter(competition=self.cup).exists())

    def test_the_list_shows_the_competitions_events_soonest_first(self):
        later = self.post("director", self.cup, self.body(name="Final", starts_at="2027-04-01T19:00:00Z"))
        sooner = self.post("director", self.cup, self.body(name="Round 1", starts_at="2027-03-01T19:00:00Z"))
        response = self.golden.client("coordinator").get(url(self.cup))
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual([e["id"] for e in response.json()["results"]], [sooner.json()["id"], later.json()["id"]])
