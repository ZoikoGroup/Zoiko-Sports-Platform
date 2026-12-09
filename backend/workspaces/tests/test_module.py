"""GET /api/v1/organizer/venues/: the Venues & Readiness screen endpoint (P12.1, P12.13)."""

import json
from datetime import timedelta
from unittest.mock import patch

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from access.tests.golden import Golden, build_golden
from readiness import services
from readiness.services import CheckSpec
from readiness.tests.fixtures import NOW, SHARED, GoldenReadiness, accept, build_golden_readiness, schedule

URL = "/api/v1/organizer/venues/"


class VenuesScreenTests(TestCase):
    golden: Golden
    ready: GoldenReadiness

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()
        cls.ready = build_golden_readiness(cls.golden)
        # A second venue, fully ready, in Europe.
        harbour = services_venue(cls.golden)
        _, event = schedule(
            cls.golden,
            name="Group Stage",
            venue=harbour,
            region="europe",
            time_zone="Europe/London",
            city="Bristol",
            country="GB",
            starts_at=NOW + timedelta(days=12),
        )
        readiness, _ = services.open_readiness(
            event=event, checks=[CheckSpec("Stadium safety certificate", critical=True)]
        )
        accept(readiness.checks.get(), NOW - timedelta(hours=1))

    def get(self, actor: str = "director", **params: str):
        with patch("readiness.selectors.timezone.now", return_value=NOW):
            return self.golden.client(actor).get(URL, params)

    def test_one_read_fills_the_whole_page(self):
        response = self.get()
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertEqual(data["generated_at"], "2027-06-10T16:00:00Z")
        self.assertEqual(data["summary"], {"total": 2, "ready": 1, "pending_review": 1, "needs_attention": 0})

        first, second = data["venues"]
        self.assertEqual(first["venue"], "Northfield Arena")
        self.assertEqual(first["event"], "Opening Round")
        self.assertEqual(first["competition"], "Opening Round Cup")
        self.assertEqual((first["city"], first["country"], first["region"]), ("Sacramento", "US", "north_america"))
        self.assertEqual((first["time_zone"], first["status"]), ("America/Los_Angeles", "pending_review"))
        self.assertEqual(first["checks"], {"complete": 0, "total": 14})
        self.assertNotIn("check_list", first)  # the details panel reads them (P12.13)
        self.assertIsNone(first["issue"])
        self.assertEqual(
            (second["venue"], second["status"], second["evidence_items"]), ("Harbour Point Stadium", "ready", 1)
        )

        self.assertEqual(data["attention"], [])
        self.assertEqual(
            [(a["kind"], a["venue"], a["time_zone"]) for a in data["activity"]],
            [("completed", "Harbour Point Stadium", "Europe/London")],
        )
        self.assertEqual(
            data["regions"],
            [{"region": "europe", "ready": 1, "total": 1}, {"region": "north_america", "ready": 0, "total": 1}],
        )
        self.assertEqual(data["venues_total"], 2)
        self.assertEqual([c["name"] for c in data["competitions"]], ["Group Stage Cup", "Opening Round Cup"])

    def test_competition_and_region_narrow_the_totals_with_the_rows(self):
        data = self.get(region="europe").json()
        self.assertEqual(data["summary"], {"total": 1, "ready": 1, "pending_review": 0, "needs_attention": 0})
        self.assertEqual([v["venue"] for v in data["venues"]], ["Harbour Point Stadium"])
        self.assertEqual([a["venue"] for a in data["activity"]], ["Harbour Point Stadium"])
        # Regions compare regions, so they ignore the region filter; competitions always list every option.
        self.assertEqual([r["region"] for r in data["regions"]], ["europe", "north_america"])
        self.assertEqual(len(data["competitions"]), 2)

        opening = str(self.ready.readiness.event.competition.public_id)
        data = self.get(competition=opening).json()
        self.assertEqual(data["summary"], {"total": 1, "ready": 0, "pending_review": 1, "needs_attention": 0})
        self.assertEqual(data["regions"], [{"region": "north_america", "ready": 0, "total": 1}])
        self.assertEqual(data["activity"], [])

        data = self.get(competition=opening, region="europe").json()
        self.assertEqual((data["summary"]["total"], data["venues"], data["venues_total"]), (0, [], 0))

    def test_status_narrows_the_queue_but_not_the_counts(self):
        data = self.get(status="ready").json()
        self.assertEqual([v["venue"] for v in data["venues"]], ["Harbour Point Stadium"])
        self.assertEqual(data["venues_total"], 1)
        self.assertEqual(data["summary"]["total"], 2)  # the tabs keep their counts

    def test_the_queue_is_capped_and_says_how_many_matched(self):
        data = self.get(limit="1").json()
        self.assertEqual([v["venue"] for v in data["venues"]], ["Northfield Arena"])
        self.assertEqual((data["venues_total"], data["summary"]["total"]), (2, 2))

    def test_bad_filters_answer_400(self):
        for params in [
            {"venue": "Northfield"},
            {"region": "atlantis"},
            {"status": "late"},
            {"competition": "not-an-id"},
            {"limit": "0"},
            {"limit": "201"},
        ]:
            with self.subTest(params=params):
                response = self.get(**params)
                self.assertEqual((response.status_code, response.json()["error"]["code"]), (400, "validation_error"))

    def test_query_count_does_not_grow_with_the_queue(self):
        def queries() -> int:
            with CaptureQueriesContext(connection) as captured:
                self.assertEqual(self.get().status_code, 200)
            return len(captured)

        before = queries()
        for day in range(3):
            _, event = schedule(self.golden, name=f"Round {day}", starts_at=NOW + timedelta(days=20 + day))
            services.open_readiness(event=event, checks=[CheckSpec("Floodlights"), CheckSpec("Stewards")])
        self.assertEqual(self.get().json()["venues_total"], 5)
        self.assertEqual(queries(), before)

    def test_a_queue_row_stays_small(self):
        venues = self.get().json()["venues"]
        sizes = [len(json.dumps(v, separators=(",", ":")).encode()) for v in venues]
        # Four IDs and the names dominate; the 14 checks no longer travel with the row (P12.13).
        self.assertLess(max(sizes), 600, sizes)

    def test_attention_items_point_at_their_readiness(self):
        check = self.ready.check(SHARED[0])
        services.submit_evidence(check, title="Certificate", at=NOW - timedelta(days=1))
        services.review_check(check, accepted=False, note="Expired.", at=NOW - timedelta(days=1))
        data = self.get().json()
        self.assertEqual(data["summary"]["needs_attention"], 1)
        [item] = data["attention"]
        self.assertEqual(item["readiness_id"], str(self.ready.readiness.public_id))
        self.assertEqual((item["severity"], item["venue"]), ("high", "Northfield Arena"))
        self.assertEqual(data["venues"][0]["issue"], f"{SHARED[0]}: changes requested (Expired.)")

    def test_only_the_organizers_leads_may_read_it(self):
        self.assertEqual(self.get("coordinator").status_code, 200)
        for actor, code in [
            ("officials", "permission_denied"),
            ("club_c", "permission_denied"),
            ("venue_staff", "permission_denied"),
        ]:
            with self.subTest(actor=actor):
                response = self.get(actor)
                self.assertEqual((response.status_code, response.json()["error"]["code"]), (403, code))
        self.assertEqual(self.get("anonymous").status_code, 401)
        self.assertEqual(self.get("individual").status_code, 403)


def services_venue(golden: Golden):
    from organizations.services import ensure_organization

    return ensure_organization(name="Harbour Point Stadium", kind="venue", jurisdiction="GB")
