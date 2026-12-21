"""P12.13 proof: the Venues & Readiness screen at 500 venue-event pairs.

Targets (docs/roadmap/P12-remaining-modules.md, P12.13):
- the screen response stays under 300 bytes per venue-event pair (it was about 1.9 KB
  when every row carried its checklist);
- the query count does not grow with the number of pairs;
- 95% of reads finish under 300 ms. Timing depends on the machine, so that assertion
  runs only with ZS_PERF_TESTS=1 (run it on the target hardware; CI checks size and queries).

The data is built with bulk inserts (14 shared and 2 private checks per pair, as in the
golden event), so the test measures the read, not the set-up.
"""

import json
import os
import statistics
import time
import unittest
from datetime import timedelta
from unittest.mock import patch

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from access.tests.golden import Golden, build_golden
from competitions.models import Event
from competitions.services import create_competition
from organizations.services import ensure_organization
from readiness.models import CheckState, ReadinessCheck, ReadinessEvidence, VenueReadiness
from readiness.tests.fixtures import NOW

URL = "/api/v1/organizer/venues/"
PAIRS = 500
VENUES = 25
COMPETITIONS = 5
SHARED_CHECKS = 14
PRIVATE_CHECKS = 2
BYTES_PER_PAIR = 300
P95_SECONDS = 0.3
REGIONS = [
    ("north_america", "US", "America/Chicago"),
    ("europe", "GB", "Europe/London"),
    ("oceania", "AU", "Australia/Sydney"),
]


def build_pairs(golden: Golden, count: int, *, offset: int = 0) -> None:
    """`count` venue-event pairs for Riverside, spread over venues, competitions and regions."""
    organizer = golden.organizations["riverside"]
    venues = [ensure_organization(name=f"Scale Venue {n:02d}", kind="venue", jurisdiction="US") for n in range(VENUES)]
    competitions = [
        create_competition(
            organization=organizer, name=f"Scale Cup {n}", sport="SOCCER", country="US", time_zone="America/Los_Angeles"
        )
        for n in range(COMPETITIONS)
    ]
    events = []
    for n in range(offset, offset + count):
        region, country, zone = REGIONS[n % len(REGIONS)]
        events.append(
            Event(
                competition=competitions[n % COMPETITIONS],
                name=f"Round {n:03d}",
                venue=venues[n % VENUES],
                city="Scaleton",
                country_id=country,
                region=region,
                time_zone=zone,
                starts_at=NOW + timedelta(days=2 + n % 60, hours=n % 24),
            )
        )
    events = Event.objects.bulk_create(events)
    records = VenueReadiness.objects.bulk_create(VenueReadiness(event=e, venue=e.venue) for e in events)

    checks = []
    for index, record in enumerate(records):
        for position in range(1, SHARED_CHECKS + PRIVATE_CHECKS + 1):
            shared = position <= SHARED_CHECKS
            # A realistic mix: about half accepted, some submitted, one pair in ten sent back.
            if position <= 7:
                state = CheckState.ACCEPTED
            elif position <= 9:
                state = CheckState.SUBMITTED
            elif position == 10 and index % 10 == 0:
                state = CheckState.CHANGES_REQUESTED
            else:
                state = CheckState.OPEN
            checks.append(
                ReadinessCheck(
                    readiness=record,
                    position=position,
                    title=f"Check {position:02d}",
                    state=state,
                    shared=shared,
                    critical=position == 10,
                    note="Out of date." if state == CheckState.CHANGES_REQUESTED else "",
                    due_at=NOW + timedelta(days=1),
                    submitted_at=None if state == CheckState.OPEN else NOW - timedelta(days=2),
                    reviewed_at=NOW - timedelta(days=1)
                    if state in (CheckState.ACCEPTED, CheckState.CHANGES_REQUESTED)
                    else None,
                )
            )
    checks = ReadinessCheck.objects.bulk_create(checks)
    ReadinessEvidence.objects.bulk_create(
        ReadinessEvidence(check_item=check, title="Evidence") for check in checks if check.state != CheckState.OPEN
    )


class VenuesScreenAtScaleTests(TestCase):
    golden: Golden

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()
        build_pairs(cls.golden, 50)

    def setUp(self):
        # The fixed "now" for the whole test, sign-in included (a session started at the real time
        # would look expired at NOW).
        clock = patch("django.utils.timezone.now", return_value=NOW)
        clock.start()
        self.addCleanup(clock.stop)

    def read(self, client, **params: str):
        return client.get(URL, params)

    def queries(self, client) -> int:
        with CaptureQueriesContext(connection) as captured:
            self.assertEqual(self.read(client).status_code, 200)
        return len(captured)

    def test_500_pairs_size_queries_and_speed(self):
        client = self.golden.client("director")
        at_50 = self.queries(client)

        build_pairs(self.golden, PAIRS - 50, offset=50)
        self.assertEqual(VenueReadiness.objects.count(), PAIRS)
        self.assertEqual(ReadinessCheck.objects.count(), PAIRS * (SHARED_CHECKS + PRIVATE_CHECKS))

        # Constant query count: ten times the pairs, the same number of queries.
        self.assertEqual(self.queries(client), at_50)

        response = self.read(client)
        data = response.json()
        self.assertEqual((data["summary"]["total"], data["venues_total"]), (PAIRS, PAIRS))
        self.assertEqual(len(data["venues"]), 50)  # the default cap
        self.assertEqual(data["summary"]["needs_attention"], PAIRS // 10)
        self.assertEqual(data["venues"][0]["checks"], {"complete": 7, "total": SHARED_CHECKS})
        size = len(response.content)
        self.assertLess(size / PAIRS, BYTES_PER_PAIR, f"{size} bytes for {PAIRS} pairs")
        # A row never carries its checks (the details panel reads them).
        largest_row = max(len(json.dumps(v, separators=(",", ":")).encode()) for v in data["venues"])
        self.assertLess(largest_row, 600)

        if os.environ.get("ZS_PERF_TESTS") != "1":
            return
        timings = []
        for _ in range(20):
            started = time.perf_counter()
            self.assertEqual(self.read(client).status_code, 200)
            timings.append(time.perf_counter() - started)
        p95 = statistics.quantiles(timings, n=20)[-1]
        print(
            f"\nP12.13 at {PAIRS} pairs: {size} bytes, median {statistics.median(timings) * 1000:.0f} ms, p95 {p95 * 1000:.0f} ms"
        )
        self.assertLess(p95, P95_SECONDS)

    @unittest.skipUnless(os.environ.get("ZS_PERF_TESTS") == "1", "timing runs only with ZS_PERF_TESTS=1")
    def test_the_details_read_is_one_record_whatever_the_queue(self):
        build_pairs(self.golden, PAIRS - 50, offset=50)
        client = self.golden.client("director")
        record = VenueReadiness.objects.order_by("pk").first()
        assert record is not None
        url = f"/api/v1/venue-readiness/{record.public_id}/"
        timings = []
        for _ in range(20):
            started = time.perf_counter()
            response = client.get(url)
            timings.append(time.perf_counter() - started)
            self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["check_list"]), SHARED_CHECKS)
        self.assertLess(statistics.quantiles(timings, n=20)[-1], P95_SECONDS)
