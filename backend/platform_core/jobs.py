"""Frequent background jobs: short tasks the outbox worker runs on every loop.

    register("notifications.send_email", send_due)   # in the module's AppConfig.ready

Unlike housekeeping (platform_core.maintenance, every few hours), a job runs each
time the worker looks for events, so its work is done within seconds. A job does a
bounded batch, returns how many items it handled, and must be safe with several
workers (claim rows with SELECT … FOR UPDATE SKIP LOCKED). One failing job is
logged and never stops the others or the event deliveries.
"""

import logging
from collections.abc import Callable

logger = logging.getLogger(__name__)

# A job handles a bounded batch and returns how many items it handled.
Job = Callable[[], int]
_jobs: dict[str, Job] = {}


def register(name: str, job: Job) -> None:
    if "." not in name:
        raise ValueError("Job names look like '<module>.<what>', e.g. notifications.send_email.")
    _jobs[name] = job


def registered() -> list[str]:
    return sorted(_jobs)


def run_all() -> dict[str, int | None]:
    """Run every job once; the result maps each job to items handled (None when it failed)."""
    results: dict[str, int | None] = {}
    for name in registered():
        try:
            handled = _jobs[name]()
        except Exception:
            logger.exception("Background job failed job=%s", name)
            results[name] = None
        else:
            if handled:
                logger.info("Background job done job=%s handled=%d", name, handled)
            results[name] = handled
    return results
