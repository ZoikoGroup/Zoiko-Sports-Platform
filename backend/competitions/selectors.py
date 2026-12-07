"""Read operations of the competitions module (the public read interface).

Competitions are listed through GET /api/v1/competitions/ (P5.6). Venue readiness
reaches events through its own foreign key and scopes them with
access.selectors.scope_to_context.
"""

from uuid import UUID

from django.db.models import QuerySet

from access.selectors import scope_to_context
from platform_core.workspace import WorkspaceContext

from .models import Competition, Event


def visible_competitions(context: WorkspaceContext | None) -> QuerySet[Competition]:
    """The competitions the context's organization owns (none without an organization context)."""
    return scope_to_context(Competition.objects.all(), context)


def visible_competition(context: WorkspaceContext | None, public_id: UUID) -> Competition | None:
    """One of the context's competitions, or None (unknown and not visible look the same: 404)."""
    return visible_competitions(context).select_related("organization").filter(public_id=public_id).first()


def competition_events(competition: Competition) -> QuerySet[Event]:
    """A competition's events with their venues, soonest first."""
    return competition.events.select_related("venue").order_by("starts_at", "pk")


def event_names(public_ids: list[str]) -> dict[str, str]:
    """Display names by event public UUID (as strings); unknown IDs are left out (consumers' lookups)."""
    valid = []
    for value in public_ids:
        try:
            valid.append(UUID(str(value)))
        except ValueError:
            continue
    return {
        str(public_id): name
        for public_id, name in Event.objects.filter(public_id__in=valid).values_list("public_id", "name")
    }
