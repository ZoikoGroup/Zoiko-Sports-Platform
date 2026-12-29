"""Overdue readiness checks publish `readiness.check_overdue` once per check and due time (P12.14)."""

import threading
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from django.db import connections
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from access.tests.golden import Golden, build_golden
from outbox.models import OutboxEvent
from readiness.models import ReadinessCheck
from readiness.selectors import OverdueCheck
from readiness.services import submit_evidence
from readiness.tests.fixtures import NOW, PRIVATE, SHARED, GoldenReadiness, build_golden_readiness
from workitems import overdue
from workitems.models import OverdueAnnouncement

EVENT = "readiness.check_overdue"


def overdue_events() -> list[dict]:
    return list(OutboxEvent.objects.filter(type=EVENT).order_by("id").values_list("payload", flat=True))


class AnnounceOverdueTests(TestCase):
    golden: Golden
    ready: GoldenReadiness

    @classmethod
    def setUpTestData(cls):
        cls.golden = build_golden()
        cls.ready = build_golden_readiness(cls.golden)

    def due(self, title: str, at: datetime) -> ReadinessCheck:
        check = self.ready.check(title)
        ReadinessCheck.objects.filter(pk=check.pk).update(due_at=at)
        check.refresh_from_db()
        return check

    def test_an_overdue_check_is_announced_once(self):
        check = self.due(SHARED[0], NOW - timedelta(minutes=5))
        self.assertEqual(overdue.announce_overdue(now=NOW), 1)
        self.assertEqual(overdue.announce_overdue(now=NOW + timedelta(hours=1)), 0)
        [payload] = overdue_events()
        self.assertEqual(
            payload,
            {
                "check_id": str(check.public_id),
                "readiness_id": str(self.ready.readiness.public_id),
                "event_id": str(self.ready.event.public_id),
                "venue_id": str(self.golden.organizations["northfield"].public_id),
                "organizer_id": str(self.golden.organizations["riverside"].public_id),
                "due_at": (NOW - timedelta(minutes=5)).isoformat(),
                "shared": True,
                "critical": True,
            },
        )
        event = OutboxEvent.objects.get(type=EVENT)
        self.assertEqual(event.organization_id, self.golden.organizations["northfield"].public_id)
        self.assertEqual(OverdueAnnouncement.objects.get().check_id, check.public_id)

    def test_nothing_is_announced_before_the_due_time(self):
        self.due(SHARED[1], NOW + timedelta(minutes=1))
        self.assertEqual(overdue.announce_overdue(now=NOW), 0)
        self.assertEqual(overdue_events(), [])

    def test_a_check_submitted_before_its_due_time_is_never_announced(self):
        check = self.due(SHARED[2], NOW + timedelta(hours=1))
        submit_evidence(check, title="Plan", at=NOW)
        self.assertEqual(overdue.announce_overdue(now=NOW + timedelta(hours=2)), 0)
        self.assertEqual(overdue_events(), [])

    def test_a_new_due_time_is_announced_again(self):
        check = self.due(SHARED[3], NOW - timedelta(hours=2))
        overdue.announce_overdue(now=NOW)
        self.due(SHARED[3], NOW - timedelta(minutes=1))
        self.assertEqual(overdue.announce_overdue(now=NOW), 1)
        self.assertEqual(OverdueAnnouncement.objects.filter(check_id=check.public_id).count(), 2)

    def test_private_checks_are_announced_as_not_shared(self):
        self.due(PRIVATE[1], NOW - timedelta(minutes=1))
        overdue.announce_overdue(now=NOW)
        [payload] = overdue_events()
        self.assertFalse(payload["shared"])

    def test_old_due_times_and_canceled_events_are_left_alone(self):
        self.due(SHARED[4], NOW - overdue.LOOKBACK - timedelta(minutes=1))
        self.assertEqual(overdue.announce_overdue(now=NOW), 0)
        self.due(SHARED[5], NOW - timedelta(minutes=1))
        type(self.ready.event).objects.filter(pk=self.ready.event.pk).update(status="canceled")
        self.assertEqual(overdue.announce_overdue(now=NOW), 0)

    def test_a_batch_is_bounded_and_the_rest_follow(self):
        for title in SHARED[:3]:
            self.due(title, NOW - timedelta(minutes=10))
        self.assertEqual(overdue.announce_overdue(now=NOW, limit=2), 2)
        self.assertEqual(overdue.announce_overdue(now=NOW, limit=2), 1)
        self.assertEqual(len(overdue_events()), 3)

    def test_the_job_scans_at_most_once_a_minute(self):
        self.addCleanup(setattr, overdue, "_last_scan", None)
        overdue._last_scan = None
        self.due(SHARED[6], timezone.now() - timedelta(minutes=1))
        self.assertEqual(overdue.overdue_job(), 1)
        self.due(SHARED[7], timezone.now() - timedelta(minutes=1))
        self.assertEqual(overdue.overdue_job(), 0)  # scanned less than a minute ago
        overdue._last_scan = None
        self.assertEqual(overdue.overdue_job(), 1)

    def test_housekeeping_purges_old_markers(self):
        OverdueAnnouncement.objects.create(check_id=uuid4(), due_at=NOW - timedelta(days=40))
        OverdueAnnouncement.objects.create(check_id=uuid4(), due_at=NOW - timedelta(days=2))
        self.assertEqual(overdue.purge_announcements(now=NOW), 1)
        self.assertEqual(OverdueAnnouncement.objects.count(), 1)


class ConcurrentAnnounceTests(TransactionTestCase):
    """Two workers announcing the same check at once on PostgreSQL: exactly one publishes."""

    ROUNDS = 3

    def race(self, check: OverdueCheck, workers: int = 2) -> list[bool]:
        barrier = threading.Barrier(workers)
        outcomes: list[bool] = []
        lock = threading.Lock()

        def announce() -> None:
            try:
                barrier.wait(timeout=10)
                result = overdue._announce(check)
            finally:
                connections.close_all()
            with lock:
                outcomes.append(result)

        threads = [threading.Thread(target=announce) for _ in range(workers)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)
        return outcomes

    def test_exactly_one_event_per_check_and_due_time(self):
        due = datetime(2027, 6, 10, 15, 0, tzinfo=UTC)
        for round_number in range(self.ROUNDS):
            check = OverdueCheck(uuid4(), uuid4(), uuid4(), uuid4(), uuid4(), due, True, False)
            with self.subTest(round=round_number):
                self.assertEqual(sorted(self.race(check)), [False, True])
                self.assertEqual(
                    OutboxEvent.objects.filter(type=EVENT, aggregate_id=str(check.readiness_id)).count(), 1
                )
        self.assertEqual(OverdueAnnouncement.objects.count(), self.ROUNDS)
