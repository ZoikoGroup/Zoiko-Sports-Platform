"""Read operations of the competitions module (the public read interface).

Competitions are listed through GET /api/v1/competitions/ (P5.6, P5.8) and the
organizer's events by local date through GET /api/v1/events/ (P5.8); the organizer's venue
records and teams through GET /api/v1/venue-records/ and /api/v1/team-records/ (P5.2); what a
competition's cancellation would affect through cancel_impact (P5.3). Venue
readiness reaches events through its own foreign key and scopes them with
access.selectors.scope_to_context; its checklist set-up (P12.12) lists upcoming_events and
checks one with visible_event.
"""

from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID

from django.db.models import Count, DateField, DateTimeField, Exists, F, Func, Max, Min, OuterRef, QuerySet
from django.db.models.functions import Cast

from access.selectors import scope_to_context
from platform_core.workspace import WorkspaceContext

from . import lifecycle
from .models import Competition, Event, EventParticipation, Region, Team, VenueRecord

# The six operating regions as (value, label) pairs, for other modules' region filters.
REGION_CHOICES: list[tuple[str, str]] = list(Region.choices)

_EVENT_RELATIONS = ("competition", "venue", "venue_record")


def visible_competitions(
    context: WorkspaceContext | None, *, q: str = "", sport: str = "", status: str = "", region: str = ""
) -> QuerySet[Competition]:
    """The competitions the context's organization owns (none without an organization context).

    Each row carries `event_count`, `first_event_at` and `last_event_at` from its events. Filters:
    `q` (name contains), `sport`, `status`, and `region` (has at least one event in that region).
    """
    competitions = scope_to_context(Competition.objects.all(), context).annotate(
        event_count=Count("events"),
        first_event_at=Min("events__starts_at"),
        last_event_at=Max("events__starts_at"),
    )
    if q:
        competitions = competitions.filter(name__icontains=q)
    if sport:
        competitions = competitions.filter(sport_id=sport.strip().upper())
    if status:
        competitions = competitions.filter(status=status)
    if region:
        competitions = competitions.filter(Exists(Event.objects.filter(competition=OuterRef("pk"), region=region)))
    return competitions


def visible_competition(context: WorkspaceContext | None, public_id: UUID) -> Competition | None:
    """One of the context's competitions, or None (unknown and not visible look the same: 404)."""
    return visible_competitions(context).select_related("organization").filter(public_id=public_id).first()


def competition_events(competition: Competition) -> QuerySet[Event]:
    """A competition's events with their venues, soonest first."""
    return competition.events.select_related(*_EVENT_RELATIONS).order_by("starts_at", "pk")


def organizer_events(
    context: WorkspaceContext | None,
    *,
    date_from: date,
    date_to: date,
    competition_id: UUID | None = None,
    region: str = "",
    status: str = "",
) -> QuerySet[Event]:
    """The organization's events across its competitions whose local start date is in [date_from, date_to].

    "Local" is the event's own time zone, so an event on 7 March in Los Angeles is on 7 March even
    though it starts on 8 March in UTC. A coarse UTC window (local offsets lie between UTC-12 and
    UTC+14) keeps the (competition, starts_at) index useful before the exact local-date test.
    """
    events = scope_to_context(
        Event.objects.select_related(*_EVENT_RELATIONS), context, owner_field="competition__organization_id"
    )
    events = events.filter(
        starts_at__gte=datetime.combine(date_from - timedelta(days=1), time.min, tzinfo=UTC),
        starts_at__lt=datetime.combine(date_to + timedelta(days=2), time.min, tzinfo=UTC),
    )
    local_start = Func(F("time_zone"), F("starts_at"), function="timezone", output_field=DateTimeField())
    events = events.annotate(local_date=Cast(local_start, output_field=DateField())).filter(
        local_date__gte=date_from, local_date__lte=date_to
    )
    if competition_id is not None:
        events = events.filter(competition__public_id=competition_id)
    if region:
        events = events.filter(region=region)
    if status:
        events = events.filter(status=status)
    return events


