"""Opening and closing work items (the workitems module's write interface, P8.1).

Sources (P8.2) call these from their event consumers:

    open_item(ItemSpec(...))                       # idempotent: a replay returns the same item
    close_items("readiness_check", check_id, Status.RESOLVED, reason="Evidence was submitted.")

An item closes only when its source moves on, never through a button (Doc 05 §06).
Priority starts Normal under rule `normal.actionable` (D-057); the priority and
escalation rules arrive with P8.5.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction
from django.utils import timezone

from access.selectors import permission_exists
from platform_core.errors import ApiError

from .models import CLOSED_STATUSES, OPEN_STATUSES, Kind, Priority, Status, WorkItem

POLICY_VERSION = "D-057.1"
DEFAULT_RULE = "normal.actionable"


@dataclass(frozen=True)
class ItemSpec:
    """What a source asks for; (source_type, source_id, revision, kind, generation) is its identity."""

    organization_id: UUID
    kind: str
    title: str
    permission: str
    source_type: str
    source_id: str
    target_type: str
    target_id: str
    context: str = ""
    due_at: datetime | None = None
    assignee: Any = None
    revision: int = 1
    generation: int = 1


def _invalid(field: str, message: str) -> ApiError:
    return ApiError("validation_error", message, fields={field: [message]})


def _validate(spec: ItemSpec) -> None:
    if spec.kind not in Kind.values:
        raise _invalid("kind", f"Unknown work item kind “{spec.kind}”.")
    if not spec.title.strip() or len(spec.title) > 160:
        raise _invalid("title", "Give a title of up to 160 characters.")
    if len(spec.context) > 300:
        raise _invalid("context", "Keep the context to 300 characters.")
    if not permission_exists(spec.permission):
        raise _invalid("permission", f"Unknown permission “{spec.permission}”.")
    if not spec.source_type or not spec.source_id or not spec.target_type or not spec.target_id:
        raise _invalid("source", "Name the item's source and target.")


def open_item(spec: ItemSpec) -> tuple[WorkItem, bool]:
    """The item for this source identity, created if new: (item, created). Replays change nothing."""
    _validate(spec)
    identity = {
        "source_type": spec.source_type,
        "source_id": str(spec.source_id),
        "revision": spec.revision,
        "kind": spec.kind,
        "generation": spec.generation,
    }
    existing = WorkItem.objects.filter(**identity).first()
    if existing is not None:
        return existing, False
    try:
        with transaction.atomic():
            item = WorkItem.objects.create(
                **identity,
                organization_id=spec.organization_id,
                title=spec.title.strip(),
                context=spec.context.strip(),
                permission=spec.permission,
                assignee=spec.assignee,
                status=Status.ASSIGNED if spec.assignee is not None else Status.UNASSIGNED,
                due_at=spec.due_at,
                priority=Priority.NORMAL,
                priority_rule=DEFAULT_RULE,
                policy_version=POLICY_VERSION,
                target_type=spec.target_type,
                target_id=str(spec.target_id),
            )
    except IntegrityError:
        # Another worker opened it first (unique_work_item_identity): theirs is the item.
        return WorkItem.objects.get(**identity), False
    return item, True


def close_items(
    source_type: str,
    source_id: str,
    outcome: str,
    *,
    reason: str = "",
    kinds: tuple[str, ...] = (),
    now: datetime | None = None,
) -> int:
    """Close the source's open items (all kinds, or only `kinds`) with a closed status; returns how many."""
    if outcome not in CLOSED_STATUSES:
        raise ValueError(f"{outcome!r} is not a closed status.")
    if len(reason) > 200:
        raise ValueError("A close reason is at most 200 characters.")
    items = WorkItem.objects.filter(source_type=source_type, source_id=str(source_id), status__in=OPEN_STATUSES)
    if kinds:
        items = items.filter(kind__in=kinds)
    return items.update(status=outcome, closed_at=now or timezone.now(), close_reason=reason, updated_at=timezone.now())
