"""P5.8: competition details and filters, the organizer's events by local date, and venue choices.

On the golden event. Each organization sees only its own competitions and events (404, never
403, for another's); a date is the event's own calendar day, not the UTC one.
"""

from datetime import date, datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

from django.test import TestCase

from access.tests.golden import Golden, build_golden
from competitions import services
from competitions.models import Competition, Event
from organizations.models import Organization
from organizations.services import create_organization, suspend_organization

LA = "America/Los_Angeles"
TOKYO = "Asia/Tokyo"


def local(text: str, zone: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=ZoneInfo(zone))


class DirectoryTestCase(TestCase):
    golden: Golden
    riverside: Organization
    northfield: Organization
    cup: Competition
    league: Competition
    opening: Event
    final: Event
    tokyo: Event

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
        cls.league = services.create_competition(
            organization=cls.riverside,
            name="Harbour League",
            sport="ice_hockey",
            country="US",
            time_zone="America/Los_Angeles",
        )

        def schedule(competition, name, starts_at, zone, country="US", city="Sacramento"):
            return services.schedule_event(
                competition=competition,
                name=name,
                venue=cls.northfield,
                city=city,
                country=country,
                time_zone=zone,
                starts_at=starts_at,
            )

        # 19:00 on 6 March in Los Angeles is 03:00 on 7 March in UTC.
        cls.opening = schedule(cls.cup, "Opening Round", local("2027-03-06T19:00", LA), LA)
        cls.final = schedule(cls.cup, "Final", local("2027-04-10T18:00", LA), LA)
        # 08:00 on 7 March in Tokyo is 23:00 on 6 March in UTC.
        cls.tokyo = schedule(cls.league, "Tokyo Showcase", local("2027-03-07T08:00", TOKYO), TOKYO, "JP", "Tokyo")

    def get(self, actor: str, url: str, params: dict | None = None):
        return self.golden.client(actor).get(url, params or {})


class CompetitionDirectoryTests(DirectoryTestCase):
    URL = "/api/v1/competitions/"

    def names(self, params: dict | None = None) -> list[str]:
        response = self.get("director", self.URL, params)
        self.assertEqual(response.status_code, 200, response.content)
        return [c["name"] for c in response.json()["results"]]

    def test_each_competition_carries_its_event_count_and_span(self):
        rows = {c["name"]: c for c in self.get("coordinator", self.URL).json()["results"]}
        cup = rows["Riverside Cup"]
        self.assertEqual(cup["event_count"], 2)
        self.assertEqual(
            (cup["first_event_at"], cup["last_event_at"]), ("2027-03-07T03:00:00Z", "2027-04-11T01:00:00Z")
        )

    def test_filters_by_name_sport_status_and_region(self):
        self.assertEqual(self.names({"q": "harbour"}), ["Harbour League"])
        self.assertEqual(self.names({"sport": "soccer"}), ["Riverside Cup"])
        self.assertEqual(self.names({"region": "asia"}), ["Harbour League"])
        Competition.objects.filter(pk=self.league.pk).update(
            status=Competition.Status.COMPLETED,
            start_date=date(2027, 3, 1),
            end_date=date(2027, 4, 30),
        )
        self.assertEqual(self.names({"status": "completed"}), ["Harbour League"])

    def test_a_competition_without_events_has_no_span(self):
        response = self.golden.client("director").post(
            self.URL,
            {"name": "Winter Classic", "sport": "tennis", "country": "US", "time_zone": "America/New_York"},
            format="json",
            headers={"Idempotency-Key": str(uuid4())},
        )
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual((body["event_count"], body["first_event_at"], body["last_event_at"]), (0, None, None))

    def test_unknown_or_invalid_filters_are_refused(self):
        for params in ({"colour": "red"}, {"status": "paused"}, {"region": "mars"}):
            with self.subTest(params=params):
                response = self.get("director", self.URL, params)
                self.assertEqual(response.status_code, 400, response.content)
                self.assertEqual(response.json()["error"]["code"], "validation_error")


class CompetitionDetailTests(DirectoryTestCase):
    def url(self, competition_id) -> str:
        return f"/api/v1/competitions/{competition_id}/"

    def test_a_director_reads_one_of_their_competitions(self):
        response = self.get("director", self.url(self.cup.public_id))
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual((response.json()["name"], response.json()["event_count"]), ("Riverside Cup", 2))

    def test_another_organizations_competition_is_not_found(self):
        """P5.8 / FSD T04: 404, never 403, for a competition the organization does not own."""
        other = create_organization(name="Elsewhere League", kind="organizer", verified=True)
        theirs = services.create_competition(
            organization=other, name="Elsewhere Cup", sport="SOCCER", country="US", time_zone="America/Los_Angeles"
        )
        for competition_id in (theirs.public_id, uuid4()):
            with self.subTest(competition_id=competition_id):
                self.assertEqual(self.get("director", self.url(competition_id)).status_code, 404)


