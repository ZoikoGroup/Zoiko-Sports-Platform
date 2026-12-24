"""Shapes of the notifications endpoints."""

from typing import Any

from django.utils import timezone
from rest_framework import serializers

from ..models import AcknowledgmentState, NoticeState, Priority, Recipient
from ..selectors import VIEWS


class NotificationFilters(serializers.Serializer):
    view = serializers.ChoiceField(
        choices=list(VIEWS),
        default="all",
        help_text="all (default), unread (unread active notices) or acknowledgment (waiting for your confirmation).",
    )


class TargetSerializer(serializers.Serializer):
    type = serializers.CharField(
        help_text="What opening it leads to, in your workspace: readiness (a venue readiness record), "
        "access_request (a request in Team & Access), competition (a competition's details) or event "
        "(an event at your venue)."
    )
    id = serializers.CharField()


class AcknowledgmentSerializer(serializers.Serializer):
    state = serializers.ChoiceField(choices=AcknowledgmentState.choices)
    revision = serializers.IntegerField(help_text="The notice revision this confirmation is for.")
    due_at = serializers.DateTimeField(allow_null=True, help_text="Null: no deadline is set (D-054).")
    overdue = serializers.BooleanField(help_text="Pending past `due_at` (derived, never stored).")
    acknowledged_at = serializers.DateTimeField(allow_null=True)
    receipt_id = serializers.UUIDField(allow_null=True, help_text="Set once acknowledged.")
    policy_version = serializers.CharField()
    reason = serializers.CharField(help_text="Why it was superseded, revoked or waived; empty otherwise.")


class NotificationSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    kind = serializers.CharField(help_text="The rule that built it, e.g. readiness.update_requested.")
    priority = serializers.ChoiceField(choices=Priority.choices)
    state = serializers.ChoiceField(
        choices=NoticeState.choices,
        help_text="The notice's state: retracted once it no longer needs you (e.g. the request was decided).",
    )
    title = serializers.CharField()
    body = serializers.CharField()
    revision = serializers.IntegerField()
    occurred_at = serializers.DateTimeField()
    read = serializers.BooleanField()
    read_at = serializers.DateTimeField(allow_null=True)
    target = TargetSerializer()
    acknowledgment = AcknowledgmentSerializer(allow_null=True, help_text="Null when no confirmation is asked for.")


def notification_data(recipient: Recipient) -> dict[str, Any]:
    notice = recipient.notice
    acknowledgment = getattr(recipient, "acknowledgment", None)
    ack = None
    if acknowledgment is not None:
        pending = acknowledgment.state == AcknowledgmentState.PENDING
        ack = {
            "state": acknowledgment.state,
            "revision": acknowledgment.revision,
            "due_at": acknowledgment.due_at,
            "overdue": pending and acknowledgment.due_at is not None and acknowledgment.due_at < timezone.now(),
            "acknowledged_at": acknowledgment.acknowledged_at,
            "receipt_id": acknowledgment.public_id
            if acknowledgment.state == AcknowledgmentState.ACKNOWLEDGED
            else None,
            "policy_version": acknowledgment.policy_version,
            "reason": acknowledgment.reason,
        }
    return {
        "id": recipient.public_id,
        "kind": notice.rule,
        "priority": notice.priority,
        "state": notice.state,
        "title": notice.title,
        "body": notice.body,
        "revision": notice.revision,
        "occurred_at": notice.occurred_at,
        "read": recipient.read_at is not None,
        "read_at": recipient.read_at,
        "target": {"type": notice.target_type, "id": notice.target_id},
        "acknowledgment": ack,
    }


class ReadAllInputSerializer(serializers.Serializer):
    as_of = serializers.DateTimeField(
        required=False,
        help_text="The `as_of` of the list or badge read the person saw; notices created later stay unread. "
        "Default: now.",
    )


class ReadAllSerializer(serializers.Serializer):
    updated = serializers.IntegerField(help_text="Notifications marked read.")
    as_of = serializers.DateTimeField()


class AcknowledgeInputSerializer(serializers.Serializer):
    revision = serializers.IntegerField(min_value=1, help_text="The revision the person read (the item's `revision`).")


class ReceiptSerializer(serializers.Serializer):
    receipt_id = serializers.UUIDField()
    notification_id = serializers.UUIDField()
    revision = serializers.IntegerField()
    acknowledged_at = serializers.DateTimeField()
    role = serializers.CharField(help_text="The role you acted with.")
    policy_version = serializers.CharField()


class BadgeCountsSerializer(serializers.Serializer):
    unread = serializers.IntegerField(help_text="Unread active notices (the bell; show 99+ above 99).")
    needs_acknowledgment = serializers.IntegerField()


class BadgesSerializer(serializers.Serializer):
    notifications = BadgeCountsSerializer()
    as_of = serializers.DateTimeField(help_text="Server time of this read (the watermark for read-all).")
