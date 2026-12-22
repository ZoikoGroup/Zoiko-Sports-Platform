"""P5.1: the reference lists the create forms read (GET /api/v1/reference/…)."""

from django.test import TestCase

from access.tests.golden import Golden, build_golden
from reference.models import Sport, Status

BASE = "/api/v1/reference/"


class ReferenceApiTests(TestCase):
    golden: Golden

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()

    def get(self, path: str, actor: str = "director", **params: str):
        return self.golden.client(actor).get(BASE + path, params)

    def test_any_workspace_reads_the_lists_but_not_anonymous_callers(self):
        for actor in ("director", "venue_staff", "club_c", "access_manager"):
            with self.subTest(actor=actor):
                response = self.get("sports/", actor)
                self.assertEqual(response.status_code, 200, response.content)
                self.assertEqual(response.headers["Cache-Control"], "private, max-age=300")
        anonymous = self.get("countries/", "anonymous")
        self.assertEqual(anonymous.json()["error"]["code"], "not_authenticated")

    def test_sports_by_label_with_the_pilot_sports_enabled(self):
        body = self.get("sports/").json()
        self.assertEqual(body["version"], "doc14-v1.0")
        self.assertEqual(len(body["results"]), 24)
        self.assertEqual(body["results"][0]["label"], "American football")
        soccer = next(s for s in body["results"] if s["key"] == "SOCCER")
        self.assertEqual(
            soccer,
            {
                "key": "SOCCER",
                "label": "Soccer (association football)",
                "aliases": ["Association football"],
                "participant_model": "team",
                "status": "active",
                "enabled": True,
                "effective_from": "2026-12-18",
            },
        )

    def test_retired_sports_only_when_asked_for(self):
        Sport.objects.filter(pk="WRESTLING").update(status=Status.RETIRED, retired_at="2027-01-01T00:00Z")
        self.assertEqual(len(self.get("sports/").json()["results"]), 23)
        everything = self.get("sports/", include_retired="true").json()["results"]
        self.assertEqual(next(s for s in everything if s["key"] == "WRESTLING")["status"], "retired")
        self.assertEqual(self.get("sports/", colour="red").status_code, 400)

    def test_countries_with_m49_places_and_time_zones(self):
        body = self.get("countries/").json()
        self.assertEqual((body["version"], len(body["results"])), ("2026-12-19", 249))
        us = next(c for c in body["results"] if c["code"] == "US")
        self.assertEqual(us["region"], {"code": "019", "name": "Americas"})
        self.assertEqual(us["sub_region"], {"code": "021", "name": "Northern America"})
        self.assertIsNone(us["intermediate_region"])
        self.assertEqual((us["operating_region"], us["enabled"], us["status"]), ("north_america", True, "active"))
        self.assertIn("America/Los_Angeles", us["time_zones"])
        antarctica = next(c for c in body["results"] if c["code"] == "AQ")
        self.assertEqual((antarctica["region"], antarctica["operating_region"]), (None, None))

    def test_one_country_with_its_subdivisions(self):
        body = self.get("countries/us/").json()
        self.assertEqual(body["name"], "United States of America")
        self.assertIn({"code": "US-CA", "name": "California", "category": "state"}, body["subdivisions"])
        self.assertEqual(len(body["subdivisions"]), 57)
        self.assertEqual(self.get("countries/GB/").json()["subdivisions"], [])
        missing = self.get("countries/ZZ/")
        self.assertEqual((missing.status_code, missing.json()["error"]["code"]), (404, "not_found"))

    def test_time_zones_whole_or_for_one_country(self):
        body = self.get("time-zones/").json()
        names = [zone["name"] for zone in body["results"]]
        self.assertEqual(names, sorted(names))
        self.assertIn({"name": "Asia/Kolkata", "countries": ["IN"]}, body["results"])
        us = [zone["name"] for zone in self.get("time-zones/", country="us").json()["results"]]
        self.assertEqual(us[0], "America/New_York")
        self.assertIn("Pacific/Honolulu", us)
        self.assertNotIn("Europe/London", us)
        self.assertEqual(self.get("time-zones/", country="USA").status_code, 400)
