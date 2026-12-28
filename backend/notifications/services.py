"""The notification engine (P7.1) and the reader's actions (P7.3, P7.4).

Consumer `notifications.inbox` (registered in notifications.apps) turns events into
notices through notifications.rules, and re-checks pending acknowledgments when a
membership changes. Both are safe to run twice: a notice is unique per event and rule.

Reader actions (called by the API with the recipient already scoped to the person and
their current workspace): mark read or unread, mark all read up to a server watermark,
and acknowledge. Acknowledging only records a receipt: it never changes the readiness
record, request or check it is about (Doc 04 N09).
"""

from datetime import datetime
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import status

from access.selectors import permissions_for_roles, roles_granting
from audit.services import record
from organizations import events as org_events
from organizations.selectors import current_roles, members_with_roles
from outbox.services import DeliveredEvent
from platform_core.errors import ApiError
from platform_core.workspace import WorkspaceContext

from . import preferences
from .models import (
    Acknowledgment,
    AcknowledgmentState,
    Channel,
    DeliveryState,
    EmailDelivery,
    Notice,
    NoticeState,
    NotificationPreference,
    Recipient,
)
from .rules import RULES, Rule, rules_for

CONSUMER = "notifications.inbox"
SUPERSEDED_REASON = "A newer notice about the same thing replaced this one."
ACCESS_REASON = "Your access in this workspace changed."
RETRACTED_REASON = "This no longer needs you: it was decided or withdrawn."
ACCESS_EVENTS = (org_events.MEMBERSHIP_STATUS_CHANGED, org_events.MEMBERSHIP_ROLE_CHANGED)
SUBSCRIPTIONS = tuple({rule.event.key: rule.event for rule in RULES}.values()) + ACCESS_EVENTS


def handle(event: DeliveredEvent) -> None:
    if event.type in {e.name for e in ACCESS_EVENTS}:
        recheck_access(event.payload["user_id"], event.payload["organization_id"])
        return
    for rule in rules_for(event.type):
        if rule.applies(event.payload):
            if rule.retracts:
                retract(rule, event)
            notify(rule, event)


def _people(rule: Rule, organization: str, event: DeliveredEvent) -> list[int] | None:
    """The accounts to tell (internal IDs); None when the rule builds no notice for this event."""
    permitted = members_with_roles(organization, roles_granting(rule.permission))
    if rule.people is not None:
        named = rule.people(event)
        if named is None:
            return None
        chosen = set(named)
        permitted = [user_id for user_id in permitted if user_id in chosen]
    if not permitted and not rule.keep_unreached:
        return None
    return permitted


def notify(rule: Rule, event: DeliveredEvent) -> Notice | None:
    """The notice `rule` builds from `event`, with one recipient row per person told."""
    if Notice.objects.filter(event_id=event.id, rule=rule.name).exists():
        return None
    organization = rule.organization_of(event)
    if organization is None:
        return None
    people = _people(rule, organization, event)
    if people is None:
        return None
    # Preferences (P7.5 part 2): who switched this category off in-app is left out. Choosing it off
    # is not "nobody could be told": when everyone did, no notice is built.
    receiving = preferences.wanting(people, rule.category, Channel.IN_APP)
    if people and not receiving:
        return None
    emailed = set(preferences.wanting(receiving, rule.category, Channel.EMAIL))
    source_type, source_id = rule.source(event)
    target_type, target_id = rule.target(event)
    now = timezone.now()
    with transaction.atomic():
        same_source = Notice.objects.select_for_update().filter(
            organization_id=organization, source_type=source_type, source_id=source_id, rule=rule.name
        )
        earlier = list(same_source.order_by("-revision"))
        newer_exists = any(n.occurred_at > event.occurred_at for n in earlier)
        replaced = [n.pk for n in earlier if n.state == NoticeState.ACTIVE and n.occurred_at <= event.occurred_at]
        if replaced:
            supersede(replaced, now=now)
        text = rule.text(event)
        notice = Notice.objects.create(
            event_id=event.id,
            rule=rule.name,
            policy_version=rule.policy,
            priority=rule.priority,
            # An event processed late never replaces a newer notice about the same thing.
            state=NoticeState.SUPERSEDED if newer_exists else NoticeState.ACTIVE,
            organization_id=organization,
            source_type=source_type,
            source_id=source_id,
            revision=(earlier[0].revision + 1) if earlier else 1,
            target_type=target_type,
            target_id=target_id,
            title=text.title[:160],
            body=text.body[:500],
            requires_acknowledgment=rule.acknowledgment,
            occurred_at=event.occurred_at,
        )
        # Nobody to tell is kept as one row without a user, so it stays visible (Doc 04).
        rows = [Recipient(notice=notice, user_id=user_id, permission=rule.permission) for user_id in receiving] or [
            Recipient(notice=notice, user=None, permission=rule.permission)
        ]
        recipients = [r for r in Recipient.objects.bulk_create(rows) if r.user_id is not None]
        if notice.state != NoticeState.ACTIVE:
            return notice
        if rule.acknowledgment:
            Acknowledgment.objects.bulk_create(
                Acknowledgment(recipient=r, revision=notice.revision, policy_version=rule.policy) for r in recipients
            )
        if settings.NOTIFICATIONS_EMAIL_ENABLED:
            EmailDelivery.objects.bulk_create(
                EmailDelivery(recipient=r, next_attempt_at=now) for r in recipients if r.user_id in emailed
            )
    return notice


