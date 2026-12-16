"""Reading notifications (the notifications module's public read interface).

A person sees a notice only:
- addressed to them (their own recipient row);
- in the workspace they are acting in now (the notice's organization is the context's);
- while their role there still grants the permission the notice needed.
So a member who lost a role, or switched workspace, sees nothing of the other one, and
an unknown or someone else's notification answers 404.

The bell counts unread **active** notices; "needs acknowledgment" counts pending
acknowledgments of active notices (Doc 04 WF-04A).
"""

from typing import Any
from uuid import UUID

from django.db.models import Count, Q, QuerySet

from access.selectors import permissions_for
from platform_core.workspace import WorkspaceContext

from .models import AcknowledgmentState, NoticeState, Recipient

VIEWS = ("all", "unread", "acknowledgment")
UNREAD = Q(read_at__isnull=True, notice__state=NoticeState.ACTIVE)
NEEDS_ACKNOWLEDGMENT = Q(acknowledgment__state=AcknowledgmentState.PENDING, notice__state=NoticeState.ACTIVE)


def inbox(user: Any, context: WorkspaceContext | None, *, view: str = "all") -> QuerySet[Recipient]:
    """The person's notifications in the current workspace, newest first."""
    if context is None or context.is_individual or not getattr(user, "is_authenticated", False):
        return Recipient.objects.none()
    organization = context.organization_public_id
    if organization is None:
        return Recipient.objects.none()
    rows = (
        Recipient.objects.select_related("notice", "acknowledgment")
        .filter(
            user=user,
            notice__organization_id=organization,
            permission__in=permissions_for(context),
        )
        .order_by("-created_at", "-id")
    )
    if view == "unread":
        return rows.filter(UNREAD)
    if view == "acknowledgment":
        return rows.filter(NEEDS_ACKNOWLEDGMENT)
    return rows


def notification(user: Any, context: WorkspaceContext | None, public_id: UUID) -> Recipient | None:
    """One of the person's notifications in the current workspace, or None (404)."""
    return inbox(user, context).filter(public_id=public_id).first()


def badges(user: Any, context: WorkspaceContext | None) -> dict[str, int]:
    """The bell's counts, in one query."""
    counts = inbox(user, context).aggregate(
        unread=Count("pk", filter=UNREAD), needs_acknowledgment=Count("pk", filter=NEEDS_ACKNOWLEDGMENT)
    )
    return {"unread": counts["unread"] or 0, "needs_acknowledgment": counts["needs_acknowledgment"] or 0}


def unreached(organization_public_id: str | UUID) -> QuerySet[Any]:
    """Notices of an organization that nobody could be told about (Doc 04: the denominator stays)."""
    return Recipient.objects.filter(user__isnull=True, notice__organization_id=organization_public_id)
