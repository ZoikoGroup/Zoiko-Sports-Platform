"""Events published by the competitions module (contracts: platform_core.events, D-041).

All IDs are public UUIDs (strings). Each event's visibility scope (`organization_id`
on the envelope) is the organizer that owns the competition.
"""

from platform_core.events import EventType

COMPETITION_CREATED = EventType(
    "competition.created",
    1,
    fields=("competition_id", "organization_id", "sport"),
    description="An organizer created a competition.",
)

# Version 2 (P5.2): the venue may be a venue record not on the platform yet, so `venue_id` (the
# venue organization) became optional and `venue_record_id` was added; at least one is present.
# Version 1 had no consumers, so it is no longer published.
EVENT_SCHEDULED = EventType(
    "event.scheduled",
    2,
    fields=("event_id", "competition_id", "organization_id", "starts_at"),
    optional=("venue_id", "venue_record_id"),
    description=(
        "An event of a competition was scheduled (starts_at in UTC) at a venue organization (venue_id), "
        "an organizer's venue record (venue_record_id), or a linked record (both). Also published when a "
        "Draft event is moved to Scheduled (P5.3)."
    ),
)

# --- Lifecycle (P5.3, D-055, D-057). Reasons are free text and stay out of payloads (they may
# name people); consumers read them through competitions.selectors.

_COMPETITION = ("competition_id", "organization_id")
_EVENT = ("event_id", "competition_id", "organization_id")

COMPETITION_ACTIVATED = EventType(
    "competition.activated",
    1,
    fields=(*_COMPETITION, "start_date", "end_date"),
    description="A Draft competition became Active (its local start and end dates are set).",
)

COMPETITION_COMPLETED = EventType(
    "competition.completed",
    1,
    fields=_COMPETITION,
    description="An Active competition was completed; every event in it had finished.",
)

COMPETITION_CANCELED = EventType(
    "competition.canceled",
    1,
    fields=(*_COMPETITION, "canceled_at", "canceled_events"),
    description=(
        "A Draft or Active competition was canceled (canceled_at in UTC); canceled_events is how many of "
        "its events that had not started were canceled with it (each also publishes event.canceled)."
    ),
)

COMPETITION_ARCHIVED = EventType(
    "competition.archived",
    1,
    fields=(*_COMPETITION, "outcome"),
    description="A completed or canceled competition was archived; outcome is completed or canceled.",
)

EVENT_STARTED = EventType(
    "event.started",
    1,
    fields=(*_EVENT, "actual_start_at"),
    description="The event lead recorded the event's actual start (UTC); the event is In progress.",
)

EVENT_COMPLETED = EventType(
    "event.completed",
    1,
    fields=(*_EVENT, "actual_start_at", "actual_end_at"),
    description="The event lead recorded the event's actual end (UTC); the event is Completed.",
)

EVENT_ABANDONED = EventType(
    "event.abandoned",
    1,
    fields=(*_EVENT, "actual_start_at", "actual_end_at"),
    description="The event started and was stopped (actual end in UTC); the event is Abandoned.",
)

EVENT_CANCELED = EventType(
    "event.canceled",
    1,
    fields=(*_EVENT, "canceled_at"),
    optional=("cause",),
    description=(
        "An event that had not started was canceled, effective at canceled_at (UTC). cause is "
        "competition_canceled when its competition's cancellation canceled it."
    ),
)

EVENT_TIMES_CORRECTED = EventType(
    "event.times_corrected",
    1,
    fields=(*_EVENT, "actual_start_at"),
    optional=("actual_end_at",),
    description="A second, independent event lead corrected the event's actual start and/or end (UTC).",
)