def upcoming_events(context: WorkspaceContext | None, *, now: datetime) -> QuerySet[Event]:
    """The organization's scheduled events that have not started yet, soonest first, with venues."""
    events = scope_to_context(
        Event.objects.select_related(*_EVENT_RELATIONS), context, owner_field="competition__organization_id"
    )
    return events.filter(status=Event.Status.SCHEDULED, starts_at__gt=now).order_by("starts_at", "pk")


def visible_event(context: WorkspaceContext | None, public_id: UUID) -> Event | None:
    """One of the organization's events (any status), or None (unknown and not visible look the same: 404)."""
    events = scope_to_context(
        Event.objects.select_related("competition__organization", "venue", "venue_record"),
        context,
        owner_field="competition__organization_id",
    )
    return events.filter(public_id=public_id).first()


def _uuids(public_ids: list[str]) -> list[UUID]:
    valid = []
    for value in public_ids:
        try:
            valid.append(UUID(str(value)))
        except ValueError:
            continue
    return valid


def event_names(public_ids: list[str]) -> dict[str, str]:
    """Display names by event public UUID (as strings); unknown IDs are left out (consumers' lookups)."""
    return {
        str(public_id): name
        for public_id, name in Event.objects.filter(public_id__in=_uuids(public_ids)).values_list("public_id", "name")
    }


def competition_names(public_ids: list[str]) -> dict[str, str]:
    """Display names by competition public UUID (as strings); unknown IDs are left out (consumers' lookups)."""
    rows = Competition.objects.filter(public_id__in=_uuids(public_ids)).values_list("public_id", "name")
    return {str(public_id): name for public_id, name in rows}


def event_venue_organizations(public_ids: list[str]) -> dict[str, str]:
    """The hosting venue organization's public UUID by event public UUID (as strings). Events held at
    a venue record only (no venue on the platform) and unknown IDs are left out (consumers' lookups)."""
    rows = Event.objects.filter(public_id__in=_uuids(public_ids), venue__isnull=False).values_list(
        "public_id", "venue__public_id"
    )
    return {str(public_id): str(venue) for public_id, venue in rows}


def cancel_impact(competition: Competition) -> dict[str, Any]:
    """What canceling `competition` would do (P5.3, Doc 01 §03 impact preview).

    `events_to_cancel`: the events that have not started (Draft, Scheduled), which the cancellation
    cancels one by one; `blocking_events`: events in progress, which stop the cancellation;
    `finished_events`: how many are already completed, abandoned or canceled (left as they are).
    `open_events` is the number the cancel request must repeat.
    """
    rows = list(competition_events(competition))
    to_cancel = [event for event in rows if event.status in lifecycle.EVENT_OPEN]
    blocking = [event for event in rows if event.status == Event.Status.IN_PROGRESS]
    return {
        "competition_id": competition.public_id,
        "status": competition.status,
        "can_cancel": competition.status in lifecycle.transition_sources("competition", "cancel") and not blocking,
        "open_events": len(to_cancel),
        "events_to_cancel": to_cancel,
        "blocking_events": blocking,
        "finished_events": sum(1 for event in rows if event.status in lifecycle.EVENT_FINAL),
    }


# --- Venue records, teams and participation ------------------------------------------


def venue_records(context: WorkspaceContext | None, *, q: str = "") -> QuerySet[VenueRecord]:
    """The organization's venue records by name (none without an organization context)."""
    records = scope_to_context(VenueRecord.objects.select_related("linked_organization"), context)
    return records.filter(name__icontains=q) if q else records


def visible_venue_record(context: WorkspaceContext | None, public_id: UUID) -> VenueRecord | None:
    """One of the organization's venue records, or None (another organization's looks unknown: 404)."""
    return venue_records(context).filter(public_id=public_id).first()


def teams(context: WorkspaceContext | None, *, q: str = "", sport: str = "") -> QuerySet[Team]:
    """The teams the organization holds (a club's own, an organizer's reference teams), by name."""
    held = scope_to_context(Team.objects.select_related("linked_organization"), context)
    if q:
        held = held.filter(name__icontains=q)
    if sport:
        held = held.filter(sport_id=sport.strip().upper())
    return held


def event_participations(event: Event) -> QuerySet[EventParticipation]:
    """The organizations invited to an event, with their answers, oldest invitation first (P5.4, P5.5)."""
    return event.participations.select_related("organization").order_by("invited_at", "pk")
