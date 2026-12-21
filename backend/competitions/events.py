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
        "an organizer's venue record (venue_record_id), or a linked record (both)."
    ),
)
