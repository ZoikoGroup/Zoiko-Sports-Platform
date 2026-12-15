"""Reading the activity feed (the activity module's public read interface).

Every read starts from access.selectors.scope_to_context: an organization sees
only entries scoped to itself (P3.3). From P5, entries about an event will also
be visible to organizations taking part in it.
"""

from collections.abc import Iterable

from django.db.models import Q, QuerySet

from access.selectors import scope_to_context
from platform_core.workspace import WorkspaceContext

from .models import ActivityEntry


def feed_for(
    context: WorkspaceContext | None,
    *,
    kinds: Iterable[str] = (),
    target: tuple[str, str] | None = None,
) -> QuerySet[ActivityEntry]:
    """Entries the context may see, newest first.

    `kinds`: keep entries of these kinds; a name with a dot is one event type
    ("invitation.accepted"), one without is a family ("invitation" = every
    "invitation.*"). `target`: keep entries about one record, (type, id).
    """
    queryset = ActivityEntry.objects.order_by("-occurred_at", "-id")
    match = Q()
    for kind in kinds:
        match |= Q(kind=kind) if "." in kind else Q(kind__startswith=f"{kind}.")
    if match:
        queryset = queryset.filter(match)
    if target is not None:
        queryset = queryset.filter(target_type=target[0], target_id=target[1])
    return scope_to_context(queryset, context, owner_field="organization_id", by_public_id=True)


def latest_for(context: WorkspaceContext | None, limit: int = 3) -> list[ActivityEntry]:
    """The newest entries (the "Recent Updates" sections of screen endpoints, from P5)."""
    return list(feed_for(context)[:limit])
