"""Which events tell whom (Doc 04 §05 proposed defaults, recorded as D-054 until C07).

A rule turns one event into one notice for one organization workspace. Its people are
the active members of that organization whose role grants the rule's permission when
the event is processed; reading the notice later needs that permission still.

| Rule | Event | Told | Permission | Priority | Acknowledgment |
|---|---|---|---|---|---|
| readiness.evidence_submitted | readiness.check_submitted (shared checks only) | organizer | readiness.review | normal | no |
| readiness.changes_requested | readiness.check_reviewed (changes_requested) | venue | readiness.submit | normal | no |
| readiness.update_requested | readiness.update_requested | venue | readiness.venue_view | normal | yes (receipt) |

Not built yet (each waits for its event): failed or overdue mandatory checks (P12.14),
competition published (P5.5). Text holds names only: never the update request's message
or a reviewer's note (Doc 04 §07: no private notes in notices or email).
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from competitions.selectors import event_names
from organizations.selectors import organization_names
from outbox.services import DeliveredEvent
from platform_core.events import EventType
from readiness import events as readiness_events
from readiness.selectors import check_titles, readiness_labels

from .models import Priority

# The policy every notice and acknowledgment records (D-054, version 1).
POLICY_VERSION = "D-054.1"


@dataclass(frozen=True)
class Text:
    title: str
    body: str


@dataclass(frozen=True)
class Rule:
    name: str
    event: EventType
    # The payload field naming the organization (public UUID) to tell.
    audience: str
    permission: str
    priority: str
    acknowledgment: bool
    source: Callable[[DeliveredEvent], tuple[str, str]]
    text: Callable[[DeliveredEvent], Text]
    applies: Callable[[dict[str, Any]], bool] = lambda payload: True

    def target(self, event: DeliveredEvent) -> tuple[str, str]:
        """Where opening the notice leads: the readiness record, in the recipient's own workspace."""
        return ("readiness", str(event.payload["readiness_id"]))


def _labels(event: DeliveredEvent) -> tuple[str, str, str]:
    """(event name, venue name, organizer name) for a readiness payload, with neutral fallbacks."""
    payload = event.payload
    event_name, venue = readiness_labels([payload["readiness_id"]]).get(
        payload["readiness_id"], ("an event", "The venue")
    )
    organizer = organization_names([payload["organizer_id"]]).get(payload["organizer_id"], "The organizer")
    return event_name, venue, organizer


def _check(event: DeliveredEvent) -> str:
    return check_titles([event.payload["check_id"]]).get(event.payload["check_id"], "a readiness check")


def _evidence_submitted(event: DeliveredEvent) -> Text:
    event_name, venue, _ = _labels(event)
    return Text(f"Evidence submitted: {_check(event)}", f"{venue} submitted evidence for {event_name}. Review it.")


def _changes_requested(event: DeliveredEvent) -> Text:
    event_name, _, organizer = _labels(event)
    return Text(
        f"Changes requested: {_check(event)}",
        f"{organizer} asked for changes to this check for {event_name}. The reason is on the check.",
    )


def _update_requested(event: DeliveredEvent) -> Text:
    payload = event.payload
    _, venue, organizer = _labels(event)
    name = event_names([payload["event_id"]]).get(payload["event_id"], "an event")
    return Text(
        f"Update requested for {name}",
        f"{organizer} asked {venue} to update its readiness. Open it to read the request, then confirm you received it.",
    )


RULES: tuple[Rule, ...] = (
    Rule(
        name="readiness.evidence_submitted",
        event=readiness_events.READINESS_CHECK_SUBMITTED,
        audience="organizer_id",
        permission="readiness.review",
        priority=Priority.NORMAL,
        acknowledgment=False,
        source=lambda e: ("readiness_check", str(e.payload["check_id"])),
        text=_evidence_submitted,
        applies=lambda payload: bool(payload.get("shared")),
    ),
    Rule(
        name="readiness.changes_requested",
        event=readiness_events.READINESS_CHECK_REVIEWED,
        audience="venue_id",
        permission="readiness.submit",
        priority=Priority.NORMAL,
        acknowledgment=False,
        source=lambda e: ("readiness_check", str(e.payload["check_id"])),
        text=_changes_requested,
        applies=lambda payload: payload.get("state") == "changes_requested",
    ),
    Rule(
        name="readiness.update_requested",
        event=readiness_events.READINESS_UPDATE_REQUESTED,
        audience="venue_id",
        permission="readiness.venue_view",
        priority=Priority.NORMAL,
        acknowledgment=True,
        source=lambda e: ("update_request", str(e.payload["request_id"])),
        text=_update_requested,
    ),
)


def rules_for(event_type: str) -> list[Rule]:
    return [rule for rule in RULES if rule.event.name == event_type]