def retract(rule: Rule, event: DeliveredEvent) -> int:
    """Notices that no longer need anyone (a request was decided) are retracted: no longer unread,
    their open acknowledgments revoked and unsent emails canceled. Returns notices retracted."""
    organization = rule.organization_of(event)
    if organization is None:
        return 0
    source_type, source_id = rule.source(event)
    now = timezone.now()
    with transaction.atomic():
        ids = list(
            Notice.objects.select_for_update()
            .filter(
                organization_id=organization,
                source_type=source_type,
                source_id=source_id,
                rule__in=rule.retracts,
                state=NoticeState.ACTIVE,
                occurred_at__lte=event.occurred_at,
            )
            .values_list("pk", flat=True)
        )
        if not ids:
            return 0
        Notice.objects.filter(pk__in=ids).update(state=NoticeState.RETRACTED, updated_at=now)
        Acknowledgment.objects.filter(recipient__notice_id__in=ids, state=AcknowledgmentState.PENDING).update(
            state=AcknowledgmentState.REVOKED, reason=RETRACTED_REASON, updated_at=now
        )
        EmailDelivery.objects.filter(
            recipient__notice_id__in=ids, state__in=[DeliveryState.PENDING, DeliveryState.RETRY]
        ).update(state=DeliveryState.CANCELED, last_error="Retracted before sending.")
    return len(ids)


def supersede(notice_ids: list[int], *, now: datetime) -> None:
    """Older notices give way to a newer one: their open acknowledgments and unsent emails close."""
    Notice.objects.filter(pk__in=notice_ids).update(state=NoticeState.SUPERSEDED, updated_at=now)
    Acknowledgment.objects.filter(recipient__notice_id__in=notice_ids, state=AcknowledgmentState.PENDING).update(
        state=AcknowledgmentState.SUPERSEDED, reason=SUPERSEDED_REASON, updated_at=now
    )
    EmailDelivery.objects.filter(
        recipient__notice_id__in=notice_ids, state__in=[DeliveryState.PENDING, DeliveryState.RETRY]
    ).update(state=DeliveryState.CANCELED, last_error="Superseded before sending.")


def recheck_access(user_public_id: str, organization_public_id: str) -> int:
    """After a membership change: close what the person may no longer act on. Returns rows closed."""
    rows = list(
        Recipient.objects.filter(
            user__public_id=user_public_id, notice__organization_id=organization_public_id
        ).values_list("pk", "user_id", "permission")
    )
    if not rows:
        return 0
    allowed = permissions_for_roles(current_roles(rows[0][1], organization_public_id))
    lost = [pk for pk, _, permission in rows if permission not in allowed]
    if not lost:
        return 0
    now = timezone.now()
    closed = Acknowledgment.objects.filter(recipient_id__in=lost, state=AcknowledgmentState.PENDING).update(
        state=AcknowledgmentState.REVOKED, reason=ACCESS_REASON, updated_at=now
    )
    closed += EmailDelivery.objects.filter(
        recipient_id__in=lost, state__in=[DeliveryState.PENDING, DeliveryState.RETRY]
    ).update(state=DeliveryState.CANCELED, last_error="Access lost before sending.")
    return closed


# --- The reader's actions ----------------------------------------------------------


def _conflict(code: str, message: str) -> ApiError:
    return ApiError(code, message, status.HTTP_409_CONFLICT)


def mark_read(recipient: Recipient, *, read: bool = True) -> Recipient:
    """Read or unread again (Doc 04: Unread ↔ Read). Opening the bell alone changes nothing."""
    if read and recipient.read_at is None:
        recipient.read_at = timezone.now()
    elif not read:
        recipient.read_at = None
    recipient.save(update_fields=["read_at", "updated_at"])
    return recipient


