"""Reading work items (the workitems module's read interface, P8.1).

A person sees an organization's open items only in that organization's workspace, and
only those whose permission their roles grant there, plus any assigned to them. Totals
(P8.3) must count this same queryset, so they always equal the lists.

Order (D-057): priority Critical > High > Normal; overdue first; earliest due (none
last); oldest first; then ID. Overdue is open and due before now, computed here.
"""

from datetime import datetime
from typing import Any

from django.db.models import BooleanField, Case, F, IntegerField, Q, QuerySet, Value, When
from django.utils import timezone

from access.selectors import permissions_for
from platform_core.workspace import WorkspaceContext

from .models import OPEN_STATUSES, Priority, WorkItem

_PRIORITY_RANK = Case(
    When(priority=Priority.CRITICAL, then=Value(0)),
    When(priority=Priority.HIGH, then=Value(1)),
    default=Value(2),
    output_field=IntegerField(),
)


def visible_items(context: WorkspaceContext | None, user: Any) -> QuerySet[WorkItem]:
    """Every item (open or closed) of the context's organization that this person may see."""
    if context is None or context.is_individual or context.organization_public_id is None:
        return WorkItem.objects.none()
    held = permissions_for(context)
    mine = Q(assignee_id=user.pk) if getattr(user, "is_authenticated", False) else Q(pk__in=[])
    return WorkItem.objects.filter(Q(permission__in=held) | mine, organization_id=context.organization_public_id)


def open_items(context: WorkspaceContext | None, user: Any, *, now: datetime | None = None) -> QuerySet[WorkItem]:
    """The person's open items in D-057 order, each annotated with `overdue`."""
    now = now or timezone.now()
    return (
        visible_items(context, user)
        .filter(status__in=OPEN_STATUSES)
        .annotate(
            priority_rank=_PRIORITY_RANK,
            overdue=Case(When(due_at__lt=now, then=Value(True)), default=Value(False), output_field=BooleanField()),
        )
        .order_by("priority_rank", "-overdue", F("due_at").asc(nulls_last=True), "created_at", "id")
    )


def is_overdue(item: WorkItem, now: datetime | None = None) -> bool:
    return item.status in OPEN_STATUSES and item.due_at is not None and item.due_at < (now or timezone.now())