class EventsByDateTests(DirectoryTestCase):
    URL = "/api/v1/events/"

    def names(self, params: dict, actor: str = "director") -> list[str]:
        response = self.get(actor, self.URL, params)
        self.assertEqual(response.status_code, 200, response.content)
        return [e["name"] for e in response.json()["results"]]

    def test_a_date_is_the_events_own_calendar_day(self):
        """6 March holds the Los Angeles evening (7 March in UTC), not the Tokyo morning of 7 March."""
        self.assertEqual(self.names({"from": "2027-03-06", "to": "2027-03-06"}), ["Opening Round"])
        self.assertEqual(self.names({"from": "2027-03-07", "to": "2027-03-07"}), ["Tokyo Showcase"])

    def test_a_range_spans_competitions_soonest_first(self):
        response = self.get("coordinator", self.URL, {"from": "2027-03-01", "to": "2027-04-30"})
        self.assertEqual(response.status_code, 200, response.content)
        rows = response.json()["results"]
        self.assertEqual([e["name"] for e in rows], ["Tokyo Showcase", "Opening Round", "Final"])
        self.assertEqual((rows[1]["competition"], rows[1]["venue"]), ("Riverside Cup", "Northfield Arena"))

    def test_filters_by_competition_region_and_status(self):
        march_april = {"from": "2027-03-01", "to": "2027-04-30"}
        self.assertEqual(self.names({**march_april, "competition": str(self.league.public_id)}), ["Tokyo Showcase"])
        self.assertEqual(self.names({**march_april, "region": "north_america"}), ["Opening Round", "Final"])
        Event.objects.filter(pk=self.final.pk).update(status=Event.Status.CANCELED)
        self.assertEqual(self.names({**march_april, "status": "canceled"}), ["Final"])

    def test_other_organizations_events_never_appear(self):
        other = create_organization(name="Elsewhere League", kind="organizer", verified=True)
        theirs = services.create_competition(
            organization=other, name="Elsewhere Cup", sport="SOCCER", country="US", time_zone="America/Los_Angeles"
        )
        services.schedule_event(
            competition=theirs,
            name="Elsewhere Opener",
            venue=self.northfield,
            city="Sacramento",
            country="US",
            time_zone=LA,
            starts_at=local("2027-03-06T12:00", LA),
        )
        self.assertNotIn("Elsewhere Opener", self.names({"from": "2027-03-06", "to": "2027-03-06"}))

    def test_the_range_is_required_ordered_and_bounded(self):
        cases = {
            "missing": ({"to": "2027-03-06"}, "from"),
            "backwards": ({"from": "2027-03-07", "to": "2027-03-06"}, "to"),
            "too long": ({"from": "2027-01-01", "to": "2027-04-30"}, "to"),
            "not a date": ({"from": "next week", "to": "2027-03-06"}, "from"),
        }
        for label, (params, field) in cases.items():
            with self.subTest(label):
                response = self.get("director", self.URL, params)
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn(field, response.json()["error"]["fields"])
        self.assertEqual(self.get("director", self.URL, {"from": "2027-01-01", "to": "2027-04-02"}).status_code, 200)


class VenueOptionsTests(DirectoryTestCase):
    URL = "/api/v1/events/venue-options/"

    def test_lists_active_venue_organizations_by_name(self):
        create_organization(name="Bayside Dome", kind="venue", jurisdiction="AU-NSW", verified=True)
        create_organization(name="Pending Park", kind="venue", verified=False)
        suspended = create_organization(name="Closed Court", kind="venue", verified=True)
        suspend_organization(suspended)
        response = self.get("director", self.URL)
        self.assertEqual(response.status_code, 200, response.content)
        rows = response.json()["results"]
        self.assertEqual([v["name"] for v in rows], ["Bayside Dome", "Northfield Arena"])
        self.assertEqual([v["country"] for v in rows], ["AU", "US"])
        self.assertEqual(rows[1]["id"], str(self.northfield.public_id))

    def test_searches_by_name(self):
        create_organization(name="Bayside Dome", kind="venue", verified=True)
        response = self.get("coordinator", self.URL, {"q": "north"})
        self.assertEqual([v["name"] for v in response.json()["results"]], ["Northfield Arena"])

    def test_only_roles_that_schedule_events_may_list_venues(self):
        for actor in ("officials", "venue_staff", "club_a"):
            with self.subTest(actor=actor):
                self.assertEqual(self.get(actor, self.URL).status_code, 403)
