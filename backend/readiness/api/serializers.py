"""Request and response shapes of the readiness API."""

from typing import Any

from rest_framework import serializers

from ..models import CheckState, ReadinessCheck, ReadinessEvidence, UpdateRequest
from ..selectors import CHECK_VIEW_STATES, STATUSES, ReadinessRow
from ..services import MAX_CHECKS, MESSAGE_LIMIT, NOTE_LIMIT


class ReadinessCheckCountSerializer(serializers.Serializer):
    complete = serializers.IntegerField()
    total = serializers.IntegerField()


class ReadinessCheckItemSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    title = serializers.CharField()
    state = serializers.ChoiceField(choices=list(CHECK_VIEW_STATES))
    # A field named "label" shadows Field.label for the type checker only; DRF treats it as a field.
    label = serializers.CharField(help_text="Accepted, Submitted, Open, Changes requested or Overdue.")  # type: ignore[assignment]


class ReadinessDetailSerializer(serializers.Serializer):
    id = serializers.UUIDField(help_text="The readiness record (one venue for one event).")
    venue_id = serializers.UUIDField()
    venue = serializers.CharField()
    event_id = serializers.UUIDField()
    event = serializers.CharField()
    competition_id = serializers.UUIDField()
    competition = serializers.CharField()
    city = serializers.CharField()
    country = serializers.CharField(help_text="ISO 3166-1 alpha-2.")
    region = serializers.CharField()
    time_zone = serializers.CharField(help_text="The event's IANA time zone.")
    starts_at = serializers.DateTimeField()
    status = serializers.ChoiceField(choices=list(STATUSES))
    evidence_items = serializers.IntegerField(help_text="Evidence the venue submitted for its shared checks.")
    checks = ReadinessCheckCountSerializer(allow_null=True, help_text="Null when the venue shares no checks.")
    issue = serializers.CharField(allow_null=True, help_text="Why it needs attention.")
    check_list = ReadinessCheckItemSerializer(many=True, help_text="Shared checks only, in checklist order.")


def detail(row: ReadinessRow) -> dict[str, Any]:
    """The details panel's data: the queue row's fields plus every shared check."""
    record = row.record
    event = record.event
    return {
        "id": record.public_id,
        "venue_id": record.venue.public_id,
        "venue": record.venue.name,
        "event_id": event.public_id,
        "event": event.name,
        "competition_id": event.competition.public_id,
        "competition": event.competition.name,
        "city": event.city,
        "country": event.country_id,
        "region": event.region,
        "time_zone": event.time_zone,
        "starts_at": event.starts_at,
        "status": row.status,
        "evidence_items": row.evidence_items,
        "checks": {"complete": row.complete, "total": len(row.checks)} if row.checks else None,
        "issue": row.issue,
        "check_list": [{"id": c.id, "title": c.title, "state": c.state, "label": c.label} for c in row.checks],
    }


class SetupEventSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    competition_id = serializers.UUIDField()
    competition = serializers.CharField()
    venue_id = serializers.UUIDField()
    venue = serializers.CharField()
    city = serializers.CharField()
    region = serializers.CharField()
    time_zone = serializers.CharField(help_text="The event's IANA time zone.")
    starts_at = serializers.DateTimeField()


class SuggestedCheckSerializer(serializers.Serializer):
    title = serializers.CharField()
    critical = serializers.BooleanField()


class ReadinessSetupOptionsSerializer(serializers.Serializer):
    events = SetupEventSerializer(
        many=True, help_text="Upcoming events whose venue has no checklist yet, soonest first (at most 200)."
    )
    events_total = serializers.IntegerField(help_text="All such events, including any beyond the first 200.")
    suggested_checks = SuggestedCheckSerializer(many=True, help_text="The suggested checklist (D-049).")


def setup_event(event: Any) -> dict[str, Any]:
    return {
        "id": event.public_id,
        "name": event.name,
        "competition_id": event.competition.public_id,
        "competition": event.competition.name,
        "venue_id": event.venue.public_id,
        "venue": event.venue.name,
        "city": event.city,
        "region": event.region,
        "time_zone": event.time_zone,
        "starts_at": event.starts_at,
    }


class SetupCheckInputSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200, trim_whitespace=True)
    critical = serializers.BooleanField(required=False, default=False)


class ReadinessSetupInputSerializer(serializers.Serializer):
    event_id = serializers.UUIDField()
    checks = serializers.ListField(child=SetupCheckInputSerializer(), min_length=1, max_length=MAX_CHECKS)
    due_at = serializers.DateTimeField(
        required=False, allow_null=True, default=None, help_text="When every check is due (optional)."
    )


class EvidenceInputSerializer(serializers.Serializer):
    title = serializers.CharField(
        max_length=200,
        trim_whitespace=True,
        help_text="What the venue provides, e.g. 'Fire NOC 2026, valid to 31 March 2027'.",
    )


class EvidenceSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    check_id = serializers.UUIDField(source="check_item.public_id", read_only=True)
    check_state = serializers.ChoiceField(
        source="check_item.state", choices=[CheckState.SUBMITTED], read_only=True, help_text="Always submitted."
    )

    class Meta:
        model = ReadinessEvidence
        fields = ["id", "check_id", "title", "check_state", "created_at"]
        read_only_fields = fields


class CheckReviewInputSerializer(serializers.Serializer):
    accepted = serializers.BooleanField(help_text="True accepts the evidence; false sends the check back.")
    note = serializers.CharField(
        max_length=NOTE_LIMIT,
        required=False,
        default="",
        allow_blank=True,
        trim_whitespace=True,
        help_text="Why the venue must change it (required when not accepted; ignored when accepted).",
    )


class CheckReviewSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    readiness_id = serializers.UUIDField(source="readiness.public_id", read_only=True)
    state = serializers.ChoiceField(choices=[CheckState.ACCEPTED, CheckState.CHANGES_REQUESTED], read_only=True)

    class Meta:
        model = ReadinessCheck
        fields = ["id", "readiness_id", "title", "state", "note", "reviewed_at"]
        read_only_fields = fields


class UpdateRequestInputSerializer(serializers.Serializer):
    message = serializers.CharField(
        max_length=MESSAGE_LIMIT,
        allow_blank=True,
        trim_whitespace=True,
        help_text="What the venue should update, e.g. 'Upload the renewed fire safety certificate.'",
    )


class UpdateRequestSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id", read_only=True)
    readiness_id = serializers.UUIDField(source="readiness.public_id", read_only=True)

    class Meta:
        model = UpdateRequest
        fields = ["id", "readiness_id", "message", "created_at"]
        read_only_fields = fields
