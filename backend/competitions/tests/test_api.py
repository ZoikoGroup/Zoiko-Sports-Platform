"""P5.6 (first slice): create and list competitions over HTTP, on the golden event.

The organizer comes from the verified workspace context, never from the request body; a
retry with the same Idempotency-Key creates nothing new; each organization sees only its own.
"""

from uuid import uuid4

from django.test import TestCase

from access.tests.golden import Golden, build_golden
from audit.models import AuditEntry
from competitions import services
from competitions.models import Competition
from organizations.services import create_organization
from outbox.models import OutboxEvent

URL = "/api/v1/competitions/"


class CompetitionApiTests(TestCase):
    golden: Golden

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()

    def create(self, actor: str, body: dict, key: str | None = None):
        headers = {"Idempotency-Key": key or str(uuid4())}
        body = {"country": "US", "time_zone": "America/Los_Angeles", **body}
        return self.golden.client(actor).post(URL, body, format="json", headers=headers)

    def test_a_competition_director_creates_a_competition_for_their_organizer(self):
        """P5.6: 201 with the competition; owned by the acting organization; audited and published."""
        response = self.create("director", {"name": "  Riverside Invitational Cup ", "sport": "Soccer"})
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(
            (body["name"], body["sport"], body["status"], body["version"]),
            ("Riverside Invitational Cup", "SOCCER", "draft", 1),
        )
        competition = Competition.objects.get(public_id=body["id"])
        self.assertEqual(competition.organization, self.golden.organizations["riverside"])
        entry = AuditEntry.objects.get(action="competition.created", target_id=body["id"])
        self.assertEqual(entry.actor_id, self.golden.users["director"].public_id)
        self.assertEqual(entry.role, "competition_director")
        event = OutboxEvent.objects.get(type="competition.created", aggregate_id=body["id"])
        self.assertEqual(event.organization_id, self.golden.organizations["riverside"].public_id)

    def test_the_owner_comes_from_the_workspace_not_the_body(self):
        """P5.6: an organization named in the body is ignored."""
        other = create_organization(name="Elsewhere League", kind="organizer", verified=True)
        response = self.create(
            "coordinator", {"name": "Spring Cup", "sport": "soccer", "organization": str(other.public_id)}
        )
        self.assertEqual(response.status_code, 201, response.content)
        competition = Competition.objects.get(public_id=response.json()["id"])
        self.assertEqual(competition.organization, self.golden.organizations["riverside"])

    def test_a_retry_with_the_same_key_creates_nothing_new(self):
        """P5.6 / D-014: a double-submitted create produces exactly one record."""
        key = str(uuid4())
        first = self.create("director", {"name": "Summer Cup", "sport": "SOCCER"}, key)
        second = self.create("director", {"name": "Summer Cup", "sport": "SOCCER"}, key)
        self.assertEqual((first.status_code, second.status_code), (201, 201))
        self.assertEqual(first.json()["id"], second.json()["id"])
        self.assertEqual(second.headers.get("Idempotent-Replayed"), "true")
        self.assertEqual(Competition.objects.filter(name="Summer Cup").count(), 1)
        reused = self.create("director", {"name": "Autumn Cup", "sport": "SOCCER"}, key)
        self.assertEqual(reused.status_code, 422)
        self.assertEqual(reused.json()["error"]["code"], "idempotency_key_reused")

    def test_a_create_needs_an_idempotency_key(self):
        response = self.golden.client("director").post(URL, {"name": "Cup", "sport": "SOCCER"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "idempotency_key_required")
        self.assertFalse(Competition.objects.filter(name="Cup").exists())

    def test_invalid_input_is_refused_field_by_field(self):
        blank = self.create("director", {"name": "   ", "sport": "SOCCER"})
        self.assertEqual(blank.status_code, 400)
        self.assertIn("name", blank.json()["error"]["fields"])
        for code in ("Ice Hockey!", "football", "QUIDDITCH"):
            with self.subTest(sport=code):
                sport = self.create("director", {"name": "Winter Cup", "sport": code})
                self.assertEqual(sport.status_code, 400)
                self.assertIn("sport", sport.json()["error"]["fields"])
        self.assertFalse(Competition.objects.filter(name="Winter Cup").exists())

    def test_the_decided_fields_are_saved_and_returned(self):
        """P5.2 / D-055 1.1: country, subdivision, zone, season, description and dates; a new competition is a draft."""
        response = self.create(
            "director",
            {
                "name": "Bay Area Spring League",
                "sport": "SOCCER",
                "subdivision": "us-ca",
                "season_label": " 2027 Spring ",
                "description": "Eight clubs, two divisions.",
                "start_date": "2027-03-01",
                "end_date": "2027-05-30",
            },
        )
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(
            {
                k: body[k]
                for k in (
                    "country",
                    "subdivision",
                    "time_zone",
                    "season_label",
                    "description",
                    "start_date",
                    "end_date",
                    "status",
                    "archived_from",
                )
            },
            {
                "country": "US",
                "subdivision": "US-CA",
                "time_zone": "America/Los_Angeles",
                "season_label": "2027 Spring",
                "description": "Eight clubs, two divisions.",
                "start_date": "2027-03-01",
                "end_date": "2027-05-30",
                "status": "draft",
                "archived_from": "",
            },
        )

    def test_invalid_place_and_dates_are_refused_field_by_field(self):
        cases = {
            "country": {"country": "ZZ"},
            "subdivision": {"subdivision": "GB-ENG"},
            "time_zone": {"time_zone": "Mars/Olympus"},
            "end_date": {"start_date": "2027-05-30", "end_date": "2027-03-01"},
            "name": {"name": "N" * 121},
        }
        for field, change in cases.items():
            with self.subTest(field=field):
                response = self.create("director", {"name": "Dated Cup", "sport": "SOCCER", **change})
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn(field, response.json()["error"]["fields"])
        missing = self.golden.client("director").post(
            URL, {"name": "Placeless Cup", "sport": "SOCCER"}, format="json", headers={"Idempotency-Key": str(uuid4())}
        )
        self.assertEqual(missing.status_code, 400)
        self.assertEqual(set(missing.json()["error"]["fields"]), {"country", "time_zone"})
        self.assertFalse(Competition.objects.exists())

    def test_roles_without_the_permission_are_refused(self):
        """P5.6 / P3.8: only roles granted competition.create may create; nothing is written."""
        for actor in ("officials", "access_manager", "venue_staff", "club_c"):
            with self.subTest(actor=actor):
                response = self.create(actor, {"name": f"{actor} cup", "sport": "SOCCER"})
                self.assertEqual(response.status_code, 403, response.content)
                self.assertEqual(response.json()["error"]["code"], "permission_denied")
        anonymous = self.golden.client("anonymous").post(URL, {"name": "x", "sport": "SOCCER"}, format="json")
        self.assertEqual(anonymous.json()["error"]["code"], "not_authenticated")
        self.assertEqual(Competition.objects.count(), 0)

    def test_the_list_shows_only_the_organizations_own_competitions_newest_first(self):
        """P5.6 / FSD T04: another organizer's competitions never appear; Club C sees none."""
        riverside = self.golden.organizations["riverside"]
        older = services.create_competition(
            organization=riverside, name="Older Cup", sport="SOCCER", country="US", time_zone="America/Los_Angeles"
        )
        newer = services.create_competition(
            organization=riverside, name="Newer Cup", sport="CRICKET", country="US", time_zone="America/Los_Angeles"
        )
        other = create_organization(name="Elsewhere League", kind="organizer", verified=True)
        services.create_competition(
            organization=other, name="Elsewhere Cup", sport="SOCCER", country="US", time_zone="America/Los_Angeles"
        )

        response = self.golden.client("director").get(URL)
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual([c["id"] for c in body["results"]], [str(newer.public_id), str(older.public_id)])
        self.assertIn("next", body)
        self.assertNotIn("Elsewhere Cup", str(body))

        refused = self.golden.client("club_c").get(URL)
        self.assertEqual(refused.status_code, 403)
