"""Announcing overdue readiness checks (P12.14).

"Overdue" is computed when a page is read (readiness.selectors), so nothing happened
when a check passed its due time. This job publishes `readiness.check_overdue` once per
check and due time, so the Action Centre (P8) and notifications (P7) can react:

- it reads open checks whose due time fell in the last LOOKBACK (readiness.selectors);
- it skips those already announced (OverdueAnnouncement, unique per check and due time);
- for each new one it stores the marker and publishes the event in one transaction. Two
  workers racing for the same check: the second waits on the unique index, then fails
  and skips it, so the event is published exactly once.

A check submitted before its due time is no longer open, so it is never announced. A
check whose due time passed more than LOOKBACK ago when the job first saw it (the worker
was down for days) is left alone: the pages still show it overdue.

The job runs on the worker's frequent loop (platform_core.jobs) but scans at most once a
SCAN_INTERVAL per process. Housekeeping (every few hours) would announce hours late.
"""

import logging
import time
from datetime import datetime, timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from outbox.services import publish
from readiness import events as readiness_events
from readiness.selectors import OverdueCheck, overdue_checks

from .models import OverdueAnnouncement

logger = logging.getLogger(__name__)

LOOKBACK = timedelta(days=7)
SCAN_INTERVAL_SECONDS = 60
BATCH = 500
# Markers are kept a while past the lookback, then purged by housekeeping.
MARKER_RETENTION = timedelta(days=30)

_last_scan: float | None = None


def _announce(check: OverdueCheck) -> bool:
    try:
        with transaction.atomic():
            OverdueAnnouncement.objects.create(check_id=check.check_id, due_at=check.due_at)
            publish(
                readiness_events.READINESS_CHECK_OVERDUE,
                {
                    "check_id": str(check.check_id),
                    "readiness_id": str(check.readiness_id),
                    "event_id": str(check.event_id),
                    "venue_id": str(check.venue_id),
                    "organizer_id": str(check.organizer_id),
                    "due_at": check.due_at.isoformat(),
                    "shared": check.shared,
                    "critical": check.critical,
                },
                aggregate=("readiness", check.readiness_id),
                organization_id=check.venue_id,
            )
    except IntegrityError:
        return False  # another worker announced it
    return True


def announce_overdue(*, now: datetime | None = None, limit: int = BATCH) -> int:
    """Publish `readiness.check_overdue` for each newly overdue check (at most `limit`); returns how many."""
    now = now or timezone.now()
    candidates = overdue_checks(now=now, since=now - LOOKBACK)
    if not candidates:
        return 0
    announced = set(
        OverdueAnnouncement.objects.filter(check_id__in=[c.check_id for c in candidates]).values_list(
            "check_id", "due_at"
        )
    )
    published = 0
    for check in candidates:
        if published >= limit:
            break
        if (check.check_id, check.due_at) in announced:
            continue
        if _announce(check):
            published += 1
    return published


def overdue_job() -> int:
    """The frequent job: a scan at most once a SCAN_INTERVAL in this process."""
    global _last_scan
    clock = time.monotonic()
    if _last_scan is not None and clock - _last_scan < SCAN_INTERVAL_SECONDS:
        return 0
    _last_scan = clock
    return announce_overdue()


def purge_announcements(*, now: datetime | None = None) -> int:
    """Housekeeping: markers for due times older than MARKER_RETENTION (long past the lookback)."""
    cutoff = (now or timezone.now()) - MARKER_RETENTION
    removed, _ = OverdueAnnouncement.objects.filter(due_at__lt=cutoff).delete()
    return removed