def mark_all_read(inbox: Any, *, as_of: datetime) -> int:
    """Mark read every unread notice of `inbox` (the person's scoped rows) created up to `as_of`.

    The watermark is the server time the person's list was read at, so a notice that
    arrives while they click is not marked read unseen.
    """
    return inbox.filter(read_at__isnull=True, created_at__lte=as_of).update(read_at=timezone.now())


def acknowledge(recipient: Recipient, *, revision: int, actor: Any, context: WorkspaceContext) -> Acknowledgment:
    """Confirm receipt of the notice's exact revision; a repeat returns the same receipt."""
    with transaction.atomic():
        acknowledgment = (
            Acknowledgment.objects.select_for_update()
            .select_related("recipient__notice")
            .filter(recipient=recipient)
            .first()
        )
        if acknowledgment is None:
            raise _conflict("acknowledgment_not_required", "This notification does not ask for an acknowledgment.")
        notice = acknowledgment.recipient.notice
        if acknowledgment.state == AcknowledgmentState.ACKNOWLEDGED:
            if revision != acknowledgment.revision:
                raise _conflict("revision_mismatch", "You acknowledged another revision of this notification.")
            return acknowledgment
        if acknowledgment.state == AcknowledgmentState.SUPERSEDED or notice.state == NoticeState.SUPERSEDED:
            raise _conflict(
                "notice_superseded", "A newer notification replaced this one. Open the newest and acknowledge that."
            )
        if acknowledgment.state != AcknowledgmentState.PENDING or notice.state != NoticeState.ACTIVE:
            raise _conflict("acknowledgment_closed", "This acknowledgment is closed and can no longer be confirmed.")
        if revision != notice.revision:
            raise _conflict("revision_mismatch", "This notification changed. Read the latest revision, then confirm.")
        now = timezone.now()
        acknowledgment.state = AcknowledgmentState.ACKNOWLEDGED
        acknowledgment.acknowledged_at = now
        acknowledgment.role = context.role
        acknowledgment.save(update_fields=["state", "acknowledged_at", "role", "updated_at"])
        if acknowledgment.recipient.read_at is None:
            acknowledgment.recipient.read_at = now
            acknowledgment.recipient.save(update_fields=["read_at", "updated_at"])
        record(
            "notification.acknowledged",
            actor=actor,
            context=context,
            target=("notification", recipient.public_id),
            details={
                "rule": notice.rule,
                "revision": acknowledgment.revision,
                "policy_version": acknowledgment.policy_version,
                "receipt": str(acknowledgment.public_id),
                "source": f"{notice.source_type}:{notice.source_id}",
            },
        )
    return acknowledgment


# --- Preferences (P7.5 part 2) --------------------------------------------------------


def _preference_error(message: str) -> ApiError:
    return ApiError("validation_error", message, fields={"preferences": [message]})


def set_preferences(user: Any, changes: list[dict[str, Any]]) -> int:
    """Save the person's choices ({category, channel, enabled}); returns how many changed.

    A required or not-offered channel can't be changed (400). Affects future notices only.
    Audited (`notification.preferences_changed`) when anything changed.
    """
    for change in changes:
        category = preferences.CATEGORIES.get(change["category"])
        if category is None:
            raise _preference_error(f"Unknown notification category {change['category']!r}.")
        if category.locked(change["channel"]):
            channel = "In-app" if change["channel"] == Channel.IN_APP else "Email"
            raise _preference_error(
                f"{channel} notices for {category.label} can't be changed: they're always on or not offered."
            )
    changed: list[dict[str, Any]] = []
    with transaction.atomic():
        current = {
            (row.category, row.channel): row
            for row in NotificationPreference.objects.select_for_update().filter(user=user)
        }
        for change in changes:
            key = (change["category"], change["channel"])
            enabled = bool(change["enabled"])
            row = current.get(key)
            now_on = row.enabled if row is not None else preferences.CATEGORIES[key[0]].default(key[1])
            if row is None:
                current[key] = NotificationPreference.objects.create(
                    user=user, category=key[0], channel=key[1], enabled=enabled
                )
            elif row.enabled != enabled:
                row.enabled = enabled
                row.save(update_fields=["enabled", "updated_at"])
            if now_on != enabled:
                changed.append({"category": key[0], "channel": key[1], "enabled": enabled})
        if changed:
            record(
                "notification.preferences_changed",
                actor=user,
                target=("user", user.public_id),
                details={"changes": changed},
            )
    return len(changed)
